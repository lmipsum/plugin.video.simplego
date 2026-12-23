"""The release's news: user-facing commits only, newest version first, within Kodi's limit."""

import importlib.util
import os

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "update_news.py")
spec = importlib.util.spec_from_file_location("update_news", SCRIPT)
news = importlib.util.module_from_spec(spec)
spec.loader.exec_module(news)

XML = "<addon>\n    <extension>\n        <assets>\n        </assets>\n    </extension>\n</addon>\n"


def test_only_features_and_fixes_make_the_news_without_their_prefixes():
    subjects = [
        "feat: remove expired rows from Continue watching",
        "refactor: split the views",
        "fix(play): audio sync",
        "docs: x",
    ]
    assert news.changes([(s, "") for s in subjects]) == ["Remove expired rows from Continue watching", "Audio sync"]
    assert news.block("1.0.1", "2026-11-02", []) == "v1.0.1 (2026-11-02)\n- Maintenance update."


def test_a_squash_merges_pull_request_number_stays_out_of_the_news():
    subjects = ["fix: the title on waking (#58)", "feat: keep (#2) in the text"]
    assert news.changes([(s, "") for s in subjects]) == ["The title on waking", "Keep (#2) in the text"]


def test_a_breaking_changes_note_follows_its_line():
    # As #113's squash merge has it in its body.
    body = "BREAKING CHANGE: IPTV Simple's source must point to the address the settings show.\n\nCloses #111\nCloses #112"
    subject = "feat!: the Kodi TV menu is set up in IPTV Simple, and the guide refreshes faster (#113)"
    assert news.changes([(subject, body), ("fix: x", "Closes #1")]) == [
        "The Kodi TV menu is set up in IPTV Simple, and the guide refreshes faster",
        "IPTV Simple's source must point to the address the settings show",
        "X",
    ]


def test_git_logs_commits_are_read_with_their_bodies():
    log = "feat: a\x1fline one\nBREAKING CHANGE: b\n\x1e\nfix: c\x1f\x1e\n"
    assert news.commits(log) == [("feat: a", "line one\nBREAKING CHANGE: b"), ("fix: c", "")]


def test_a_new_version_comes_first_and_old_ones_only_as_far_as_kodi_allows():
    old = "v1.0.0 (2026-10-01)\n- First\n\n" + "v0.9.0 (2026-09-01)\n- " + "x" * news.LIMIT
    merged = news.merged("v1.0.1 (2026-11-02)\n- New", old)
    assert merged == "v1.0.1 (2026-11-02)\n- New\n\nv1.0.0 (2026-10-01)\n- First"
    # Run again for the same version (a release retried): its block is not doubled.
    assert news.merged("v1.0.1 (2026-11-02)\n- New", merged).count("v1.0.1") == 1
    # Retried on another day: still once.
    assert news.merged("v1.0.1 (2026-11-03)\n- New", merged).count("v1.0.1") == 1


def test_the_news_goes_into_addon_xml_escaped_and_replaces_the_old():
    xml = news.with_news(XML, "v1 (d)\n- A & B")
    assert "</assets>\n        <news>v1 (d)\n- A &amp; B</news>\n    </extension>" in xml
    assert news.with_news(xml, "v2").count("<news>") == 1 and "<news>v2</news>" in news.with_news(xml, "v2")


def test_the_release_notes_are_this_versions_block_of_the_news():
    xml = news.with_news(XML, "v2 (d)\n- B & C\n\nv1 (d)\n- A")
    assert news.notes(xml, "2") == "v2 (d)\n- B & C" and news.notes(xml, "1") == "v1 (d)\n- A"
    assert news.notes(xml, "3") is None and news.notes(XML, "1") is None


def test_the_last_tag_is_the_newest_version_not_the_nearest(monkeypatch):
    # A release tags main's merge of dev, which dev does not reach: by version, v0.8.10 after v0.8.9.
    listed = type("Run", (), {"returncode": 0, "stdout": "v0.8.10\nv0.8.9\n"})
    monkeypatch.setattr(news, "git", lambda *args: listed if args[:2] == ("tag", "--list") else None)
    assert news.last_tag() == "v0.8.10"
