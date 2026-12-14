"""Kodi TV's buttons in the settings: the IPTV Simple setup guide, the refresh."""

import pytest
from kodiside import call

SETTINGS_OPENED = ("Addon.OpenSettings(plugin.video.simplego)", "builtin")
IPTV_SIMPLE_OPENED = ("Addon.OpenSettings(pvr.iptvsimple)", "builtin")


@pytest.fixture
def views(kodi):
    from resources.lib.views import tv

    return tv.TvViews(call("?action=tv_setup", "-1", client=object()))


def test_without_iptv_simple_on_the_guide_says_where_to_get_it_and_opens_nothing(views, kodi):
    views.do_tv_setup()
    assert (kodi.STRINGS[30031], "ok") in kodi.LOG
    assert IPTV_SIMPLE_OPENED not in kodi.LOG and SETTINGS_OPENED not in kodi.LOG


def test_the_guide_tells_the_addresses_then_opens_iptv_simples_configurations(views, kodi):
    kodi.CONDITIONS["System.AddonIsEnabled(pvr.iptvsimple)"] = True
    kodi.SETTINGS["pvr_port"] = 52100
    views.do_tv_setup()
    addresses = ("http://127.0.0.1:52100/channels.m3u", "http://127.0.0.1:52100/genres.xml")
    assert (kodi.STRINGS[30208] % addresses, "textviewer") in kodi.LOG
    # The add-on's settings open again after IPTV Simple's own dialog, as they were.
    assert kodi.LOG.index(IPTV_SIMPLE_OPENED) < kodi.LOG.index(SETTINGS_OPENED)


def test_the_refresh_button_exports_and_reports_through_its_progress(views, kodi, monkeypatch):
    from resources.lib.tv import exportprogress
    from resources.lib.tv import kodipvr

    closed = []

    class Progress:
        def __init__(self, heading):
            pass

        def close(self, result):
            closed.append(result)

    monkeypatch.setattr(exportprogress, "LateProgressDialog", Progress)
    monkeypatch.setattr(kodipvr, "export", lambda client, progress: (12, 3400))
    views.do_tv_refresh()
    assert closed == [(12, 3400)]
