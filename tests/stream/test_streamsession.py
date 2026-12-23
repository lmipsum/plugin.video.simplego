"""A stream's session: positions, the resume question, beacons."""

import time
import types

import pytest

from resources.lib import provider


def test_positions_are_fetched_alongside_the_session_only_for_watching_back():
    from resources.lib.stream import streamsession

    class Client:
        authed = True
        asked = 0

        def bookmarks(self):
            self.asked += 1
            raise provider.ApiError("the account's list is down")  # saved_position asks again, and says so

    client, over = Client(), {"start": "2026-10-29T13:50:00Z", "end": time.time() - 60}
    for programme in (None, {"end": time.time() + 600}, dict(over, resume=False)):  # live, restart, from the start
        assert streamsession._positions_ahead(client, programme) is None
    streamsession._positions_ahead(client, over).join()
    assert client.asked == 1
    client.authed = False
    assert streamsession._positions_ahead(client, over) is None


RESUME_INFO = {"id": "1_2026-10-28T20:00:00Z_2026-10-28T21:00:00Z", "program_id": "P1"}
POSITION = 600
CONTINUE, FROM_THE_START, BACK = 0, 1, -1


class ResumeClient:
    """A client with a position POSITION seconds into RESUME_INFO's programme; the sessions it closed."""

    def __init__(self):
        self.closed = []

    def bookmarks(self):
        return [{"id": RESUME_INFO["id"], "time_seconds": POSITION, "runtime_seconds": 3600}]

    def play_live(self, channel, programme, laps, full_hd=False):
        return {"session": {"session_id": "S1"}}

    def channel_of(self, channel_id):
        return None

    def beacon(self, session, complete=False):
        self.closed.append((session["session_id"], complete))


@pytest.mark.parametrize(("choice", "offset"), [(CONTINUE, POSITION), (FROM_THE_START, 0)])
def test_the_resume_question_says_where_to_start(kodi, choice, offset):
    from resources.lib.stream import streamsession

    kodi.ANSWERS["contextmenu"] = choice
    assert streamsession.resume_offset(ResumeClient(), RESUME_INFO) == offset


def test_cancelling_where_to_resume_plays_nothing(kodi):
    from resources.lib.stream import streamsession

    kodi.ANSWERS["contextmenu"] = BACK
    with pytest.raises(provider.CancelledError):
        streamsession.resume_offset(ResumeClient(), RESUME_INFO)


