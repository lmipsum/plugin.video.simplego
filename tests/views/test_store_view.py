"""The on-demand store's lists: Filmpremier's genres, a genre's films, the film search, the rented titles."""

import time
from urllib.parse import parse_qsl
from urllib.parse import urlsplit

from kodiside import G

from resources.lib import clientfactory
from resources.lib.util import localtime
from resources.lib.views import store

FRONT = {"id": "5fd35f4baa99230001e6c569", "page_id": "5fd35f4baa99230001e6c569", "title": "FŐOLDAL"}
FILMPREMIER = {"id": "5fd36f0eaa99230001e6c56b", "page_id": "5fd36f0eaa99230001e6c56b", "title": "FILMPREMIER"}
STORE = "HubsAndFeeds-VideotekaStore"


def _rail(rail_id, title, name, store_id=STORE):
    return {
        "id": rail_id,
        "title": title,
        "name": name,
        "flow": "X",
        "store_id": store_id,
        "end_point": "home/component/%s/assets" % rail_id,
    }


def _asset(asset_id, title, year=2026):
    portrait = "https://img/%s/2x3/posterxxlarge.jpg" % asset_id
    landscape = "https://img/%s/16x9/keyartxxlarge.jpg" % asset_id
    return {
        "id": asset_id,
        "title": title,
        "type": "Movie",
        "thumbnail": landscape,
        "layout_thumbnails": {"landscape": landscape, "portrait": portrait},
        "portraitThumbnail": portrait,
        "ratings": "6+",
        "release_year": year,
    }


def _watch(program_id, end="2026-12-28T22:59:00Z"):
    return {"program_id": program_id, "runtime_seconds": 6000, "end": end, "video": {"id": program_id + "_video"}}


# The front page's gift films as the web player had them (2026-12-23): Michael's HD title plays (its
# watch action has the HD video first), Toy Story 5's HD title does not, its SD one does.
GIFTS = [
    _asset("fake_1130115_1030_movie", "Michael"),
    _asset("fake_1140934HD_1028_movie", "Toy Story 5"),
    _asset("fake_1140934_1028_movie", "Toy Story 5"),
]
# A greyed title's click: its offers (see StoreViews.do_store_unavailable).
UNAVAILABLE = {"action": "store_unavailable", "program": "fake_36118_1076_movie"}
RENTABLE = _asset("fake_36118_1076_movie", "Kölcsönözhető", 2024)
WATCHES = {
    "fake_1130115_1030_movie": _watch("fake_1130115_1030_movie"),
    "fake_1140934HD_1028_movie": None,
    "fake_1140934_1028_movie": _watch("fake_1140934_1028_movie"),
    "fake_36118_1076_movie": None,
    "fake_rented_movie": _watch("fake_rented_movie", "2026-12-25T10:00:00Z"),
}


class Client:
    authed = True

    def __init__(self, rented=()):
        self.rented = list(rented)
        self.fresh = []

    def store_categories(self):
        return [FRONT, FILMPREMIER], FRONT["page_id"]

    def store_rails(self, page):
        if page["page_id"] == FRONT["page_id"]:
            return [
                _rail("personal", "Személyes ajánlatok", "Personal Recommendation", "HubsAndFeeds-DefaultMagyarMain"),
                _rail("gifts", "Ajándékfilmek karácsonyra", "Gift movies for Christmas"),
                _rail("help", "Telekom TV segítség", "Telekom TV help"),
            ]
        return [_rail("action", "Akció", "Action"), _rail("kanape", "Kanapé TV válogatás", "Kanapé TV selection")]

    def store_titles(self, rail, offset=0):
        return (GIFTS + [RENTABLE], 20) if offset == 0 else ([RENTABLE], -1)

    def store_featured(self):
        return [{"title": "Ajándékfilmek karácsonyra", "note": "", "image": "", "rail": _rail("gifts", "Ajándékfilmek", "Gift")}]

    def rented_titles(self):
        return self.rented

    def watch_actions(self, program_ids, fresh=()):
        self.fresh.append(set(fresh))
        return {i: WATCHES[i] for i in program_ids}

    def bookmarks(self, details=False):
        # As the provider: an on-demand title's position is only in the list of every kind (see personal.bookmarks).
        mark = {"bookmark_type": "Video", "program_id": "fake_1130115_1030_movie", "time_seconds": 600, "runtime_seconds": 6000}
        return [mark] if details else []

    def watchlist(self):
        return [{"id": "fake_1130115_1030_movie", "playback_type": "VOD"}]

    def with_trailers(self, program_ids):
        return {"fake_36118_1076_movie"} & set(program_ids)


