"""Kodi TV: the guide's days, the export's settings fingerprint, switching the TV menu on and off."""

import os

import pytest

from resources.lib import kodiutil
from resources.lib import parental
from resources.lib.tv import exportprogress
from resources.lib.tv import kodipvr


def test_the_guide_covers_kodis_own_guide_days_within_what_the_provider_serves(kodi):
    days = {"epg.pastdaystodisplay": 2, "epg.futuredaystodisplay": 5}
    kodi.JSONRPC["Settings.GetSettingValue"] = lambda params: {"value": days[params["setting"]]}
    assert kodipvr.guide_days() == (2, 5)
    days.update({"epg.pastdaystodisplay": 30, "epg.futuredaystodisplay": 31})
    assert kodipvr.guide_days() == (kodipvr.GUIDE_MAX_PAST, kodipvr.GUIDE_MAX_AHEAD)


def test_without_an_answer_from_kodi_the_guide_takes_its_defaults(kodi):
    assert kodipvr.guide_days() == (1, 3)


def test_a_changed_setting_or_lock_asks_for_a_new_export(lock_settings, kodi):
    kodi.JSONRPC["Settings.GetSettingValue"] = lambda params: {"value": 1}
    before = kodipvr.settings_fingerprint()
    kodi.SETTINGS["info_movie"] = "true"
    assert kodipvr.settings_fingerprint() != before
    before = kodipvr.settings_fingerprint()
    parental.save({"age": 18, "unrated": True, "adult": False})
    assert kodipvr.settings_fingerprint() != before


def test_an_export_already_run_for_the_settings_is_not_asked_for_again(kodi):
    fingerprint = ("a", "b")
    assert kodipvr.wants_export(fingerprint, ("old",))
    kodi.PROPERTIES[kodipvr.EXPORTED_PROPERTY] = repr(fingerprint)  # the TV menu switch exported for these
    assert not kodipvr.wants_export(fingerprint, ("old",))
    assert not kodipvr.wants_export(("old",), ("old",))


IPTV_SIMPLE_ON = "System.AddonIsEnabled(pvr.iptvsimple)"


def _our_files(kodi):
    """Write our exported files and the cast, as an export leaves them; return their folder."""
    import xbmcvfs

    from resources.lib.tv import iptvfiles

    out = kodiutil.ensure_dir(xbmcvfs.translatePath(kodipvr.PVR_DIR))
    for name in iptvfiles.OUTPUT_FILES + (iptvfiles.STATE, iptvfiles.KEYS, "info.json"):
        open(os.path.join(out, name), "w").close()
    return out


def _instances(kodi, ours_enabled):
    """Write someone else's IPTV Simple instance and ours beside it; return (ours, other).

    :param ours_enabled: whether ours is enabled; None writes no instance of ours
    """
    from resources.lib.tv import iptvsimple

    profile = kodiutil.ensure_dir(kodipvr.iptv_profile())
    other = os.path.join(profile, "instance-settings-1.xml")
    with open(other, "w", encoding="utf-8") as f:
        f.write('<settings><setting id="m3uPath">http://other</setting></settings>')
    if ours_enabled is None:
        return None, other
    ours = iptvsimple.create_instance(profile, kodipvr.PVR_M3U, kodipvr.PVR_EPG)
    if ours_enabled:
        with open(ours, encoding="utf-8") as f:
            text = f.read().replace('"kodi_addon_instance_enabled">false', '"kodi_addon_instance_enabled">true')
        with open(ours, "w", encoding="utf-8") as f:
            f.write(text)
    return ours, other


