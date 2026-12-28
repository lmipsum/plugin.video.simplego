"""The background play service's sessions across stops and starts (Kodi stood in for, see kodistub)."""

import time
import types

import pytest

from resources.lib.service import playservice
from resources.lib.service import wakeresume
from resources.lib.util import kodienv


class Proxy:
    def __init__(self, port):
        self.base = "http://127.0.0.1:%d" % port
        self.manifest = self.base + "/manifest"
        self.stopped = False
        self.relays_anew = 0

    def serves(self, url):
        return url.startswith(self.base + "/")

    def relay_anew(self):
        self.relays_anew += 1

    def stop(self):
        self.stopped = True


class Session:
    def __init__(self, port):
        self.id = "s%d" % port
        self.started = True
        self.switch_began = 0
        self.ticks = []
        self.proxy = Proxy(port)
        self.stream = {"channel": {"id": "c%d" % port, "media_id": "LIVE$%d" % port}, "programme": None}
        self.closed = None  # how: "all" or "asleep"

    def close(self):
        self.closed = "all"

    def sleep(self):
        self.closed = "asleep"

    def hold(self):
        pass

    def start(self):
        self.started = True

    def tick(self, player, now=None, own=True):
        self.ticks.append(own)


@pytest.fixture
def service(kodi, monkeypatch):
    from resources.lib import clientfactory

    # The client the service gets: a test puts its own last (see test_a_channel_list_comes_from_the_service).
    clients = [clientfactory.shared_client]
    s = playservice.PlayService(shared_client=lambda: clients[-1]()).start()
    s.clients = clients
    # Closing happens in a thread: here at once, so the test sees it.
    monkeypatch.setattr(s, "_close", lambda sessions: [x.close() for x in sessions])
    yield s
    s.stop()


def _wait(condition):
    for _ in range(100):
        if condition():
            return True
        time.sleep(0.02)
    return False


def test_the_last_stopped_stream_sleeps_until_played_again_or_another_plays(service, monkeypatch):
    first, second, third = Session(1), Session(2), Session(3)
    service._sessions = [first, second]
    service.on_stopped()
    # The one stopped last keeps its proxy, asleep: played again by its address, it reopens the stream.
    assert first.closed == "all"
    assert _wait(lambda: second.closed == "asleep")

    # Played again through it: the sleeping proxy stays; another item: it goes.
    service._sessions = [third]
    third.started = False
    monkeypatch.setattr(service, "_playing_file", lambda: "http://127.0.0.1:2/manifest")
    service.on_started()
    assert not second.proxy.stopped and third.started
    monkeypatch.setattr(service, "_playing_file", lambda: "/some/file.mkv")
    service.on_started()
    assert second.proxy.stopped


def test_a_stream_played_through_the_sleeping_proxy_leaves_it_asleep_when_it_stops(service, monkeypatch):
    # Kodi comes back by the first address every time: the stream reopened behind it is closed whole.
    first, reopened = Session(1), Session(2)
    service._sessions = [first]
    service.on_stopped()
    assert _wait(lambda: first.closed == "asleep")
    reopened.started = False
    service._sessions = [reopened]
    monkeypatch.setattr(service, "_playing_file", lambda: "http://127.0.0.1:1/manifest")
    service.on_started()
    service.on_stopped()
    assert reopened.closed == "all"
    assert service._sleeping is first.proxy and not first.proxy.stopped and first.proxy.relays_anew == 1


LIST_REDRAWN = ("Container.Refresh", "builtin")


def test_a_stop_with_the_next_channel_on_its_way_keeps_its_mark(service, kodi):
    from resources.lib.service import quickplay

    coming = Session(11)
    coming.started = False
    kodi.PROPERTIES[quickplay.PLAYING] = "c11"
    service._sessions = [Session(10), coming]
    service.on_stopped()
    assert kodi.PROPERTIES.get(quickplay.PLAYING) == "c11"


def test_a_stop_beside_the_channel_list_drops_the_mark_and_redraws_the_list(service, kodi):
    from resources.lib.service import quickplay

    kodi.CONDITIONS[playservice.LIST_ON_SCREEN] = True
    kodi.CONDITIONS["Player.HasMedia"] = True
    kodi.PROPERTIES[quickplay.PLAYING] = "c10"
    service._sessions = [Session(10)]
    service.tick()  # as seen while it played: not on the full screen
    service.on_stopped()
    assert quickplay.PLAYING not in kodi.PROPERTIES
    assert LIST_REDRAWN in kodi.LOG