def _run(kodi, monkeypatch, query, client):
    import xbmcplugin

    from resources.lib import plugin
    from resources.lib.data import infopages

    added = []
    monkeypatch.setattr(
        xbmcplugin, "addDirectoryItem", lambda h, url, li, isFolder=False: added.append((url, li, isFolder)), raising=False
    )
    monkeypatch.setattr(infopages, "pages_for", lambda client, keys, out_dir, full=True: {})
    monkeypatch.setattr(localtime, "local_date", lambda stamp: time.strftime("%Y-%m-%d", time.gmtime(stamp)))
    monkeypatch.setattr(clientfactory, "make_client", lambda: client)
    plugin.Plugin(["plugin://plugin.video.simplego/", "1", query]).run()
    return added


def _params(url):
    return dict(parse_qsl(urlsplit(url).query))


def test_filmpremier_lists_the_search_then_its_genres_with_kodis_genre_icons_if_the_pack_is_enabled(kodi, monkeypatch):
    kodi.CONDITIONS["System.AddonIsEnabled(resource.images.moviegenreicons.transparent)"] = True
    search, action, kanape = _run(kodi, monkeypatch, "?action=filmpremier", Client())
    assert search[1].label == "Search" and _params(search[0])["action"] == "film_search_ask" and not search[2]
    assert action[1].label == "Akció" and action[2]
    assert action[1].art["icon"] == "resource://resource.images.moviegenreicons.transparent/Action.png"
    assert kanape[1].art["icon"] == "DefaultGenre.png"  # the pack has no icon of that name
    assert _params(action[0]) == {"action": "rail", "page": FILMPREMIER["page_id"], "page_title": "FILMPREMIER", "rail": "action"}


def test_without_the_genre_icon_pack_every_genre_has_kodis_own_genre_icon(kodi, monkeypatch):
    _, action, _ = _run(kodi, monkeypatch, "?action=filmpremier", Client())
    assert action[1].art["icon"] == "DefaultGenre.png"


def test_the_genre_icons_match_the_packs_names_whatever_their_case_and_the_obvious_others():
    assert store.genre_icon("Sci-fi").endswith("/Sci-Fi.png")
    assert store.genre_icon("Romantic").endswith("/Romance.png")
    assert store.genre_icon("Hungarian movies") == "DefaultGenre.png"


def test_a_genres_films_play_or_are_greyed_and_a_films_hd_and_sd_are_one_row(kodi, monkeypatch):
    client = Client(rented=[_asset("fake_36118_1076_movie", "Kölcsönözhető", 2024)])
    query = "?action=rail&page=%s&page_title=FILMPREMIER&rail=action" % FILMPREMIER["page_id"]
    michael, toy_story, rentable, following = _run(kodi, monkeypatch, query, client)
    # Michael resumes where it was left off (Kodi asks); it says until when it plays.
    url, li, folder = michael
    assert li.getVideoInfoTag()["Year"] == 2026  # shown by Kodi's film views themselves, not in the label
    assert li.label == "Michael" and li.properties["IsPlayable"] == "true" and not folder
    assert _params(url) == {"action": "vod", "program": "fake_1130115_1030_movie", "title": "Michael", "then": "kodi"}
    tag = li.getVideoInfoTag()
    assert tag["ResumePoint"] == (600.0, 6000.0) and tag["ProductionCode"] == "Until 2026-12-28" and tag["MediaType"] == "movie"
    assert li.art["poster"].endswith("fake_1130115_1030_movie/2x3/posterxxlarge.jpg")
    # Toy Story 5: its HD title does not play, its SD one does; one row, the SD one's.
    assert toy_story[1].label == "Toy Story 5" and _params(toy_story[0])["program"] == "fake_1140934_1028_movie"
    # Rentable: greyed, "Not available"; a click says where to rent it. Rented: its kept answer is asked again.
    assert rentable[1].label == G % ("Kölcsönözhető  [I]%s[/I]" % (G % "Not available"))
    assert rentable[1].properties["IsPlayable"] == "false" and _params(rentable[0]) == UNAVAILABLE
    assert client.fresh == [{"fake_36118_1076_movie"}]
    # The next page.
    assert following[1].label == "Next page" and following[2] and _params(following[0])["offset"] == "20"


