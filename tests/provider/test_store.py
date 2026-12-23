"""The on-demand store: its pages' rails, their titles, the film search, the rentals, the titles' watch actions."""

import collections

from resources.lib import provider
from resources.lib.provider import errors

Call = collections.namedtuple("Call", "path flow step params")

# Filmpremier in the web player's menu and two of its page's rails, as the web player had them (2026-12-23).
FILMPREMIER = {"id": "5fd36f0eaa99230001e6c56b", "page_id": "5fd36f0eaa99230001e6c56b", "title": "FILMPREMIER"}
HIGHLIGHT = {
    "id": "h",
    "title": "Highlight",
    "template_id": "HIGHLIGHT",
    "content_details": {"end_point": "home/component/h/highlights"},
}
ACTION = {
    "id": "639ae8d824e9b800015766a8",
    "title": "Akció",
    "store_id": "HubsAndFeeds-VideotekaStore",
    "cta": {"deeplink": "magiotv://subpage/639ae8d824e9b800015766a8?title=Action&model_type=Program&type=discovery"},
    "content_details": {"type": "discovery", "end_point": "home/component/639ae8d824e9b800015766a8/assets"},
}
# A gift film's watch action: its HD video (the provider lists it before the SD one).
WATCH = {
    "program_id": "fake_1130115_1030_movie",
    "runtime_seconds": 7620,
    "end": "2026-12-28T22:59:00Z",
    "video": {"id": "hu001_1030_1130115HD_Jitp_Reach_HD", "video_id": "hu001_1030_1130115HD", "quality": "ReachHD", "x": 1},
    "trailer": "left out",
}


def _client(tmp_path, monkeypatch, answer):
    """A client whose calls with the login answer(path, params) answers; the calls made (see Call)."""
    client = provider.Client(str(tmp_path))
    calls = []

    def call(path, flow, step=None, params=None, method="GET", body=None, readd=True):
        calls.append(Call(path, flow, step, params))
        return answer(path, params or {})

    monkeypatch.setattr(client.auth, "call", call)
    return client, calls


def test_a_pages_rails_of_titles_are_read_with_their_english_names_and_kept(tmp_path, monkeypatch):
    pages = {0: {"components": [HIGHLIGHT, ACTION], "next_offset": 10}, 10: {"components": [], "next_offset": -1}}
    client, calls = _client(tmp_path, monkeypatch, lambda path, params: pages[params["offset"]])
    rails = client.store_rails(FILMPREMIER)
    assert rails == [
        {
            "id": ACTION["id"],
            "title": "Akció",
            "name": "Action",
            "flow": "FILMPREMIER",
            "store_id": "HubsAndFeeds-VideotekaStore",
            "end_point": ACTION["content_details"]["end_point"],
        }
    ]
    assert [c.params["offset"] for c in calls] == [0, 10]
    assert client.store_rails(FILMPREMIER) == rails and len(calls) == 2  # kept: not asked again


def test_a_rails_titles_are_asked_a_page_at_a_time_as_the_web_player_asks_them(tmp_path, monkeypatch):
    rail = {"title": "Akció", "flow": "FILMPREMIER", "store_id": "S", "end_point": "home/component/x/assets"}
    answers = {0: {"assets": [{"id": "a"}], "next_offset": 20}, 20: {"assets": [{"id": "b"}], "next_offset": -1}}
    client, calls = _client(tmp_path, monkeypatch, lambda path, params: answers[params["offset"]])
    assert client.store_titles(rail) == ([{"id": "a"}], 20) and client.store_titles(rail, 20) == ([{"id": "b"}], -1)
    call = calls[0]
    assert (call.path, call.flow, call.step) == ("/home/component/x/assets", "FILMPREMIER", "AKCI%C3%93")
    assert call.params == {"device_type": "WEB", "offset": 0, "page_size": 20, "store_id": "S"}


def test_the_film_search_asks_as_the_web_searchs_film_tab(tmp_path, monkeypatch):
    found = {"movies": [{"id": "fake_1140934_1028_movie", "name": "Toy Story 5"}], "has_more_items": True}
    client, calls = _client(tmp_path, monkeypatch, lambda path, params: found)
    assert client.search_films("toy", 10) == (found["movies"], True)
    assert (calls[0].path, calls[0].flow, calls[0].step) == ("/search/items/v2", "SEARCH", "SEARCH_MOVIE")
    assert calls[0].params == {"device_type": "WEB", "text_search": "toy", "item_type": "Movie", "offset": 10, "size": 10}