def test_a_stop_on_the_full_screen_leaves_the_list_to_kodi(service, kodi):
    from resources.lib.service import quickplay

    # Kodi loads the list itself on the way back: a second listing alongside would be one too many.
    kodi.CONDITIONS[playservice.LIST_ON_SCREEN] = True
    kodi.CONDITIONS["VideoPlayer.IsFullscreen"] = True
    kodi.CONDITIONS["Player.HasMedia"] = True
    kodi.PROPERTIES[quickplay.PLAYING] = "c10"
    service._sessions = [Session(10)]
    service.tick()
    service.on_stopped()
    assert quickplay.PLAYING not in kodi.PROPERTIES and LIST_REDRAWN not in kodi.LOG


def test_something_else_playing_drops_the_mark_without_a_redraw(service, kodi, monkeypatch):
    from resources.lib.service import quickplay

    service._sessions = [Session(10)]
    service.on_stopped()
    kodi.PROPERTIES[quickplay.PLAYING] = "c12"
    kodi.LOG.clear()
    monkeypatch.setattr(service, "_playing_file", lambda: "/some/file.mkv")  # a file, another add-on's stream
    service.on_started()
    assert quickplay.PLAYING not in kodi.PROPERTIES
    assert LIST_REDRAWN not in kodi.LOG


def test_stopping_the_service_stops_a_stream_it_plays(service, monkeypatch):
    stopped = []
    monkeypatch.setattr(playservice.xbmc, "executebuiltin", lambda command, wait=False: stopped.append(command))
    playing = Session(4)
    service._sessions = [playing]
    monkeypatch.setattr(service, "_playing_file", lambda: "http://127.0.0.1:4/manifest")
    service.stop()
    # Its proxy goes with the service (an update of the add-on): Kodi stops instead of waiting on it.
    assert stopped == ["PlayerControl(Stop)"] and playing.closed == "all"


def test_stopping_the_service_leaves_others_playing(service, monkeypatch):
    stopped = []
    monkeypatch.setattr(playservice.xbmc, "executebuiltin", lambda command, wait=False: stopped.append(command))
    monkeypatch.setattr(service, "_playing_file", lambda: "/some/file.mkv")
    service._sessions = [Session(5)]
    service.stop()
    assert stopped == []


def test_while_another_stream_is_on_its_way_the_playing_one_does_not_follow_the_player(service):
    playing, coming = Session(6), Session(7)
    coming.started = False
    coming.created = playservice.time.time()
    service._sessions = [playing]
    service.tick()
    service._sessions.append(coming)  # as play() adds the next channel's
    service.tick()
    # The player's position is the new one's by now: read as this one's, it was a jump back
    # that restarted the old catch-up over the channel switched to.
    assert playing.ticks == [True, False]


def test_a_return_kodi_stops_for_opens_no_stream(service, monkeypatch):
    # Seen 2026-12-02: Kodi's exit stopped the channel, the stop counted as a return, and its replay
    # opened a stream after the service had stopped; its threads held Python's exit.
    timers = []

    def timer(delay, f, args):
        return types.SimpleNamespace(start=lambda: timers.append((f, args)))

    monkeypatch.setattr(wakeresume.threading, "Timer", timer)
    asked = []
    monkeypatch.setattr(service, "play", lambda cid, media, programme=None: asked.append(cid) or {"path": "http://p/m"})
    monkeypatch.setattr(service._player, "isPlaying", lambda: False, raising=False)
    monkeypatch.setattr(playservice.xbmc, "getGlobalIdleTime", lambda: wakeresume.RETURN_IDLE)
    live = Session(8)
    live.started = False
    service._sessions = [live]
    service.on_started()
    service.on_stopped()  # Kodi's exit stops the channel; no key pressed for a while
    service.stop()
    for f, args in timers:
        f(*args)
    assert timers and asked == []


def test_a_window_renewal_once_kodi_asks_to_stop_opens_no_stream(service, monkeypatch):
    asked = []
    monkeypatch.setattr(service, "play", lambda cid, media, programme=None: asked.append(cid) or {"path": "http://p/m"})
    monkeypatch.setattr(service._monitor, "abortRequested", lambda: True, raising=False)
    service._play_live({"id": "c9", "media_id": "LIVE$9"}, "before its window ends")
    assert asked == []