def test_the_rented_titles_list_those_that_play_now_the_soonest_to_stop_first(kodi, monkeypatch):
    rented = [_asset("fake_1130115_1030_movie", "Michael"), _asset("fake_rented_movie", "Kikölcsönzött", 2025), RENTABLE]
    client = Client(rented=rented)
    added = _run(kodi, monkeypatch, "?action=rentals", client)
    assert [li.label for _, li, _ in added] == ["Kikölcsönzött", "Michael"]  # one ended: not listed
    assert [li.getVideoInfoTag()["ProductionCode"] for _, li, _ in added] == ["Until 2026-12-25", "Until 2026-12-28"]
    assert client.fresh == [{"fake_1130115_1030_movie", "fake_rented_movie", "fake_36118_1076_movie"}]


def test_a_featured_slides_films_are_listed_as_a_genres(kodi, monkeypatch):
    michael, toy_story, rentable, following = _run(kodi, monkeypatch, "?action=featured&rail=gifts", Client())
    assert michael[1].label == "Michael" and _params(rentable[0]) == UNAVAILABLE
    assert _params(following[0]) == {"action": "featured", "rail": "gifts", "offset": "20"}


def test_the_main_menu_has_a_row_for_each_featured_slide_first(kodi, monkeypatch):
    from resources.lib.service import quickplay

    slides = [{"title": "Ajándékfilmek karácsonyra", "note": "DECEMBER 23-TÓL 28-IG", "image": "i.jpg", "rail": {"id": "gifts"}}]
    monkeypatch.setattr(quickplay, "ask", lambda path, timeout, **query: {"featured": slides, "timed": []})
    monkeypatch.setattr(clientfactory, "has_login", lambda: True)
    gifts, channels = _run(kodi, monkeypatch, "", Client())[:2]
    title = "[COLOR selected]Ajándékfilmek karácsonyra[/COLOR]"  # in Estuary's theme's highlight
    assert gifts[1].label == "%s  [I]%s[/I]" % (title, G % "DECEMBER 23-TÓL 28-IG") and gifts[2]
    assert gifts[1].art["fanart"] == "i.jpg" and _params(gifts[0]) == {"action": "featured", "rail": "gifts"}
    assert _params(channels[0]) == {"action": "channels"}


def test_a_found_programme_on_the_channels_is_picked_from_its_airings(kodi, monkeypatch):
    class Searching(Client):
        def search_films(self, text, offset=0):
            on_tv = {"id": "31303031ThirdParty373532363935", "name": "Michael", "release_year": 2026, "station_ids": ["1", "2"]}
            film = {"id": "fake_1130115_1030_movie", "name": "Michael", "release_year": 2026, "poster_image_url": "p"}
            return [film, on_tv], True

    on_demand, on_tv, following = _run(kodi, monkeypatch, "?action=film_search&text=michael", Searching())
    assert _params(on_demand[0])["action"] == "vod"
    assert _params(on_tv[0]) == {"action": "pick", "id": "31303031ThirdParty373532363935", "kind": "program"}
    assert on_tv[1].label == "Michael" and on_tv[1].getVideoInfoTag()["ProductionCode"] == "On the channels"
    assert _params(following[0]) == {"action": "film_search", "text": "michael", "offset": "2"}


def test_the_search_asks_for_its_text_with_kodis_keyboard_then_lists_what_is_found(kodi, monkeypatch):
    kodi.ANSWERS["input"] = "toy story"
    _run(kodi, monkeypatch, "?action=film_search_ask", Client())
    assert ("Container.Update(plugin://plugin.video.simplego/?action=film_search&text=toy+story)", "builtin") in kodi.LOG