def test_iptv_simple_is_installed_or_enabled_by_kodi_itself(kodi):
    kodipvr.ensure_iptv_simple()
    assert ("InstallAddon(pvr.iptvsimple)", "builtin") in kodi.LOG

    kodi.CONDITIONS["System.HasAddon(pvr.iptvsimple)"] = True  # Installed, but disabled.
    kodipvr.ensure_iptv_simple()
    assert ("EnableAddon(pvr.iptvsimple)", "builtin") in kodi.LOG

    del kodi.LOG[:]
    kodi.CONDITIONS[IPTV_SIMPLE_ON] = True
    kodipvr.ensure_iptv_simple()
    assert kodi.LOG == []  # On already, so Kodi asks nothing.


def test_our_source_runs_only_with_iptv_simple_on_and_our_instance_enabled(kodi):
    _instances(kodi, ours_enabled=True)
    assert not kodipvr.is_our_source_running()  # IPTV Simple is off.
    kodi.CONDITIONS[IPTV_SIMPLE_ON] = True
    assert kodipvr.is_our_source_running()


def test_adding_our_source_writes_it_disabled_and_never_rewrites_one_there(kodi, monkeypatch):
    from resources.lib.tv import iptvsimple

    monkeypatch.setattr(kodipvr, "export", lambda client, progress=None: (12, 3400))
    _, other = _instances(kodi, ours_enabled=None)
    assert kodipvr.add_our_source(object(), None) == (12, 3400)
    ours = kodipvr.find_our_instance()
    assert ours != other and not iptvsimple.is_enabled(ours)

    with open(ours, "a", encoding="utf-8") as f:
        f.write("<!-- the user's -->")
    with open(ours, encoding="utf-8") as f:
        before = f.read()
    kodipvr.add_our_source(object(), None)
    with open(ours, encoding="utf-8") as f:
        assert f.read() == before


def test_removing_our_source_takes_only_ours_and_keeps_the_cast(kodi):
    ours, other = _instances(kodi, ours_enabled=False)
    out = _our_files(kodi)
    kodi.SETTINGS.update(pvr_enabled=True, pvr_last="yesterday")
    kodipvr.remove_our_source()
    assert not os.path.exists(ours) and os.path.exists(other)
    assert sorted(os.listdir(out)) == ["info.json"]  # The plugin's lists use the cast too.
    assert kodi.SETTINGS["pvr_enabled"] is False and kodi.SETTINGS["pvr_last"] == ""


def test_a_cancelled_export_leaves_the_tv_menu_off_and_adds_nothing(kodi, monkeypatch):
    from resources.lib.tv import iptvfiles

    def cancelled(client, progress=None):
        assert kodi.SETTINGS["pvr_enabled"] is True  # On while it exports, so the export is the one for these settings.
        raise iptvfiles.Cancelled()

    monkeypatch.setattr(kodipvr, "export", cancelled)
    with pytest.raises(iptvfiles.Cancelled):
        kodipvr.add_our_source(object(), None)
    assert kodi.SETTINGS["pvr_enabled"] is False and kodipvr.find_our_instance() is None


def test_an_export_counts_for_its_settings_from_its_start(kodi, monkeypatch):
    seen = []

    def running(client, report, pause):
        seen.append(kodi.PROPERTIES.get(kodipvr.EXPORTED_PROPERTY))
        raise RuntimeError("network down")

    monkeypatch.setattr(kodipvr, "_export", running)
    kodi.PROPERTIES[kodipvr.EXPORTED_PROPERTY] = "before"
    with pytest.raises(RuntimeError):
        kodipvr.export(object())
    # While it ran, the service saw these settings as being exported; failed, it may try again.
    assert seen == [repr(kodipvr.settings_fingerprint())]
    assert kodi.PROPERTIES[kodipvr.EXPORTED_PROPERTY] == "before"


def test_the_refresh_dialog_opens_only_for_a_slow_export(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(exportprogress.time, "monotonic", lambda: clock[0])
    progress = exportprogress.LateProgressDialog("Refresh")
    progress("guide", 1, 8)
    assert progress.dialog is None  # done before it would only flash
    clock[0] += exportprogress.SHOW_AFTER
    progress("guide", 2, 8)
    assert progress.dialog is not None
    progress.close((70, 100))
