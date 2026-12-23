"""The plugin's main menu and its calls."""

from kodiside import continue_at

from resources.lib import clientfactory
from resources.lib.data import channellist


def test_the_main_menu_rows_have_kodis_own_icons(kodi, monkeypatch):
    import xbmcplugin

    from resources.lib import plugin

    added = []
    monkeypatch.setattr(xbmcplugin, "addDirectoryItem", lambda handle, url, li, isFolder=False: added.append(li), raising=False)
    monkeypatch.setattr(clientfactory, "has_login", lambda: True)
    plugin.Plugin(["plugin://plugin.video.simplego/", "1", ""]).run()
    plugin.Plugin(["plugin://plugin.video.simplego/", "1", "?action=mine"]).run()
    icons = [li.art.get("icon") for li in added]
    # No settings row: Kodi's side menu has the add-on's settings. The own lists under "My content", as on the web.
    assert [li.label.split("  ")[0] for li in added][:4] == ["Live channels", "My content", "Filmpremier", "Log out"]
    assert len(icons) == 8 and all(icon and icon.startswith("Default") for icon in icons)
    assert icons[1] == "DefaultTVShows.png"  # Kodi's monitor, as the web player's own


def test_the_main_menu_says_the_channel_and_programme_counts_timing_each(kodi, monkeypatch):
    import xbmcplugin

    from resources.lib import plugin

    channellist.set_deactivated(2, True)
    channellist.set_deactivated(5, True)  # not subscribed: not counted
    channellist.set_deactivated(6, True)  # subscribed, but the parental lock hides it from the lists: not counted
    labels = []
    monkeypatch.setattr(
        xbmcplugin, "addDirectoryItem", lambda handle, url, li, isFolder=False: labels.append(li.label), raising=False
    )
    monkeypatch.setattr(clientfactory, "has_login", lambda: True)

    fetched = []

    class Client:
        authed = True

        def parental_lock_enabled(self, fetch=True):
            fetched.append(fetch)
            return True  # and adult channels hidden: Kodi's lock settings as they come

        def channel_list(self, scope="all", fetch=True):
            fetched.append(fetch)
            if scope == "subscribed":
                return [{"id": i} for i in (1, 2, 3)] + [{"id": 6, "adult": True}]
            if scope == "favourite":
                return [{"id": 1}, {"id": 4}, {"id": 6}]
            return [{"id": i} for i in range(1, 6)] + [{"id": 6, "adult": True}]

        def store_featured(self):
            return []

        def watchlist(self):
            return [{"show_type": "Series"}, {"show_type": "Series"}, {"show_type": "Program"}]

    monkeypatch.setattr(clientfactory, "make_client", Client)
    # No play service running: made here.
    plugin.Plugin(["plugin://plugin.video.simplego/", "1", ""]).run()
    note = "  [I][COLOR grey]%s[/COLOR][/I]"  # beside the row, grey and italic
    # Of the channels the list shows; of the subscribed ones the list shows.
    assert labels[0] == "Live channels" + note % "Subscribed: 3/5"
    labels.clear()
    plugin.Plugin(["plugin://plugin.video.simplego/", "1", "?action=mine"]).run()
    assert labels == [
        "My channels" + note % "Favourite: 1/3 | Deactivated: 1/3",
        "Favourite programmes" + note % "TV shows: 2 | Other: 1",  # Kodi's word for series
        "Rented titles",
        # Nothing beside it: when a programme leaves catch-up varies by channel, and no list says (see continuelist).
        "Continue watching",
    ]
    assert fetched and not any(fetched)  # the kept lists however old: the menu waits for no fetch
    timed = [m for m, level in kodi.LOG if "main menu counts" in m][0]  # the main menu's, then its own lists' menu's
    assert "made here" in timed and "first since" in timed
    assert all(part in timed for part in ("channels", "subscribed", "favourites", "deactivated", "watchlist"))
    # The second time is said so (its own lists' menu was one).
    plugin.Plugin(["plugin://plugin.video.simplego/", "1", ""]).run()
    assert [m for m, _ in kodi.LOG if "main menu counts" in m][-1].endswith("(again)")


def test_the_main_menu_takes_its_counts_from_the_play_service(kodi, monkeypatch):
    import xbmcplugin

    from resources.lib import plugin
    from resources.lib.data import menucounts
    from resources.lib.service import pluginrequests
    from resources.lib.service import quickplay

    continue_at(monkeypatch)

    class Client:
        authed = True

        def sync(self):
            pass

        def parental_lock_enabled(self, fetch=True):
            return False

        def channel_list(self, scope="all", fetch=True):
            return [{"id": 1}]

        def bookmarks(self, details=False):
            return []

        def store_featured(self):
            return []

        def watchlist(self):
            return []

    served = pluginrequests.Lists(Client).menu_counts()
    assert {k: served[k] for k in ("channels", "subscribed", "favourites", "deactivated")} == {
        "channels": 1,
        "subscribed": 1,
        "favourites": 1,
        "deactivated": 0,
    }
    assert served == dict(menucounts.counts(Client()), timed=served["timed"])
    labels, asked = [], []
    monkeypatch.setattr(
        xbmcplugin, "addDirectoryItem", lambda handle, url, li, isFolder=False: labels.append(li.label), raising=False
    )
    monkeypatch.setattr(clientfactory, "has_login", lambda: True)
    monkeypatch.setattr(quickplay, "ask", lambda path, timeout, **q: asked.append(path) or served)
    monkeypatch.setattr(clientfactory, "make_client", lambda: (_ for _ in ()).throw(AssertionError("no client here")))
    plugin.Plugin(["plugin://plugin.video.simplego/", "1", ""]).run()
    assert asked == ["/menu"] and labels[0].endswith("[COLOR grey]Subscribed: 1/1[/COLOR][/I]")
    assert any("main menu counts from the service" in m for m, _ in kodi.LOG)


def test_an_unknown_action_ends_its_listing_quietly(kodi, monkeypatch):
    """An address from an older version (a favourite, a widget) ends its listing as failed, no script error."""
    import xbmcplugin

    from resources.lib import plugin

    ended = []
    monkeypatch.setattr(xbmcplugin, "endOfDirectory", lambda handle, succeeded=True, **kw: ended.append(succeeded), raising=False)
    plugin.Plugin(["plugin://plugin.video.simplego/", "1", "?action=subscribed"]).run()
    assert ended == [False] and any("unknown action: subscribed" in m for m, _ in kodi.LOG)


def test_a_video_not_for_this_device_is_said_so_in_kodis_own_words(kodi):
    from resources.lib import plugin
    from resources.lib import provider

    plugin.tell(provider.errors.DeviceUnsupportedError("HTTP 469, code 3067"), "plugin://x/", "4K teszt (díjmentes)")
    plugin.tell(provider.errors.DeviceUnsupportedError("HTTP 469, code 3067"), "plugin://x/")  # no title known
    said = [m for m, kind in kodi.LOG if kind == "ok"]
    assert said == [
        "4K teszt (díjmentes) can't be played. Check the log for more information about this message.",
        "One or more items failed to play. Check the log for more information about this message.",
    ]


def test_a_trailer_gone_since_is_said_so_in_kodis_own_words(kodi):
    from resources.lib import plugin
    from resources.lib import provider

    plugin.tell(provider.errors.UnplayableError("fake_1_movie has no trailer"), "plugin://x/", "Michael")
    assert [m for m, kind in kodi.LOG if kind == "ok"] == [
        "Michael can't be played. Check the log for more information about this message."
    ]