def test_end_to_end_a_genres_and_a_featured_slides_films_play_through_the_real_client(kodi, monkeypatch, tmp_path):
    """The client's store and the views together, on answers shaped as the web player had them (2026-12-23)."""
    from resources.lib import provider

    client = provider.Client(str(tmp_path))
    action = {
        "id": "639ae8d824e9b800015766a8",
        "title": "Animáció",
        "store_id": STORE,
        "cta": {"deeplink": "magiotv://subpage/639ae8d824e9b800015766a8?title=Animation&type=discovery"},
        "content_details": {"type": "discovery", "end_point": "home/component/639ae8d824e9b800015766a8/assets"},
    }
    gifts = {"title": "Megnézem", "deeplink": "magiotv://subpage/6b2b02fe110cf00d32522456"}
    videos = {
        "fake_1130115_1030_movie": [{"id": "hu001_1030_1130115HD_Jitp_Reach_HD", "quality": "ReachHD"}, {"id": "SD"}],
        "fake_1140934_1028_movie": [{"id": "hu001_1028_1140934_Jitp_Reach_SD", "quality": "ReachSD"}],
    }

    def answer(path, params):
        if path == "/home/root/categories":
            return {"categories": [FRONT, FILMPREMIER], "default_category_id": FRONT["page_id"]}
        if path.startswith("/home/page/"):
            return {"components": [{"id": "hl", "template_id": "HIGHLIGHT"}, action], "next_offset": -1}
        if path == "/home/component/hl/highlights":
            details = {"title": "Kalapos macska", "cta": {"deeplink": "magiotv://details/fake_1161289_99990098_movie"}}
            return {"highlights": [{"title": "Ajándékfilmek", "sub_title": "DECEMBER 23-TÓL 28-IG", "cta": gifts}, details]}
        if path == "/home/component/6b2b02fe110cf00d32522456":
            return dict(action, id="6b2b02fe110cf00d32522456", title="Ajándékfilmek karácsonyra")
        if path.endswith("/assets"):
            return {"assets": GIFTS + [RENTABLE], "next_offset": -1}
        if path == "/watchlist/v2/items":
            return {"items": []}
        if path == "/transaction/me/all":
            return {"next_offset": -1, "assets": [], "cache_ttl": "0"}
        program_id = path.split("/")[3]
        watch = [
            {"program_id": program_id, "runtime_seconds": 6000, "end": "2026-12-28T22:59:00Z", "video": v}
            for v in videos.get(program_id, [])
        ]
        return {"actions": {"watch": watch, "trailer": [{}]}}

    monkeypatch.setattr(client.auth, "call", lambda path, flow, step=None, params=None, **kw: answer(path, params or {}))
    monkeypatch.setattr(type(client.auth), "authed", property(lambda self: True))
    monkeypatch.setattr(client.personal, "bookmarks", lambda details=False: [])
    _, genre = _run(kodi, monkeypatch, "?action=filmpremier", client)
    michael, toy_story, rentable = _run(kodi, monkeypatch, "?" + urlsplit(genre[0]).query, client)
    assert _params(michael[0])["program"] == "fake_1130115_1030_movie" and michael[1].properties["IsPlayable"] == "true"
    assert _params(toy_story[0])["program"] == "fake_1140934_1028_movie"
    assert _params(rentable[0]) == UNAVAILABLE
    # The featured slide's row opens its rail's films, as a genre's.
    (featured,) = client.store_featured()
    assert (featured["title"], featured["note"]) == ("Ajándékfilmek", "DECEMBER 23-TÓL 28-IG")
    michael, toy_story, rentable = _run(kodi, monkeypatch, "?action=featured&rail=" + featured["rail"]["id"], client)
    assert _params(michael[0])["program"] == "fake_1130115_1030_movie" and _params(toy_story[0])["action"] == "vod"


