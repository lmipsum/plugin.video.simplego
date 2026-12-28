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


def test_a_play_waits_while_the_service_starts(kodi, monkeypatch):
    import xbmc

    from resources.lib.service import quickplay
    from resources.lib.util import kodienv

    assert quickplay.wait_for_service() is False  # no service running: nothing to wait for
    kodi.PROPERTIES[kodienv.SERVICE_STARTING] = "1"
    looks = []

    def look(self, timeout):
        looks.append(timeout)
        kodi.PROPERTIES[quickplay.PROPERTY] = "1 token"  # its play service serves now
        return False

    monkeypatch.setattr(xbmc.Monitor, "waitForAbort", look)
    assert quickplay.wait_for_service() and looks == [quickplay.STARTING_LOOK]


def test_kodi_stopping_ends_the_wait_for_the_service(kodi, monkeypatch):
    import xbmc

    from resources.lib.service import quickplay
    from resources.lib.util import kodienv

    kodi.PROPERTIES[kodienv.SERVICE_STARTING] = "1"
    monkeypatch.setattr(xbmc.Monitor, "waitForAbort", lambda self, timeout: True)
    assert quickplay.wait_for_service() is None


def test_a_service_ready_between_the_two_reads_is_asked(kodi, monkeypatch):
    import xbmcgui

    from resources.lib.service import quickplay
    from resources.lib.util import kodienv

    # The service finishes its start just as the address is first read (empty): its address set, then the mark gone.
    kodi.PROPERTIES[kodienv.SERVICE_STARTING] = "1"
    read = xbmcgui.Window.getProperty

    def get_property(self, key):
        value = read(self, key)
        if key == quickplay.PROPERTY and not value:
            kodi.PROPERTIES[quickplay.PROPERTY] = "1 token"
            kodi.PROPERTIES.pop(kodienv.SERVICE_STARTING, None)
        return value

    monkeypatch.setattr(xbmcgui.Window, "getProperty", get_property)
    assert quickplay.wait_for_service() is True
