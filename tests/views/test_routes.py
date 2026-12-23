"""Each plugin action's view, whether it lists a folder, and where it is in the menu."""

import os
import re

from resources.lib import kodiutil
from resources.lib.views import routes


def test_every_settings_button_runs_an_action_of_the_plugin():
    with open(os.path.join(kodiutil.ADDON_PATH, "resources", "settings.xml"), encoding="utf-8") as f:
        actions = re.findall(r"RunPlugin\(plugin://plugin\.video\.simplego/\?action=(\w+)", f.read())
    assert "tv_refresh" in actions
    assert [a for a in actions if a not in routes.ROUTES] == []


def test_every_route_names_a_view_class_with_its_action():
    import importlib

    for action, route in routes.ROUTES.items():
        view = getattr(importlib.import_module("resources.lib.views." + route.module), route.view)
        assert callable(getattr(view, "do_" + action))


def test_each_list_names_where_it_is_in_the_menu():
    """Kodi's breadcrumb (top left) shows the plugin category; without one, only "Videos"."""

    def category(action):
        return routes.ROUTES[action].category

    assert category("channels") == (30001,)
    # The own lists under "My content", as the web player's "Saját tartalmak".
    assert category("mine") == (30291,)
    assert category("mychannels") == (30291, 30175)
    assert category("watchlist") == category("seasons") == (30291, 30168)
    assert category("continue") == (30291, 30188)
    assert category("filmpremier") == category("rail") == category("film_search") == (30282,)
    assert category("rentals") == (30291, 30283)
    assert category("root") == ()


def test_only_the_lists_end_as_a_listing():
    listings = [action for action in routes.ROUTES if routes.is_listing(action)]
    store = ["filmpremier", "rail", "film_search", "rentals", "featured", "episodes"]
    assert listings == ["root", "mine", "channels", "mychannels", "watchlist", "seasons", "continue"] + store
    assert not routes.is_listing("play") and not routes.is_listing("unknown")


def test_a_lists_breadcrumb_starts_with_the_add_on_under_estuary_where_the_skin_would_not_name_it(kodi, monkeypatch):
    import xbmcplugin

    from resources.lib.views import rows

    set_to = []
    monkeypatch.setattr(xbmcplugin, "setPluginCategory", lambda handle, category: set_to.append(category), raising=False)
    rows.set_category(1, [])  # the main menu
    rows.set_category(1, ["My content", "Favourite programmes"])
    rows.set_category(1, ["My content", "Continue watching"], typed=True)  # Estuary names the add-on itself
    monkeypatch.setattr(kodi.xbmc, "getSkinDir", lambda: "skin.arctic.zephyr")
    rows.set_category(1, ["My content"])
    name = kodiutil.name()
    assert set_to == [name, name + " / My content / Favourite programmes", "My content / Continue watching", "My content"]
    # The lists with a content type say so.
    typed = ["continue", "rail", "film_search", "rentals", "featured", "episodes"]
    assert [a for a, r in routes.ROUTES.items() if r.typed] == typed