# A rentable Filmpremier film's and a FilmKlub film's offers, as their actions had them (2026-12-23).
RENT = {"transaction_type": "Rent", "price": 699, "currency": "HUF", "quality": "SD", "content_expiry_message": "2 nap"}
FILMKLUB = {"transaction_type": "Subscription", "price": 1500, "currency": "HUF", "package_name": "FilmKlub"}


def test_a_greyed_films_click_says_its_offers_and_prices_on_the_website(kodi, monkeypatch):
    class Offering(Client):
        def title_offers(self, program_id):
            return [RENT, FILMKLUB, {"transaction_type": "Unknown", "price": 1}]

    _run(kodi, monkeypatch, "?action=store_unavailable&program=fake_36118_1076_movie", Offering())
    lines = ["Available on the Telekom TV GO website:", "Rent: 699 Ft, 2 nap (SD)", "FilmKlub subscription: 1500 Ft/month"]
    assert [m for m, kind in kodi.LOG if kind == "ok"] == ["\n".join(lines)]


def test_a_greyed_film_without_offers_is_said_not_available(kodi, monkeypatch):
    class Offerless(Client):
        def title_offers(self, program_id):
            return []

    _run(kodi, monkeypatch, "?action=store_unavailable&program=x", Offerless())
    assert [m for m, kind in kodi.LOG if kind == "ok"] == ["Not available"]


def test_a_found_film_without_a_poster_has_its_ids_and_a_genres_page_its_genres(kodi, monkeypatch):
    from resources.lib.data import storetitles

    found = storetitles.from_search({"id": "fake_1140934_1028_movie", "name": "Toy Story 5"})
    assert found["poster"].endswith("/program/fake-1140934-1028-movie/2x3/keyartxlarge.jpg")
    li = store.title_item(found, None, {"genres": ["Animáció"]}, None, None)
    assert li.getVideoInfoTag()["Genres"] == ["Animáció"]


def test_a_genres_films_go_onto_the_favourite_programmes_or_off_them(kodi, monkeypatch):
    import xbmcgui

    menus = []
    monkeypatch.setattr(xbmcgui.ListItem, "addContextMenuItems", lambda self, items: menus.append(items), raising=False)
    query = "?action=rail&page=%s&page_title=FILMPREMIER&rail=action" % FILMPREMIER["page_id"]
    _run(kodi, monkeypatch, query, Client(rented=[]))
    (michael,), (toy_story,), (rentable,) = menus
    # Michael is a favourite already: off; the others on, as films (not series).
    assert michael[0] == "Remove from favourites" and "on=0" in michael[1] and "kind=program" in michael[1]
    assert [toy_story[0], rentable[0]] == ["Add to favourites", "Add to favourites"] and "on=1" in rentable[1]


def test_a_genres_films_with_a_trailer_have_kodis_trailer_button(kodi, monkeypatch):
    query = "?action=rail&page=%s&page_title=FILMPREMIER&rail=action" % FILMPREMIER["page_id"]
    michael, toy_story, rentable, _ = _run(kodi, monkeypatch, query, Client(rented=[]))
    # The rentable film has one: played as a trailer, with its title; the others none.
    trailer = rentable[1].getVideoInfoTag()["Trailer"]
    assert _params(trailer) == {"action": "trailer", "program": "fake_36118_1076_movie", "title": "Kölcsönözhető"}
    assert "Trailer" not in michael[1].getVideoInfoTag() and "Trailer" not in toy_story[1].getVideoInfoTag()


def test_a_featured_slides_title_is_left_as_it_is_under_another_skin(kodi, monkeypatch):
    from resources.lib.views import rows

    monkeypatch.setattr(kodi.xbmc, "getSkinDir", lambda: "skin.arctic.zephyr")
    assert rows.highlighted("Ajándékfilmek") == "Ajándékfilmek"


# "Mindentudás Egyeteme" in "Díjmentes műsorok" (seen 2026-12-23): a series; its episodes play on demand
# until 2099, their season's list has no watch actions (their own pages have).
SERIES = dict(_asset("series_400_1023", "Mindentudás Egyeteme", 2006), type="TVShow", content_type="Series")
EPISODES = [
    {
        "id": "fake_2628RELIC_1023",
        "number": "1",
        "name": "Agrártudomány - Horn Péter: Agrárgazdaság - EU-kitekintéssel",
        "actions": {"catchup_schedules": [], "schedules": []},
        "poster": "https://img/fake-2628relic-1023.jpg",
        "plot": "Horn Péter: Agrárgazdaság - EU-kitekintéssel",
        "year": 2006,
        "ratings": "12+",
    },
    {"id": "fake_gone_1023", "number": "2", "name": "Elment", "actions": {}, "poster": None, "plot": "", "year": None},
]


