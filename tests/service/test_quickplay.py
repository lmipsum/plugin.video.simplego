"""The fast play path."""


def test_only_a_live_play_marks_its_channel():
    from resources.lib.service import quickplay

    assert quickplay.playing_mark({"id": "C1", "media": "M"}) == "C1"
    # Watched back or restarted from its beginning: no live channel to mark (and an earlier mark goes).
    assert quickplay.playing_mark({"id": "C1", "media": "M", "programme": "2026-10-28T20:00:00Z~..."}) == ""


def test_an_on_demand_titles_play_goes_to_the_service_with_kodis_answer():
    from resources.lib.service import quickplay

    argv = ["plugin://x/", "1", "", "resume:true"]
    title = {"action": "vod", "program": "fake_F", "title": "Film", "then": "kodi"}
    assert quickplay._request(title, argv) == ("/vod", {"program": "fake_F", "title": "Film", "then": "resume"})
    assert quickplay._request(dict(title, action="trailer", then=""), argv) == (
        "/vod",
        {"program": "fake_F", "title": "Film", "trailer": 1},
    )
    channel = {"action": "vod", "station": "SYNTHETIC_12", "start": "2026-12-23T20:00:00Z"}
    assert quickplay._request(channel, argv) == ("/vod", {"station": "SYNTHETIC_12", "start": "2026-12-23T20:00:00Z"})
    # A channel's play needs its media; anything else is the plugin's.
    assert quickplay._request({"action": "play", "id": "C1", "stream": "M"}, argv) == ("/play", {"id": "C1", "media": "M"})
    assert quickplay._request({"action": "play", "id": "C1"}, argv) is None
    assert quickplay._request({"action": "channels"}, argv) is None
