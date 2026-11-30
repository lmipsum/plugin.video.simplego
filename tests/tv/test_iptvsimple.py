"""IPTV Simple's instance for the export: found among others, written new and disabled, never rewritten."""

import hashlib
import os
import xml.etree.ElementTree as ET

from resources.lib.tv import iptvsimple

M3U, EPG = "special://x/channels.m3u", "special://x/epg.xml.gz"


def _values(path):
    """Return an instance file's settings, by id."""
    return {s.get("id"): s.text for s in ET.parse(str(path)).getroot()}


def test_our_instance_is_found_among_foreign_ones_and_never_taken_from_them(tmp_path):
    for i in (1, 2, 3):
        foreign = '<settings><setting id="m3uUrl">http://other/%d</setting></settings>' % i
        (tmp_path / ("instance-settings-%d.xml" % i)).write_text(foreign)
    before = {p: hashlib.md5(p.read_bytes()).hexdigest() for p in tmp_path.iterdir()}
    assert iptvsimple.find_instance(str(tmp_path), M3U) is None

    path = iptvsimple.create_instance(str(tmp_path), M3U, EPG)
    assert os.path.basename(path) == "instance-settings-4.xml"
    assert iptvsimple.find_instance(str(tmp_path), M3U) == path
    assert {p: hashlib.md5(p.read_bytes()).hexdigest() for p in before} == before


def test_a_new_instance_is_disabled_for_the_user_to_enable_in_iptv_simples_dialog(tmp_path):
    values = _values(iptvsimple.create_instance(str(tmp_path), "special://a.m3u", "special://b.xml"))
    assert values["kodi_addon_instance_enabled"] == "false" and values["kodi_addon_instance_name"] == "Simple GO"
    assert values["m3uPath"] == "special://a.m3u" and values["epgPath"] == "special://b.xml"
    assert values["m3uRefreshIntervalMins"] == "60"  # to start with; the user's to change
    assert values["catchupEnabled"] == "true"


def test_a_new_instance_reads_the_one_genre_mapping_beside_the_guide(tmp_path):
    values = _values(iptvsimple.create_instance(str(tmp_path), M3U, EPG))
    assert values["genresPath"] == "special://x/genres.xml" and values["useEpgGenreText"] == "true"


def test_the_instances_state_is_kodis_own_setting(tmp_path):
    path = tmp_path / "instance-settings-1.xml"
    xml = '<settings version="2">\n    <setting id="%s"%s>%s</setting>\n</settings>\n'
    assert not iptvsimple.is_enabled(str(path))  # no file: nothing runs
    # As Kodi writes it once the user enabled it in IPTV Simple's dialog.
    path.write_text(xml % ("kodi_addon_instance_enabled", ' default="true"', "true"))
    assert iptvsimple.is_enabled(str(path))
    path.write_text(xml % ("kodi_addon_instance_enabled", "", "false"))
    assert not iptvsimple.is_enabled(str(path))
    path.write_text(xml % ("m3uPath", "", "x"))
    assert iptvsimple.is_enabled(str(path))  # not written: Kodi's default, on
