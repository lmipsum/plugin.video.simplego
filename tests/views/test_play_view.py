"""Playing in the plugin itself, when the service cannot: the stream handed to Kodi, its session kept."""

import pytest
from kodiside import call

from resources.lib.login import phonelogin
from resources.lib.views import play as views_play


class Account:
    logged_in = True

    def __init__(self):
        self.calls = []

    def is_logged_in(self):
        return self.logged_in

    def channel_list(self):
        return [{"id": "C1", "media_id": "M1"}]

    def login_with_refresh_token(self, token):
        self.calls.append(("login", token))

    def close_stale_sessions(self, keep):
        self.calls.append(("close stale", keep))


class Session:
    """A stream's session: what the plugin did with it, in order."""

    id = "S1"

    def __init__(self, client, stream, proxy):
        self.done = []
        Session.last = self

    def start(self):
        self.done.append("start")

    def tick(self, player):
        self.done.append("tick")

    def close(self):
        self.done.append("close")


@pytest.fixture
def play(kodi, monkeypatch):
    import types

    import xbmcplugin

    from resources.lib import resolveditem
    from resources.lib.stream import playitem
    from resources.lib.stream import streamsession

    started = []
    resolved = []
    proxy = types.SimpleNamespace(manifest="http://127.0.0.1/m.mpd", url="http://127.0.0.1/licence")

    def start_stream(client, channel, programme):
        started.append((channel, programme))
        return {"type": "dash"}, proxy

    def start_vod(client, entry, station=None, laps=None):
        started.append((station, entry["start_time"]))
        return {"type": "dash"}, proxy

    monkeypatch.setattr(streamsession, "start_stream", start_stream)
    monkeypatch.setattr(streamsession, "start_vod", start_vod)
    monkeypatch.setattr(
        streamsession, "scheduled_title", lambda client, station, when=None: {"program_id": "fake_F", "start_time": when}
    )
    monkeypatch.setattr(streamsession, "Session", Session)
    monkeypatch.setattr(playitem, "spec", lambda stream, manifest, licence, major: {"path": manifest})
    monkeypatch.setattr(resolveditem, "list_item", lambda spec: spec["path"])
    monkeypatch.setattr(xbmcplugin, "setResolvedUrl", lambda handle, ok, li: resolved.append((ok, li)), raising=False)

    def make(query):
        client = Account()
        p = views_play.PlayViews(call(query, client=client))
        p.client, p.started_streams, p.resolved = client, started, resolved  # what the tests look at
        return p

    return make


def test_a_live_play_hands_kodi_the_stream_and_marks_its_channel(play, kodi):
    from resources.lib.service import quickplay

    p = play("?action=play&id=C1&media=M1")
    p.do_play()
    assert p.started_streams == [({"id": "C1", "media_id": "M1"}, None)]  # no channel list fetched
    assert p.resolved == [(True, "http://127.0.0.1/m.mpd")]
    assert kodi.PROPERTIES[quickplay.PLAYING] == "C1"
    assert p.client.calls == [("close stale", "S1")]
    assert Session.last.done == ["close"]  # nothing started playing: the session is closed


def test_a_catch_up_play_marks_no_channel(play, kodi):
    from resources.lib.service import quickplay

    p = play("?action=play&id=C1&stream=M1&programme=2026-10-30T20:00:00Z~2026-10-30T20:45:00Z~ct")
    p.do_play()
    assert p.started_streams[0][0] == {"id": "C1", "media_id": "M1"}  # IPTV Simple's "stream"
    assert p.started_streams[0][1] is not None
    assert kodi.PROPERTIES[quickplay.PLAYING] == ""


def test_a_channel_without_its_media_is_found_in_the_list(play):
    p = play("?action=play&id=C1")
    p.do_play()
    assert p.started_streams == [({"id": "C1", "media_id": "M1"}, None)]
    with pytest.raises(Exception, match="Unknown channel C9"):
        play("?action=play&id=C9").do_play()


def test_kodi_off_android_is_refused_before_anything(play, kodi):
    from resources.lib import provider

    kodi.CONDITIONS["System.Platform.Android"] = False
    p = play("?action=play&id=C1&media=M1")
    with pytest.raises(provider.LicenceRefusedError):
        p.do_play()
    assert p.started_streams == []


def test_logged_out_it_logs_in_by_phone_first(play, monkeypatch):
    p = play("?action=play&id=C1&media=M1")
    p.client.logged_in = False
    monkeypatch.setattr(phonelogin, "wait_for_token", lambda client: None)
    p.do_play()  # the login window closed: nothing plays
    assert p.started_streams == [] and [ok for ok, li in p.resolved] == [False]
    monkeypatch.setattr(phonelogin, "wait_for_token", lambda client: "token")
    from resources.lib.login import loginstate

    monkeypatch.setattr(loginstate, "login_changed", lambda client: None)
    p.do_play()
    assert ("login", "token") in p.client.calls and len(p.started_streams) == 1