def test_cancelling_where_to_resume_as_the_stream_starts_closes_its_session_at_once(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    kodi.ANSWERS["contextmenu"] = BACK
    monkeypatch.setattr(streamsession.parental, "gate", lambda client, channel, programme: None)
    monkeypatch.setattr(streamsession, "_positions_ahead", lambda client, programme: None)
    monkeypatch.setattr(streamsession, "_guide_entry", lambda client, channel, programme: None)
    monkeypatch.setattr(streamsession, "bookmark_info", lambda client, channel, programme, entry: RESUME_INFO)
    client = ResumeClient()
    with pytest.raises(provider.CancelledError):
        streamsession.start_stream(client, {"id": "C1", "media_id": "M"}, {"start": "x", "end": 0})
    assert client.closed == [("S1", True)]


def test_the_beacon_and_the_position_are_sent_on_a_thread_and_a_busy_round_is_left_out(kodi, monkeypatch):
    """The service's loop must not wait for the provider; closing comes after the beacon on its way."""
    import threading

    from resources.lib.stream import streamsession

    release, sent = threading.Event(), []

    class Client:
        def beacon(self, session, complete=False):
            sent.append(("beacon", complete))
            if not complete:
                release.wait(5)  # a slow provider

        def set_bookmark(self, info, seconds, runtime):
            sent.append(("position", seconds))

    class Keys:
        proxy = types.SimpleNamespace(rewriter=types.SimpleNamespace(change_times=[]))

        def __init__(self, *args, **kwargs):
            pass

        def follow(self, *args):
            pass

        def close(self, keep=None):
            pass

    class Player:
        def isPlaying(self):
            return True

        def getTime(self):
            return 120.0

        def getTotalTime(self):
            return 3600.0

    monkeypatch.setattr(streamsession.keyfollower, "KeyFollower", Keys)
    stream = {"session": {"session_id": "S1", "interval": 60}, "channel": {"id": "C1"}, "bookmark": {"id": "B"}}
    session = streamsession.Session(Client(), stream, proxy=None)
    started = time.time()
    session.tick(Player(), now=session.created + 61)  # the position and the beacon due
    assert time.time() - started < 1
    session.tick(Player(), now=session.created + 122)  # due again, but the last round is still sending
    release.set()
    session.close()
    assert sent == [("position", 120.0), ("beacon", False), ("position", 120.0), ("beacon", True)]


def test_a_live_stream_with_a_window_end_is_opened_again_when_due_and_tried_again_a_minute_later(kodi, monkeypatch):
    from resources.lib.stream import streamsession
    from resources.lib.stream import windowrenewal

    class Keys:
        proxy = types.SimpleNamespace(rewriter=types.SimpleNamespace(change_times=[]))

        def __init__(self, *args, **kwargs):
            pass

        def follow(self, *args):
            pass

    class LivePlayer:
        def isPlaying(self):
            return True

        def getTime(self):
            return 3580.0

        def getTotalTime(self):
            return 3600.0  # 20 s behind the live edge

    monkeypatch.setattr(streamsession.keyfollower, "KeyFollower", Keys)
    monkeypatch.setattr(streamsession, "programme_start", lambda client, channel, when: None)
    end = time.time() + 600
    stream = {"session": {"session_id": "S1", "interval": 24 * 3600}, "channel": {"id": "C1"}, "window_end": end}
    renewed = []
    session = streamsession.Session(object(), stream, proxy=None, renew=renewed.append)
    session.tick(LivePlayer(), now=session.renewal.deadline - 1)
    assert renewed == []
    session.tick(LivePlayer(), now=session.renewal.deadline)
    session.tick(LivePlayer(), now=session.renewal.deadline + 1)
    assert renewed == ["before its window ends"]
    session.tick(LivePlayer(), now=end + windowrenewal.RETRY_EVERY)  # still this stream: the tries did not take
    assert renewed == ["before its window ends", "after its window ended"]


def test_a_stream_without_a_window_end_is_not_opened_again(kodi):
    from resources.lib.stream import streamsession

    session = streamsession.Session(object(), {"session": {"session_id": "S1", "interval": 600}, "channel": {"id": "C1"}}, None)
    assert session.renewal is None


def test_where_to_resume_is_asked_through_the_question_given(kodi):
    from resources.lib.stream import streamsession

    class Client:
        def bookmarks(self):
            return [{"id": "B", "time_seconds": 600, "runtime_seconds": 3600}]

    asked = []
    assert streamsession.resume_offset(Client(), {"id": "B"}, ask_resume=lambda s: asked.append(s) or True) == 600
    assert streamsession.resume_offset(Client(), {"id": "B"}, ask_resume=lambda s: False) == 0
    assert streamsession.resume_offset(Client(), {"id": "B"}, resume=True, ask_resume=asked.append) == 0  # Kodi asked
    assert asked == [600]


def test_the_guide_is_asked_once_for_a_programme_watched_back(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    class Client:
        authed = True

        def play_live(self, channel, programme, laps, full_hd=False):
            return {"session": {"session_id": "S1"}}

        def channel_of(self, channel_id):
            return None

        def station_of(self, channel_id):
            return "1001"

    asked = []
    entry = {"program_id": "P1", "title": "News"}
    monkeypatch.setattr(streamsession.onair, "on_air", lambda client, station, when: asked.append(when) or (entry, None))
    monkeypatch.setattr(streamsession.guidedata, "details", lambda found: {"plot": "", "found": found})
    monkeypatch.setattr(streamsession.infopages, "keep_plot", lambda *args: None)
    programme = {"start": "2026-10-28T20:00:00Z", "end": time.time() - 600}
    stream = streamsession._open(Client(), {"id": "C1", "media_id": "M"}, programme, lambda step: None)
    assert asked == [programme["start"]]
    assert stream["details"]["found"] is entry and stream["bookmark"]["program_id"] == "P1"


@pytest.mark.parametrize(("on_air", "title"), [({"description": "Híradó"}, "Híradó"), (None, "M1 HD")])
def test_a_live_channel_played_by_the_service_is_titled_with_the_programme_on_air(kodi, monkeypatch, on_air, title):
    from resources.lib.stream import streamsession

    class Client:
        def channel_of(self, channel_id):
            return {"name": "M1 HD"}

        def station_of(self, channel_id):
            return "1001"

    asked = []
    monkeypatch.setattr(streamsession.onair, "on_air", lambda client, station, when: asked.append(when) or (on_air, None))
    details = streamsession.live_details(Client(), {"id": "C1", "media_id": "M"})
    assert details["title"] == title and time.time() - asked[0] < 5  # what is on now


def test_a_live_title_the_guide_cannot_give_does_not_stop_the_channel(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    def fail(*args):
        raise OSError("no network")

    monkeypatch.setattr(streamsession.onair, "on_air", fail)
    assert streamsession.live_details(types.SimpleNamespace(station_of=lambda cid: "1001"), {"id": "C1"}) is None


class _SleepyProxy:
    def __init__(self):
        self.slept = self.stopped = None

    def sleep(self, reopen):
        self.slept = reopen

    def stop(self):
        self.stopped = True


def test_a_sleeping_session_closes_but_keeps_its_proxy_to_reopen_it(kodi):
    from resources.lib.stream import streamsession

    class Client:
        def beacon(self, session, complete=False):
            pass

    def reopen():
        return "http://127.0.0.1:2"

    proxy = _SleepyProxy()
    stream = {"session": {"session_id": "S1", "interval": 60}, "channel": {"id": "C1"}}
    streamsession.Session(Client(), stream, proxy, reopen=reopen).sleep()
    assert proxy.slept is reopen and not proxy.stopped


def test_only_the_last_programmes_key_changes_are_kept(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    known = {("C1", n): [[n]] for n in range(streamsession.KEPT_KEY_CHANGES + 3)}
    monkeypatch.setattr(streamsession, "_key_changes", known)
    stream = {"session": {"session_id": "S1", "interval": 60}, "channel": {"id": "C1"}}
    streamsession.Session(object(), stream, None)
    assert list(known) == [("C1", n) for n in range(3, streamsession.KEPT_KEY_CHANGES + 3)]


# A synthetic channel's programme (see provider.channels._synthetic) and its watch action.
FILM = {"start_time": "2026-12-20T09:20:00Z", "end_time": "2026-12-20T10:40:00Z", "description": "Film", "program_id": "fake_F"}
WATCH = {"video": {"id": "hu001_F_SD", "video_id": "hu001_F"}, "runtime_seconds": 6578, "program_id": "fake_F"}


class VodClient:
    """A logged-in client with WATCH's position 1200 s in; what it was asked."""

    authed = True

    def __init__(self):
        self.saved = []

    def parental_lock_enabled(self, fetch=True):
        return False

    def watch_action(self, program_id):
        assert program_id == FILM["program_id"]
        return WATCH

    def play_vod(self, title, laps):
        return {"session": {"session_id": "S1"}, "license_url": "L"}

    def channel_of(self, channel_id):
        return {"name": "Telekom FilmKlub", "logo": "logo"}

    def bookmarks(self, details=False):
        # An on-demand title's position is only in the list of every kind.
        return [{"id": "hu001_F", "time_seconds": 1200, "runtime_seconds": 6578, "bookmark_type": "Video"}] if details else []

    def set_vod_bookmark(self, title, seconds):
        self.saved.append((title["program_id"], seconds))


def test_a_synthetic_channels_programme_plays_its_title_from_where_it_was_left_off(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    asked, gated = [], []
    monkeypatch.setattr(
        streamsession.onair, "on_air", lambda client, station, when: asked.append((station, when)) or (FILM, None)
    )
    monkeypatch.setattr(streamsession.parental, "gate", lambda client, channel, programme: gated.append(programme))
    monkeypatch.setattr(streamsession.infopages, "keep_plot", lambda *args: None)
    monkeypatch.setattr(streamsession, "make_proxy", lambda client, stream, start_at=None, unlocked=None: start_at)
    client = VodClient()
    stream, start_at = streamsession.start_vod(
        client,
        streamsession.scheduled_title(client, "SYNTHETIC_12", FILM["start_time"]),
        "SYNTHETIC_12",
        ask_resume=lambda seconds: True,
    )
    assert asked == [("SYNTHETIC_12", FILM["start_time"])] and start_at == 1200 and stream["start_offset"] == 1200
    # Kodi sees a programme from its beginning that lasts the title (see playitem).
    assert stream["programme"]["end"] - streamsession.isotime.stamp(stream["programme"]["start"]) == 6578
    assert stream["vod"] and stream["channel"]["media_id"] == "hu001_F_SD" and stream["details"]["title"] == "Film"
    assert gated[0]["start"] == FILM["start_time"] and "age" in gated[0]
    streamsession.save_bookmark(client, stream["bookmark"], 1500, 6578)
    assert client.saved == [("fake_F", 1500)]


def test_a_synthetic_channel_with_nothing_on_plays_nothing(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    monkeypatch.setattr(streamsession.onair, "on_air", lambda client, station, when: (None, None))
    with pytest.raises(provider.ApiError):
        streamsession.scheduled_title(VodClient(), "SYNTHETIC_12")


def test_a_title_from_continue_watching_starts_as_its_pick_says(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    monkeypatch.setattr(streamsession.parental, "gate", lambda client, channel, programme: None)
    monkeypatch.setattr(streamsession.infopages, "keep_plot", lambda *args: None)
    monkeypatch.setattr(streamsession, "make_proxy", lambda client, stream, start_at=None, unlocked=None: start_at)
    title = {"program_id": "fake_F", "description": "Film"}
    asked = []
    for then, offset in (({"continue": True}, 1200), ({"resume": False}, 0)):
        stream, _ = streamsession.start_vod(VodClient(), dict(title, then=then), ask_resume=asked.append)
        assert stream["start_offset"] == offset and stream["channel"]["id"] == "fake_F"
    assert asked == []  # picked: not asked again


@pytest.mark.parametrize(("lock", "looked_up", "age"), [(True, ["fake_F"], 18), (False, [], None)])
def test_a_title_alone_is_rated_by_its_info_page_under_a_lock(kodi, monkeypatch, lock, looked_up, age):
    # A store row or Continue watching passes no rating: an 18 film must not count as unrated (see parental.locked).
    from resources.lib.stream import streamsession

    gated, asked = [], []
    monkeypatch.setattr(streamsession.parental, "lock_on", lambda client: lock)
    monkeypatch.setattr(streamsession.parental, "gate", lambda client, channel, programme: gated.append(programme))
    monkeypatch.setattr(streamsession.infopages, "keep_plot", lambda *args: None)
    monkeypatch.setattr(streamsession, "make_proxy", lambda client, stream, start_at=None, unlocked=None: start_at)
    monkeypatch.setattr(
        VodClient, "details", lambda self, kind, item_id: asked.append(item_id) or {"ratings": "18"}, raising=False
    )
    streamsession.start_vod(VodClient(), {"program_id": "fake_F", "description": "Film", "then": {"resume": False}})
    assert asked == looked_up and gated[0]["age"] == age


def test_a_title_no_longer_watchable_is_said_so(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    monkeypatch.setattr(VodClient, "watch_action", lambda self, program_id: None)
    with pytest.raises(provider.errors.CatchupExpiredError):
        streamsession.start_vod(VodClient(), {"program_id": "fake_F", "description": "Film"})


def test_a_titles_trailer_plays_from_its_start_and_keeps_no_position(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    monkeypatch.setattr(streamsession.parental, "gate", lambda client, channel, programme: None)
    monkeypatch.setattr(streamsession, "make_proxy", lambda client, stream, start_at=None, unlocked=None: start_at)
    trailer = {
        "video": {"id": "hu001_F_trailer_SD", "video_id": "hu001_F_trailer"},
        "runtime_seconds": 145,
        "program_id": "fake_F",
    }
    monkeypatch.setattr(VodClient, "trailer_action", lambda self, program_id: trailer, raising=False)
    played = []
    monkeypatch.setattr(VodClient, "play_vod", lambda self, title, laps: played.append(title) or {"session": {}})
    stream, start_at = streamsession.start_trailer(VodClient(), {"program_id": "fake_F", "description": "Film - Trailer"})
    assert played == [trailer] and stream["channel"]["media_id"] == "hu001_F_trailer_SD"
    # Not the film's position: neither resumed from nor saved (see Session).
    assert start_at == 0 and stream["bookmark"] is None
    assert stream["programme"]["end"] - streamsession.isotime.stamp(stream["programme"]["start"]) == 145


def test_a_title_without_a_trailer_plays_none(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    monkeypatch.setattr(VodClient, "trailer_action", lambda self, program_id: None, raising=False)
    with pytest.raises(provider.errors.UnplayableError):
        streamsession.start_trailer(VodClient(), {"program_id": "fake_F", "description": "Film"})


def test_a_play_address_opens_its_title_its_trailer_or_its_channels_programme(kodi, monkeypatch):
    from resources.lib.stream import streamsession

    opened = []
    monkeypatch.setattr(streamsession, "start_vod", lambda client, entry, station, laps: opened.append((entry, station)))
    monkeypatch.setattr(streamsession, "start_trailer", lambda client, entry, laps: opened.append((entry, "trailer")))
    monkeypatch.setattr(streamsession, "scheduled_title", lambda client, station, when: {"program_id": "fake_F", "at": when})
    client = VodClient()
    streamsession.open_title(client, {"program": "fake_F", "title": "Film", "then": "resume"})
    streamsession.open_title(client, {"program": "fake_F", "title": "Film", "trailer": 1})
    streamsession.open_title(client, {"station": "SYNTHETIC_12", "start": "2026-12-23T19:00:00Z"})
    # Opened again for Kodi's item: where it started, Kodi resuming itself (nothing asked).
    streamsession.open_title(client, {"station": "SYNTHETIC_12"}, reopened_at="2026-12-23T19:00:00Z")
    assert opened[0] == ({"program_id": "fake_F", "description": "Film", "then": {"resume": True}}, None)
    assert opened[1][0]["description"].startswith("Film – ") and opened[1][1] == "trailer"
    assert opened[2] == ({"program_id": "fake_F", "at": "2026-12-23T19:00:00Z"}, "SYNTHETIC_12")
    assert opened[3] == (
        {"program_id": "fake_F", "at": "2026-12-23T19:00:00Z", "start_time": "2026-12-23T19:00:00Z", "then": {"resume": True}},
        "SYNTHETIC_12",
    )