class SeriesClient(Client):
    def store_titles(self, rail, offset=0):
        return [SERIES], -1

    def details(self, kind, item_id):
        assert (kind, item_id) == ("series", "series_400_1023")
        return {"name": "Mindentudás Egyeteme", "seasons": [{"id": "series_400_1023_7", "number": 7, "display_name": "Évad 7"}]}

    def season(self, series_id, season_id, number):
        assert (series_id, season_id, number) == ("series_400_1023", "series_400_1023_7", 7)
        return EPISODES

    def watch_actions(self, program_ids, fresh=()):
        assert "series_400_1023" not in program_ids  # a series has no watch action of its own
        watch = dict(_watch("fake_2628RELIC_1023", "2099-12-29T23:00:00Z"), runtime_seconds=2627)
        return {i: watch if i == "fake_2628RELIC_1023" else None for i in program_ids}


def test_a_genres_series_opens_its_seasons_and_a_season_its_episodes_played_as_the_stores_films(kodi, monkeypatch):
    import xbmcgui

    menus = []
    monkeypatch.setattr(xbmcgui.ListItem, "addContextMenuItems", lambda self, items: menus.append(items), raising=False)
    query = "?action=rail&page=%s&page_title=FILMPREMIER&rail=action" % FILMPREMIER["page_id"]
    ((url, li, folder),) = _run(kodi, monkeypatch, query, SeriesClient())
    assert li.label == "Mindentudás Egyeteme" and folder and li.getVideoInfoTag()["MediaType"] == "tvshow"
    assert _params(url) == {"action": "seasons", "id": "series_400_1023", "on_demand": "1"}
    assert "kind=series" in menus[0][0][1]  # onto the favourites as a series
    ((url, li, folder),) = _run(kodi, monkeypatch, "?" + urlsplit(url).query, SeriesClient())
    assert folder and _params(url) == {
        "action": "episodes",
        "id": "series_400_1023",
        "season": "series_400_1023_7",
        "number": "7",
        "name": "Mindentudás Egyeteme",
        "season_name": "Évad 7",
    }
    plays, gone = _run(kodi, monkeypatch, "?" + urlsplit(url).query, SeriesClient())
    url, li, folder = plays
    assert li.label == "1. Agrártudomány - Horn Péter: Agrárgazdaság - EU-kitekintéssel" and not folder
    assert li.properties["IsPlayable"] == "true" and _params(url)["action"] == "vod"
    assert _params(url)["program"] == "fake_2628RELIC_1023"
    tag = li.getVideoInfoTag()
    assert (tag["MediaType"], tag["TvShowTitle"], tag["Season"], tag["Episode"]) == ("episode", "Mindentudás Egyeteme", 7, 1)
    assert tag["Plot"] == "Horn Péter: Agrárgazdaság - EU-kitekintéssel" and tag["ProductionCode"] == "Until 2099-12-29"
    assert gone[1].label == "2. " + G % ("Elment  [I]%s[/I]" % (G % "Not available"))
    assert gone[1].properties["IsPlayable"] == "false"