def test_the_watch_actions_are_asked_once_slimmed_and_kept_a_failed_one_not(tmp_path, monkeypatch):
    asked = []

    def answer(path, params):
        program_id = path.split("/")[3]
        asked.append(program_id)
        if program_id == "failing":
            raise errors.ApiError("HTTP 500")
        return {"actions": {"watch": [WATCH] if program_id == WATCH["program_id"] else []}}

    client, _ = _client(tmp_path, monkeypatch, answer)
    ids = [WATCH["program_id"], "rentable", "failing"]
    found = client.watch_actions(ids)
    assert found == {
        WATCH["program_id"]: {
            "program_id": WATCH["program_id"],
            "runtime_seconds": 7620,
            "end": "2026-12-28T22:59:00Z",
            "video": {"id": "hu001_1030_1130115HD_Jitp_Reach_HD", "video_id": "hu001_1030_1130115HD", "quality": "ReachHD"},
        },
        "rentable": None,
    }
    assert client.watch_actions(ids) == found and sorted(asked) == sorted(["failing", "failing", "rentable", WATCH["program_id"]])
    # Rented since: its kept "does not play" is asked again.
    client.watch_actions(["rentable"], fresh={"rentable"})
    assert asked.count("rentable") == 2


def test_the_rented_titles_are_asked_each_time(tmp_path, monkeypatch):
    client, calls = _client(tmp_path, monkeypatch, lambda path, params: {"next_offset": -1, "assets": []})
    assert client.rented_titles() == [] and client.rented_titles() == []
    assert [c.path for c in calls] == ["/transaction/me/all"] * 2


def test_a_logout_forgets_what_the_account_may_watch(tmp_path, monkeypatch):
    client, calls = _client(tmp_path, monkeypatch, lambda path, params: {"actions": {"watch": []}})
    client.watch_actions(["rentable"])
    client.logout()
    client.watch_actions(["rentable"])
    assert [c.path for c in calls].count("/details/program/rentable/actions/v2") == 2


# The front page's slides as the web player had them (2026-12-23): the gift films' opens a rail, the others not.
FRONT = {"id": "5fd35f4baa99230001e6c569", "page_id": "5fd35f4baa99230001e6c569", "title": "FŐOLDAL"}
SLIDES = [
    {
        "id": "s1",
        "title": "Ajándékfilmek karácsonyra",
        "sub_title": "DECEMBER 23-TÓL 28-IG",
        "image": "https://img/gifts.jpg",
        "cta": {"title": "Megnézem", "deeplink": "magiotv://subpage/6b2b02fe110cf00d32522456"},
    },
    {
        "id": "s2",
        "title": "Kalapos macska",
        "cta": {"title": "Kikölcsönzöm", "deeplink": "magiotv://details/fake_1161289_99990098_movie"},
    },
    {"id": "s3", "title": "Telekom FilmKlub csatorna nyitás", "cta": {"deeplink": "magiotv://player/live?channelNumber=12"}},
]
GIFTS = {
    "id": "6b2b02fe110cf00d32522456",
    "template_id": "RAIL",
    "title": "Ajándékfilmek karácsonyra",
    "store_id": "HubsAndFeeds-VideotekaStore",
    "cta": {"title": "Összes", "deeplink": "magiotv://subpage/6b2b02fe110cf00d32522456?title=Gift+movies+for+Christmas"},
    "content_details": {"model_type": "Program", "end_point": "home/component/6b2b02fe110cf00d32522456/assets"},
}


def test_the_front_pages_slides_that_open_a_rail_are_featured_and_kept(tmp_path, monkeypatch):
    highlight = {"id": "5fd373e75e89180001ae484f", "template_id": "HIGHLIGHT", "title": "Highlight"}
    answers = {
        "/home/root/categories": {"categories": [FRONT, FILMPREMIER], "default_category_id": FRONT["page_id"]},
        "/home/page/" + FRONT["page_id"]: {"components": [highlight, GIFTS], "next_offset": -1},
        "/home/component/5fd373e75e89180001ae484f/highlights": {"highlights": SLIDES},
        "/home/component/6b2b02fe110cf00d32522456": GIFTS,
    }
    client, calls = _client(tmp_path, monkeypatch, lambda path, params: answers[path])
    featured = client.store_featured()
    assert featured == [
        {
            "title": "Ajándékfilmek karácsonyra",
            "note": "DECEMBER 23-TÓL 28-IG",
            "image": "https://img/gifts.jpg",
            "rail": {
                "id": "6b2b02fe110cf00d32522456",
                "title": "Ajándékfilmek karácsonyra",
                "name": "Gift movies for Christmas",
                "flow": "F%C5%90OLDAL",
                "store_id": "HubsAndFeeds-VideotekaStore",
                "end_point": "home/component/6b2b02fe110cf00d32522456/assets",
            },
        }
    ]
    assert client.store_featured() == featured and len(calls) == 4  # kept: not asked again


def test_which_titles_have_a_trailer_is_kept_with_their_watch_actions(tmp_path, monkeypatch):
    trailer = {"video": {"id": "hu001_1076_36118_trailer_HU_Jitp_Reach_SD"}}

    def answer(path, params):
        return {"actions": {"watch": [], "trailer": [trailer] if "with_trailer" in path else [{}]}}

    client, calls = _client(tmp_path, monkeypatch, answer)
    assert client.watch_actions(["with_trailer", "without"]) == {"with_trailer": None, "without": None}
    # No call of their own: the watch actions' answers said.
    assert client.with_trailers(["with_trailer", "without"]) == {"with_trailer"} and len(calls) == 2
