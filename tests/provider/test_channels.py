"""The channel lists: kept in a file every client shares, the subscription when the server cannot say."""

import json
import time

from providerfakes import FakeApi
from providerfakes import FakeAuth

from resources.lib import provider
from resources.lib.provider import auth
from resources.lib.provider import channels
from resources.lib.provider import core
from resources.lib.provider import statefile
from resources.lib.util import sharedfile


def test_an_unknown_subscription_lets_the_server_decide(tmp_path):
    def down(path, params):
        raise provider.ApiError("down")

    state = statefile.State(str(tmp_path / "session.json"))
    login = FakeAuth(down)
    lists = channels.Channels(state, None, login, sharedfile.SharedJson(str(tmp_path / "channels.json"), state.lock))
    assert lists.subscribed_ids() is None
    login.authed = False  # no login: no subscription to know
    assert lists.subscribed_ids() is None


def test_the_channel_lists_are_kept_in_their_own_file_every_client_shares(tmp_path):
    lists = {"subscribed": {"list": [{"id": "1"}]}, "favourite": {"list": [{"id": "2"}]}}
    (tmp_path / "session.json").write_text(json.dumps({"channels_cache": lists, "device_id": "d"}))
    (tmp_path / "channels.json").write_text(json.dumps(lists))
    first, second = provider.Client(str(tmp_path)), provider.Client(str(tmp_path))
    assert second.channel_of("2") == {"id": "2"}
    # Up to 0.8.150 the lists were in the state: that copy goes, the rest of the state stays.
    assert json.loads((tmp_path / "session.json").read_text()) == {"device_id": "d"}
    first.channels.forget("favourite")
    assert second.channel_of("2") is None  # another client's change taken up
    assert second.channel_of("1") == {"id": "1"}
    second.logout()  # the next account's lists are its own
    assert first.channel_of("1") is None
    assert json.loads((tmp_path / "session.json").read_text()) == {"device_id": "d"}


def test_guest_mode_keeps_the_public_channel_list(tmp_path):
    asked = []

    def guest_call(path, params):
        asked.append(path)
        return {"channels": [], "serviceCollection_service_map": {}, "services_map": {}}

    state = statefile.State(str(tmp_path / core.STATE_FILE))  # never logged in
    api = FakeApi(state, guest=guest_call)  # nothing sent with a login: no answers for it
    login = auth.Auth(state, api)
    assert not login.authed
    kept = sharedfile.SharedJson(str(tmp_path / "channels.json"), state.lock)
    channels.Channels(state, api, login, kept).list(scope="subscribed")  # no subscription without a login: the public list
    assert asked == ["/epg/channel"]
    assert "guest" in json.loads((tmp_path / "channels.json").read_text()) and api.sent == []


def test_the_subscription_fetched_again_replaces_a_kept_one_still_in_date(tmp_path, monkeypatch):
    # A bonus channel left the subscription after the list was kept (see playback.Playback._refuse_unsubscribed).
    state = statefile.State(str(tmp_path / "session.json"))
    lists = channels.Channels(state, None, FakeAuth(), sharedfile.SharedJson(str(tmp_path / "channels.json"), state.lock))
    answers = [[{"id": "11", "radio": False}, {"id": "7", "radio": False}], [{"id": "7", "radio": False}]]
    monkeypatch.setattr(lists, "_fetch_channels", lambda scope: answers.pop(0))
    assert lists.subscribed_ids() == {"11", "7"}
    assert lists.subscribed_ids() == {"11", "7"}  # kept: not fetched again
    assert lists.refetch_subscribed_ids() == {"7"}
    assert lists.subscribed_ids() == {"7"}  # the new one kept


def test_a_summary_takes_the_kept_list_however_old(tmp_path, monkeypatch):
    state = statefile.State(str(tmp_path / "session.json"))
    lists = channels.Channels(state, None, FakeAuth(), sharedfile.SharedJson(str(tmp_path / "channels.json"), state.lock))
    answers = [[{"id": "11", "radio": False}], [{"id": "7", "radio": False}]]
    monkeypatch.setattr(lists, "_fetch_channels", lambda scope: answers.pop(0))
    assert lists.list(scope="subscribed", fetch=False) == [{"id": "11", "radio": False}]  # none kept: fetched
    later = time.time() + 10 * core.LINEUP_TTL
    monkeypatch.setattr(time, "time", lambda: later)
    assert lists.list(scope="subscribed", fetch=False) == [{"id": "11", "radio": False}]  # old, kept
    assert lists.list(scope="subscribed") == [{"id": "7", "radio": False}]  # a list shown renews it


# The whole map's answer with a synthetic channel (seen 2026-12-20: FilmKlub titles on demand for a while).
SYNTHETIC = {
    "title": "Telekom FilmKlub",
    "type": "synthetic",
    "channel_number": 12,
    "station_id": "SYNTHETIC_12",
    "channel_logo": "https://logo/12.png",
    "media_id": "",
    "is_catchup_enabled": False,
}


def _whole_map(path, params):
    channel = {"title": "M4 Sport", "station_id": "1001", "service_collection_id": 5, "channel_number": 4}
    return {
        "channels": [channel, SYNTHETIC] if params.get("includeSyntheticChannels") == "true" else [channel],
        "serviceCollection_service_map": {"5": {"service_ids": ["s"]}},
        "services_map": {"s": {"media_id": "LIVE$4"}},
    }


def test_the_synthetic_channels_are_asked_for_and_kept_apart_from_the_playing_ones(tmp_path):
    state = statefile.State(str(tmp_path / "session.json"))
    login = FakeAuth(_whole_map)
    lists = channels.Channels(state, None, login, sharedfile.SharedJson(str(tmp_path / "channels.json"), state.lock))
    assert [c["station_id"] for c in lists.list()] == ["1001"]
    assert lists.synthetic() == [
        {
            "id": "SYNTHETIC_12",
            "station_id": "SYNTHETIC_12",
            "name": "Telekom FilmKlub",
            "number": 12,
            "logo": "https://logo/12.png",
            "media_id": "",
            "catchup": False,
            "adult": False,
            "radio": False,
            "genres": [],
            "synthetic": True,
        }
    ]
    assert len(login.calls) == 1  # one list for both
    assert lists.channel_of("SYNTHETIC_12")["name"] == "Telekom FilmKlub"  # its programmes' channel when played


def test_a_list_kept_before_the_synthetic_channels_is_fetched_again_even_for_a_summary(tmp_path):
    state = statefile.State(str(tmp_path / "session.json"))
    kept = sharedfile.SharedJson(str(tmp_path / "channels.json"), state.lock)
    kept.change(lambda lists: lists.update(all={"at": time.time(), "map": None, "list": []}))
    lists = channels.Channels(state, None, FakeAuth(_whole_map), kept)
    assert [c["station_id"] for c in lists.list(fetch=False)] == ["1001"] and lists.synthetic()