def test_end_to_end_a_series_episodes_play_through_the_real_client(kodi, monkeypatch, tmp_path):
    """The client and the views together, on "Mindentudás Egyeteme"'s answers as the web player had them (2026-12-23)."""
    from resources.lib import provider

    client = provider.Client(str(tmp_path))
    rail = _rail("5fd37b075e89180001ae485a", "Díjmentes műsorok", "Free")
    nothing = {"watch": [], "subscribe": [], "schedules": [], "catchup_schedules": [], "trailer": [], "rent": [], "purchase": []}
    episode = {
        "id": "fake_2628RELIC_1023",
        "number": "1",
        "name": "Agrártudomány - Horn Péter: Agrárgazdaság - EU-kitekintéssel",
        "poster_image_url": "https://img/images/program/fake-2628relic-1023/16x9/keyartxxlarge.jpg",
        "release_year": 2006,
        "ratings": "12+",
        "runtime_seconds": 2627,
        "details": {"description": "Horn Péter: Agrárgazdaság - EU-kitekintéssel  -\nA magyar tudomány legkiválóbb képviselői"},
        "actions": nothing,
    }
    watch = {
        "program_id": "fake_2628RELIC_1023",
        "runtime_seconds": 2627,
        "end": "2099-12-29T23:00:00Z",
        "video": {"id": "hu001_1023_2628RELIC_Jitp_Reach_SD", "quality": "ReachSD"},
    }

    def answer(path, params):
        if path.endswith("/assets"):
            return {"assets": [SERIES], "next_offset": -1}
        if path == "/watchlist/v2/items":
            return {"items": []}
        if path == "/transaction/me/all":
            return {"next_offset": -1, "assets": [], "cache_ttl": "0"}
        if path == "/details/series/series_400_1023":
            return {"name": "Mindentudás Egyeteme", "seasons": [{"id": "series_400_1023_7", "number": 7, "episodes_count": 4}]}
        if path == "/details/series/series_400_1023/season/series_400_1023_7/v2":
            assert params["season_number"] == "7"
            return {"id": "series_400_1023_7", "number": 7, "episodes": [episode], "next_offset": -1}
        assert path == "/details/program/fake_2628RELIC_1023/actions/v2", path  # the series' own never asked
        return {"actions": dict(nothing, watch=[watch])}

    monkeypatch.setattr(client.auth, "call", lambda path, flow, step=None, params=None, **kw: answer(path, params or {}))
    monkeypatch.setattr(type(client.auth), "authed", property(lambda self: True))
    monkeypatch.setattr(client.personal, "bookmarks", lambda details=False: [])
    monkeypatch.setattr(client.store, "rails", lambda page: [rail])
    # The info pages are public: asked without the login.
    monkeypatch.setattr(client.guide, "details", lambda kind, item_id: answer("/details/%s/%s" % (kind, item_id), {}))
    query = "?action=rail&page=%s&page_title=FILMPREMIER&rail=%s" % (FILMPREMIER["page_id"], rail["id"])
    ((series, _, folder),) = _run(kodi, monkeypatch, query, client)
    ((season, _, folder),) = _run(kodi, monkeypatch, "?" + urlsplit(series).query, client)
    ((url, li, _),) = _run(kodi, monkeypatch, "?" + urlsplit(season).query, client)
    assert li.properties["IsPlayable"] == "true" and _params(url)["program"] == "fake_2628RELIC_1023"
    assert li.getVideoInfoTag()["Duration"] == 2627 and li.art["poster"].endswith("keyartxxlarge.jpg")


def test_a_genre_or_a_featured_slide_gone_since_says_not_available(kodi, monkeypatch):
    # A Kodi favourite of the gift films' slide after it ended (12-28), or of a genre the page has no more.
    import xbmcplugin

    ended = []
    monkeypatch.setattr(xbmcplugin, "endOfDirectory", lambda handle, succeeded=True, **kw: ended.append(succeeded))
    assert _run(kodi, monkeypatch, "?action=featured&rail=ended", Client()) == []
    query = "?action=rail&page=%s&page_title=FILMPREMIER&rail=gone" % FILMPREMIER["page_id"]
    assert _run(kodi, monkeypatch, query, Client()) == []
    assert ended == [False, False]
    assert [m for m, kind in kodi.LOG if kind == "notification"] == ["Not available", "Not available"]


def test_the_front_pages_slides_are_none_without_a_front_page(tmp_path, monkeypatch):
    from resources.lib import provider

    client = provider.Client(str(tmp_path))
    answer = {"categories": [FILMPREMIER], "default_category_id": FRONT["page_id"]}
    monkeypatch.setattr(client.auth, "call", lambda path, flow, step=None, params=None, **kw: answer)
    assert client.store_featured() == []
