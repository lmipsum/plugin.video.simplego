"""Kodi TV's switch in the settings: Kodi's own questions and IPTV Simple's own dialog, ours in between."""

import pytest
from kodiside import call

SETTINGS_OPENED = ("Addon.OpenSettings(plugin.video.simplego)", "builtin")


class FakeKodiTv:
    """Stands in for kodipvr's steps; records them in order.

    :param iptv_simple_on: whether IPTV Simple is on after Kodi's own question
    :param source_running: whether IPTV Simple runs our source before its dialog opens
    :param after_dialog: whether it runs our source once the user closed IPTV Simple's dialog
    """

    def __init__(self, iptv_simple_on=True, source_running=False, after_dialog=True):
        self.steps = []
        self.iptv_simple_on = iptv_simple_on
        self.source_running = source_running
        self.after_dialog = after_dialog
        self.export_error = None

    def ensure_iptv_simple(self):
        self.steps.append("kodi asks")

    def is_iptv_simple_on(self):
        return self.iptv_simple_on

    def is_our_source_running(self):
        return self.source_running

    def add_our_source(self, client, progress):
        self.steps.append("export")
        if self.export_error:
            raise self.export_error
        return 12, 3400

    def open_iptv_simple_settings(self):
        self.steps.append("iptv simple dialog")
        self.source_running = self.after_dialog

    def show_state(self, on):
        self.steps.append("shown on" if on else "shown off")

    def remove_our_source(self):
        self.steps.append("removed")


@pytest.fixture
def kodi_tv(monkeypatch):
    from resources.lib.tv import kodipvr

    fake = FakeKodiTv()
    for name in ("ensure_iptv_simple", "is_iptv_simple_on", "is_our_source_running", "add_our_source"):
        monkeypatch.setattr(kodipvr, name, getattr(fake, name))
    for name in ("open_iptv_simple_settings", "show_state", "remove_our_source"):
        monkeypatch.setattr(kodipvr, name, getattr(fake, name))
    return fake


@pytest.fixture
def views(kodi):
    from resources.lib.views import tv

    return tv.TvViews(call("?action=tv_toggle", "-1", client=object()))


def test_the_toggle_switches_on_or_off_by_the_setting(views, kodi_tv, kodi):
    kodi.ANSWERS["yesno"] = [True, True]
    views.do_tv_toggle()
    assert kodi_tv.steps[-1] == "shown on"
    kodi.SETTINGS["pvr_enabled"] = True
    kodi_tv.after_dialog = False  # The user removed our source in IPTV Simple's dialog.
    views.do_tv_toggle()
    assert kodi_tv.steps[-1] == "removed"


def test_switching_on_asks_kodis_question_first_then_ours(views, kodi_tv, kodi):
    views.do_tv_on()  # Ours answered no.
    assert kodi_tv.steps == ["kodi asks"] and SETTINGS_OPENED not in kodi.LOG


def test_without_iptv_simple_on_it_says_so_and_asks_nothing_more(views, kodi_tv, kodi):
    kodi_tv.iptv_simple_on = False
    kodi.ANSWERS["yesno"] = [True]
    views.do_tv_on()
    assert kodi_tv.steps == ["kodi asks"] and (kodi.STRINGS[30031], "ok") in kodi.LOG
    assert kodi.ANSWERS["yesno"] == [True]  # Ours was never asked.


def test_a_new_or_disabled_source_is_enabled_in_iptv_simples_own_dialog(views, kodi_tv, kodi):
    kodi.ANSWERS["yesno"] = [True]
    views.do_tv_on()
    assert kodi_tv.steps == ["kodi asks", "export", "iptv simple dialog", "shown on"]
    assert [m for m, kind in kodi.LOG if kind == "ok"] == [] and SETTINGS_OPENED in kodi.LOG


def test_a_source_running_already_needs_no_dialog_and_takes_the_files_at_its_refresh(views, kodi_tv, kodi):
    kodi_tv.source_running = True
    kodi.ANSWERS["yesno"] = [True]
    views.do_tv_on()
    assert kodi_tv.steps == ["kodi asks", "export", "shown on"]
    assert (kodi.STRINGS[30144] % (12, 3400), "ok") in kodi.LOG and SETTINGS_OPENED in kodi.LOG


def test_a_source_left_disabled_is_removed_and_the_tv_menu_stays_off(views, kodi_tv, kodi):
    kodi_tv.after_dialog = False
    kodi.ANSWERS["yesno"] = [True]
    views.do_tv_on()
    assert kodi_tv.steps == ["kodi asks", "export", "iptv simple dialog", "removed"]


def test_a_cancelled_export_just_reopens_the_settings(views, kodi_tv, kodi):
    from resources.lib.tv import iptvfiles

    kodi_tv.export_error = iptvfiles.Cancelled()
    kodi.ANSWERS["yesno"] = [True]
    views.do_tv_on()
    assert kodi_tv.steps == ["kodi asks", "export"] and SETTINGS_OPENED in kodi.LOG


def test_switching_off_is_confirmed_then_done_in_iptv_simples_own_dialog(views, kodi_tv, kodi):
    kodi_tv.source_running, kodi_tv.after_dialog = True, False
    views.do_tv_off()  # Answered no.
    assert kodi_tv.steps == []
    kodi.ANSWERS["yesno"] = [True]
    views.do_tv_off()
    assert kodi_tv.steps == ["iptv simple dialog", "removed"] and SETTINGS_OPENED in kodi.LOG


def test_a_source_still_enabled_after_the_dialog_keeps_the_tv_menu_on(views, kodi_tv, kodi):
    kodi_tv.source_running = True  # The user closed IPTV Simple's dialog without removing it.
    kodi.ANSWERS["yesno"] = [True]
    views.do_tv_off()
    assert kodi_tv.steps == ["iptv simple dialog"]


def test_with_iptv_simple_off_switching_off_needs_no_dialog(views, kodi_tv, kodi):
    kodi_tv.iptv_simple_on = False
    kodi.ANSWERS["yesno"] = [True]
    views.do_tv_off()
    assert kodi_tv.steps == ["removed"]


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