def test_after_the_login_the_service_plays_it_if_it_can(play, monkeypatch):
    # A stream played here closes with the plugin's call: Kodi coming back to it would find its address gone.
    from resources.lib.login import loginstate
    from resources.lib.service import quickplay

    asked = []
    monkeypatch.setattr(quickplay, "wait_for_service", lambda: True)
    monkeypatch.setattr(quickplay, "run", lambda argv, started: asked.append(argv[2]) or True)
    monkeypatch.setattr(phonelogin, "wait_for_token", lambda client: "token")
    monkeypatch.setattr(loginstate, "login_changed", lambda client: None)
    p = play("?action=play&id=C1&media=M1")
    p.client.logged_in = False
    p.do_play()
    assert ("login", "token") in p.client.calls and p.started_streams == []
    assert len(asked) == 1 and "action=play" in asked[0] and "media=M1" in asked[0]


def test_a_play_the_service_can_take_now_goes_through_it(play, monkeypatch):
    # The first ask found it unable (InputStream Adaptive just enabled, the service still starting).
    from resources.lib.service import quickplay

    monkeypatch.setattr(quickplay, "wait_for_service", lambda: True)
    monkeypatch.setattr(quickplay, "run", lambda argv, started: True)
    p = play("?action=vod&program=P1&title=Film")
    p.do_vod()
    assert p.started_streams == []


def test_kodi_stopping_while_the_service_starts_plays_nothing(play, monkeypatch):
    from resources.lib.service import quickplay

    monkeypatch.setattr(quickplay, "wait_for_service", lambda: None)
    p = play("?action=play&id=C1&media=M1")
    p.do_play()
    assert p.started_streams == [] and [ok for ok, li in p.resolved] == [False]


def test_without_a_service_it_plays_here(play, monkeypatch):
    from resources.lib.service import quickplay

    asked = []
    monkeypatch.setattr(quickplay, "wait_for_service", lambda: False)
    monkeypatch.setattr(quickplay, "run", lambda argv, started: asked.append(argv) or True)
    p = play("?action=play&id=C1&media=M1")
    p.do_play()
    assert asked == [] and len(p.started_streams) == 1


def test_the_session_is_kept_while_our_stream_plays_then_closed(play, monkeypatch):
    import xbmc

    from resources.lib.views import play as views_play

    class Player:
        answers = [True, True, False]  # found playing, playing at the first tick, then stopped

        def isPlaying(self):
            return self.answers.pop(0)

        def getPlayingFile(self):
            return "http://127.0.0.1/m.mpd"

    monkeypatch.setattr(views_play.xbmc, "Player", Player)
    assert views_play.xbmc is xbmc
    play("?action=play&id=C1&media=M1").do_play()
    # No seek: Kodi starts at the item's resume point itself (see playitem._resume_point).
    assert Session.last.done == ["start", "tick", "close"]


def test_inputstream_adaptive_is_made_ready_before_a_stream_session_opens(play, kodi, monkeypatch):
    import sys
    import types

    kodi.CONDITIONS["System.AddonIsEnabled(inputstream.adaptive)"] = False
    checks = []
    ready = {"answer": False}

    class Helper:
        def __init__(self, protocol, drm):
            checks.append((protocol, drm))

        def check_inputstream(self):
            return ready["answer"]

    monkeypatch.setitem(sys.modules, "inputstreamhelper", types.SimpleNamespace(Helper=Helper))
    p = play("?action=play&id=C1&media=M1")
    p.do_play()  # not enabled (or cancelled): no session opened to wait on it
    assert checks == [("mpd", "com.widevine.alpha")]
    assert p.started_streams == [] and [ok for ok, li in p.resolved] == [False]
    ready["answer"] = True
    p.do_play()
    assert len(p.started_streams) == 1


def test_a_synthetic_channels_programme_plays_as_an_on_demand_title_and_marks_no_channel(play, kodi):
    from resources.lib.service import quickplay

    p = play("?action=vod&station=SYNTHETIC_12&start=2026-12-20T09:20:00Z")
    p.do_vod()
    assert p.started_streams == [("SYNTHETIC_12", "2026-12-20T09:20:00Z")]
    assert p.resolved == [(True, "http://127.0.0.1/m.mpd")] and kodi.PROPERTIES[quickplay.PLAYING] == ""