def test_a_live_channel_plays_again_when_kodi_wakes_up(service, monkeypatch):
    played, asked = [], []
    monkeypatch.setattr(wakeresume.threading, "Timer", lambda delay, f, args: types.SimpleNamespace(start=lambda: f(*args)))

    monkeypatch.setattr(
        service,
        "play",
        lambda cid, media, programme=None: (
            asked.append((cid, media)) or {"path": "http://p/m", "mimetype": "x", "properties": {}}
        ),
    )
    monkeypatch.setattr(service._player, "isPlaying", lambda: False, raising=False)
    monkeypatch.setattr(service._player, "play", lambda path, li: played.append((path, li)), raising=False)
    on_air = {"title": "Híradó", "episode": "", "plot": "", "genres": [], "type": "show", "image": ""}
    monkeypatch.setattr(playservice.streamsession, "live_details", lambda client, channel: on_air)
    live = Session(8)
    live.started = False
    service._sessions = [live]
    service.on_started()  # a live channel plays
    service.on_stopped()  # the TV off: Kodi stops it, then goes to sleep
    service.on_power("System.OnSleep")
    service.on_power("System.OnWake")
    assert asked == [("c8", "LIVE$8")] and [path for path, li in played] == ["http://p/m"]
    # With no row behind it, the programme on air is its title, not its address's last part ("manifest").
    assert played[0][1].tag["Title"] == "Híradó"


@pytest.mark.parametrize(("idle", "replayed"), [(wakeresume.RETURN_IDLE, True), (0, False)])
def test_a_live_channel_kodi_stops_with_no_key_pressed_plays_again(service, monkeypatch, idle, replayed):
    asked = []
    monkeypatch.setattr(wakeresume.threading, "Timer", lambda delay, f, args: types.SimpleNamespace(start=lambda: f(*args)))
    monkeypatch.setattr(playservice.xbmc, "getGlobalIdleTime", lambda: idle)
    monkeypatch.setattr(service, "play", lambda cid, media, programme=None: asked.append(cid) or {})
    monkeypatch.setattr(service._player, "isPlaying", lambda: False, raising=False)
    live = Session(8)
    live.started = False
    service._sessions = [live]
    service.on_started()
    service.on_stopped()  # back from another HDMI input, or the user's Stop
    assert asked == (["c8"] if replayed else [])


def test_waking_up_after_a_programme_watched_back_plays_nothing_itself(service, monkeypatch):
    asked = []
    monkeypatch.setattr(service, "play", lambda *a, **k: asked.append(a) or {})
    back = Session(9)
    back.started = False
    back.stream["programme"] = {"start": "2026-10-26T22:20:00Z"}  # Kodi plays that again itself
    service._sessions = [back]
    service.on_started()
    service.on_stopped()
    service.on_power("System.OnSleep")
    service.on_power("System.OnWake")
    assert asked == []


class ListClient:
    """What a channel list asks of the streams' client (see channellist.view)."""

    authed = True
    synced = 0

    def sync(self):  # takes up what the plugin changed
        self.synced += 1

    def channel_list(self, scope="all", kind="all", fetch=True):
        favourite = [{"id": "11", "station_id": "1001", "number": 1}]
        return favourite if scope == "favourite" else favourite + [{"id": "22", "station_id": "1002", "number": 2}]

    def channel_order(self):
        return []

    def subscribed_ids(self):
        return {"11"}

    def synthetic_channels(self):
        return []

    def now_and_next(self, cache_dir):
        return {"1001": ({"description": "Híradó"}, {"description": "Sport"}), "9999": ({"description": "not listed"}, None)}


def test_the_screen_seen_after_the_player_stopped_does_not_count(service, kodi):
    from resources.lib.service import quickplay

    # Kodi leaves the full screen before our stop handler runs: a tick in between sees the list.
    kodi.CONDITIONS[playservice.LIST_ON_SCREEN] = True
    kodi.CONDITIONS["VideoPlayer.IsFullscreen"] = True
    kodi.CONDITIONS["Player.HasMedia"] = True
    kodi.PROPERTIES[quickplay.PLAYING] = "c10"
    service._sessions = [Session(10)]
    service.tick()
    kodi.CONDITIONS["VideoPlayer.IsFullscreen"] = False
    kodi.CONDITIONS["Player.HasMedia"] = False
    service.tick()
    service.on_stopped()
    assert LIST_REDRAWN not in kodi.LOG


def test_a_radio_stations_stop_redraws_the_list_beside_it(service, kodi):
    from resources.lib.service import quickplay

    # No video, so not on the full screen: Kodi does not load the list again itself.
    kodi.CONDITIONS[playservice.LIST_ON_SCREEN] = True
    kodi.CONDITIONS["Player.HasMedia"] = True
    kodi.PROPERTIES[quickplay.PLAYING] = "c10"
    service._sessions = [Session(10)]
    service.tick()
    service.on_stopped()
    assert LIST_REDRAWN in kodi.LOG


def test_the_service_start_ends_the_starting_mark(service, kodi):
    from resources.lib.util import kodienv

    assert kodienv.SERVICE_STARTING not in kodi.PROPERTIES and kodi.PROPERTIES[playservice.PROPERTY]


