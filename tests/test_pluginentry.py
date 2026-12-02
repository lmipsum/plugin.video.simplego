"""The plugin's entry point: a play through the service where it can, else the whole plugin, marked as busy meanwhile."""

import pytest

from resources.lib import pluginentry
from resources.lib.util import pluginbusy

PLAY = ["plugin://plugin.video.simplego/", "1", "?action=play&id=c1"]
MENU = ["plugin://plugin.video.simplego/", "1", "?action=channels"]


class Ways:
    """Records which way each call went, and whether it was marked busy then.

    :param service_plays: what the service answers: whether it played the channel
    """

    def __init__(self, kodi):
        self.kodi = kodi
        self.taken = []
        self.service_plays = True

    def busy(self):
        return bool(self.kodi.PROPERTIES.get(pluginbusy.PROPERTY))

    def service(self, argv, started):
        self.taken.append(("service", self.busy()))
        return self.service_plays

    def plugin(self, argv, started, imported):
        self.taken.append(("plugin", self.busy()))


@pytest.fixture
def ways(kodi, monkeypatch):
    from resources.lib import plugin
    from resources.lib.service import quickplay

    recorded = Ways(kodi)
    monkeypatch.setattr(quickplay, "run", recorded.service)
    monkeypatch.setattr(plugin, "run", recorded.plugin)
    return recorded


def test_a_play_goes_through_the_service_marked_as_busy(ways):
    pluginentry.run(PLAY, 0)
    assert ways.taken == [("service", True)] and not ways.busy()


def test_a_play_the_service_cannot_take_loads_the_whole_plugin(ways):
    ways.service_plays = False
    pluginentry.run(PLAY, 0)
    assert ways.taken == [("service", True), ("plugin", True)]


def test_any_other_call_loads_the_whole_plugin(ways):
    pluginentry.run(MENU, 0)
    assert ways.taken == [("plugin", True)]