def test_a_channel_list_comes_from_the_service_over_localhost(service, monkeypatch):
    from resources.lib import parental
    from resources.lib.service import quickplay

    client = ListClient()
    service.clients.append(lambda: client)
    monkeypatch.setattr(parental, "hides_adult", lambda client, fetch=True: False)
    view = quickplay.ask("/list", 5, scope="all")
    assert [c["id"] for c in view["channels"]] == ["11", "22"] and client.synced == 1  # the plugin's changes taken up
    assert view["now"] == {"1001": {"description": "Híradó"}}  # only the listed channels'
    assert view["next"] == {"1001": {"description": "Sport"}}
    assert view["subscribed"] == ["11"] and view["favourites"] == ["11"] and view["ordered"] is False
    # A failure goes back as an error: the plugin then makes the list itself.
    service.clients.append(lambda: (_ for _ in ()).throw(RuntimeError("no client")))
    assert quickplay.ask("/list", 5, scope="all") == {"error": "api", "message": "no client"}


def test_without_the_service_a_list_is_not_asked_for(kodi):
    import xbmcgui

    from resources.lib.service import quickplay

    xbmcgui.Window(kodienv.HOME_WINDOW).clearProperty(playservice.PROPERTY)
    assert quickplay.ask("/list", 5, scope="all") is None


def test_a_live_channel_is_opened_again_before_its_window_ends(service, monkeypatch):
    played, asked = [], []
    monkeypatch.setattr(
        service,
        "play",
        lambda cid, media, programme=None: (
            asked.append((cid, media, programme)) or {"path": "http://p/m", "mimetype": "x", "properties": {}}
        ),
    )
    monkeypatch.setattr(service._player, "play", lambda path, li: played.append(path), raising=False)
    service._renew_live({"id": "c9", "media_id": "LIVE$9"}, "before its window ends")  # off the service's loop: on a thread
    assert _wait(lambda: played == ["http://p/m"])
    assert asked == [("c9", "LIVE$9", None)]  # live, from its edge, whatever it began as


def test_a_stream_opened_without_a_login_reads_the_client_again(service, monkeypatch):
    # The plugin's login is in the file only when its play arrives (see views.play.PlayViews._play).
    from resources.lib import clientfactory

    logged = [False, True]
    clients = []

    def make():
        clients.append(types.SimpleNamespace(is_logged_in=lambda: logged[len(clients) - 1]))
        return clients[-1]

    shared = []
    service.clients.append(lambda: shared[0] if shared else shared.append(make()) or shared[0])
    monkeypatch.setattr(clientfactory, "forget_shared_client", lambda: shared.clear())
    used = []

    def start(client, steps):
        used.append(client)
        return Session(1).stream, Proxy(1)

    monkeypatch.setattr(Proxy, "prefetch", lambda self: None, raising=False)
    monkeypatch.setattr(playservice.streamsession, "Session", lambda client, stream, proxy, **kw: Session(1))
    service._keep(start, reopen=None)
    assert len(clients) == 2 and used == [clients[1]]


def test_an_on_demand_title_opens_again_where_kodi_plays_it_on(service, monkeypatch):
    # Back from another HDMI input Kodi plays its stopped item by its old address (see PlayService._sleep).
    opened = []

    def open_title(client, params, steps, reopened_at=None):
        opened.append((params, reopened_at))
        session = Session(len(opened))
        session.stream["programme"] = {"start": "2026-12-23T19:00:00Z"}
        return session.stream, session.proxy

    monkeypatch.setattr(playservice.streamsession, "open_title", open_title)
    monkeypatch.setattr(
        playservice.streamsession,
        "Session",
        lambda client, stream, proxy, **kw: types.SimpleNamespace(
            stream=stream, proxy=proxy, reopen=kw["reopen"], hold=lambda: None, close=lambda: None
        ),
    )
    monkeypatch.setattr(Proxy, "prefetch", lambda self: None, raising=False)
    monkeypatch.setattr(Proxy, "url", "", raising=False)
    monkeypatch.setattr(playservice.playitem, "spec", lambda stream, manifest, url, major: {"path": manifest})
    service.clients.append(lambda: types.SimpleNamespace(is_logged_in=lambda: True))
    params = {"program": "fake_F", "title": "Film", "then": "start"}
    assert service.play_title(params) == {"path": "http://127.0.0.1:1/manifest"}
    session = service._sessions[-1]
    assert session.reopen() == "http://127.0.0.1:2"
    assert opened == [(params, None), (params, "2026-12-23T19:00:00Z")]
