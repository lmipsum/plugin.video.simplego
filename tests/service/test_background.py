"""The background service's export schedule."""

import time

from resources.lib import kodiutil
from resources.lib.tv import fileserver


def _read_by_iptv_simple(kodi, monkeypatch, files_written=True):
    """IPTV Simple asked for our playlist a minute ago; the export's files are there or not."""
    from resources.lib.service import background

    kodi.PROPERTIES[fileserver.READ_PROPERTY] = str(int(time.time()) - 60)
    monkeypatch.setattr(background.kodipvr, "files_written", lambda: files_written)


def test_a_change_made_elsewhere_exports_once_the_settings_dialog_is_closed(kodi, monkeypatch):
    from resources.lib.service import background

    started = []
    monkeypatch.setattr(background, "_export", lambda progress: started.append(type(progress).__name__))
    _read_by_iptv_simple(kodi, monkeypatch)
    kodi.SETTINGS.update(pvr_interval=0, pvr_last_at=str(int(time.time())))
    schedule = background.ExportSchedule()
    monitor = background._Monitor()
    kodi.PROPERTIES[kodiutil.EXPORT_REQUEST] = "1"  # the favourites changed, say
    kodi.CONDITIONS["Window.IsActive(addonsettings)"] = True
    schedule.look(monitor)
    schedule.export_if_wanted()
    assert started == []  # not while the settings dialog is open
    kodi.CONDITIONS["Window.IsActive(addonsettings)"] = False
    monitor.changed_at -= background.SETTINGS_DEBOUNCE + 1
    schedule.look(monitor)
    schedule.export_if_wanted()
    schedule.exporting.join()
    assert started == ["BackgroundProgress"]  # asked for by the user: shown


def test_the_schedule_exports_silently_and_a_login_change_visibly(kodi, monkeypatch):
    from resources.lib.service import background

    started, forgotten = [], []
    monkeypatch.setattr(background, "_export", lambda progress: started.append(type(progress).__name__))
    monkeypatch.setattr(background, "_show_login_state", lambda: None)
    monkeypatch.setattr(background.clientfactory, "forget_shared_client", lambda: forgotten.append(True))
    # Refreshed every hour, last two hours ago: due.
    _read_by_iptv_simple(kodi, monkeypatch)
    kodi.SETTINGS.update(pvr_interval=1, pvr_last_at=str(int(time.time()) - 7200))
    schedule = background.ExportSchedule()
    monitor = background._Monitor()
    schedule.look(monitor)
    schedule.export_if_wanted()
    assert started == []  # not in Kodi's first FIRST_DELAY: it would slow the start
    schedule.last -= background.FIRST_DELAY
    schedule.look(monitor)
    schedule.export_if_wanted()
    schedule.exporting.join()
    assert started == ["Progress"]  # the clock's: no progress shown
    schedule.look(monitor)
    schedule.export_if_wanted()
    assert started == ["Progress"]  # just done: not due again
    # Logged in or out: the guide switches to the other channel list, and the user sees it.
    kodi.PROPERTIES[kodiutil.LOGIN_CHANGED] = "1"
    schedule.look(monitor)
    schedule.export_if_wanted()
    schedule.exporting.join()
    assert started == ["Progress", "BackgroundProgress"] and forgotten == [True]
    assert kodiutil.LOGIN_CHANGED not in kodi.PROPERTIES


def test_unread_by_iptv_simple_nothing_is_exported(kodi, monkeypatch):
    from resources.lib.service import background

    started = []
    monkeypatch.setattr(background, "_export", lambda progress: started.append(progress))
    monkeypatch.setattr(background.kodipvr, "files_written", lambda: False)
    kodi.SETTINGS.update(pvr_interval=1, pvr_last_at="0")
    schedule = background.ExportSchedule()
    kodi.PROPERTIES[kodiutil.LOGIN_CHANGED] = "1"
    monkeypatch.setattr(background.threading, "Thread", lambda **kwargs: type("T", (), {"start": lambda self: None})())
    schedule.look(background._Monitor())
    schedule.export_if_wanted()
    assert started == []


def test_files_iptv_simple_asks_for_before_the_first_export_are_exported_once_per_ask(kodi, monkeypatch):
    from resources.lib.service import background

    started = []
    monkeypatch.setattr(background, "_export", lambda progress: started.append(type(progress).__name__))
    kodi.SETTINGS.update(pvr_interval=0, pvr_last_at="0")
    schedule = background.ExportSchedule()
    monitor = background._Monitor()
    _read_by_iptv_simple(kodi, monkeypatch, files_written=False)
    schedule.last = time.time() - 3600  # long before the ask
    schedule.look(monitor)
    schedule.export_if_wanted()
    schedule.exporting.join()
    assert started == ["Progress"]
    schedule.look(monitor)  # the export failed: the files are still missing
    schedule.export_if_wanted()
    assert started == ["Progress"]  # not again until IPTV Simple asks again


def test_the_file_server_follows_the_port_setting_and_its_rows_show_the_reads(kodi, monkeypatch):
    from resources.lib.service import background

    class Files:
        port = 52100

        def serve(self, port):
            self.port = None if port == 80 else port  # 80: taken

    kodi.SETTINGS.update(pvr_port=52100)
    served = background.ServedFiles(Files())
    assert kodi.SETTINGS["pvr_playlist_url"] == "http://127.0.0.1:52100/channels.m3u"
    assert kodi.SETTINGS["tv_menu"] == kodiutil.string(30276)  # not read since Kodi started
    kodi.PROPERTIES[fileserver.READ_PROPERTY] = str(int(time.time()))
    served.look()
    assert kodi.SETTINGS["tv_menu"].startswith(kodiutil.string(30275).split("%")[0])
    kodi.SETTINGS["pvr_port"] = 52101
    served.look()
    assert served.files.port == 52101 and kodi.SETTINGS["pvr_genres_url"] == "http://127.0.0.1:52101/genres.xml"
    kodi.SETTINGS["pvr_port"] = 80
    served.look()
    assert served.files.port is None and kodi.SETTINGS["tv_menu"] == kodiutil.string(30277) % 80


def test_the_service_rounds_are_summed_up_once_an_hour(kodi):
    from resources.lib.service import background

    rounds = background.RoundTimes(now=1000.0)
    rounds.add(0.002, busy=False, now=1001.0)
    rounds.add(0.004, busy=False, now=1002.0)
    rounds.add(0.010, busy=True, now=1003.0)
    assert not any("service rounds" in m for m, _ in kodi.LOG)
    rounds.add(0.006, busy=False, now=1000.0 + background.RoundTimes.EVERY)
    (line,) = [m for m, _ in kodi.LOG if "service rounds" in m]
    assert "idle 3, mean 4.0 ms, max 6.0 ms; with a stream 1, mean 10.0 ms, max 10.0 ms" in line
    assert rounds.summary() == "none"  # a new hour


def test_getting_ready_ahead_asks_the_client(kodi, monkeypatch):
    import types

    from resources.lib.service import background

    asked = []
    client = types.SimpleNamespace(get_ready=asked.append)
    monkeypatch.setattr(background.clientfactory, "shared_client", lambda: client)
    background._get_ready()
    assert asked == [background.READY_AHEAD]
    assert not [m for m, level in kodi.LOG if "failed" in str(m)]  # renewed, not given up on


class _Progress:
    def close(self, result=None):
        pass


def test_the_background_export_waits_for_plugin_calls(kodi, monkeypatch):
    from resources.lib.service import background

    waited = []
    monkeypatch.setattr(background.pluginbusy, "wait_while_busy", waited.append)

    def export(client, progress, pause):
        pause()
        return 1, 1

    monkeypatch.setattr(background.clientfactory, "make_client", lambda: object())
    monkeypatch.setattr(background.kodipvr, "export", export)
    background._export(_Progress())
    assert len(waited) == 1  # With the export's own monitor, made once for it.


def test_the_background_export_stops_quietly_when_kodi_asks_the_add_on_to_stop(kodi, monkeypatch):
    from resources.lib.service import background

    exported = []

    def export(client, progress, pause):
        pause()
        exported.append("past the pause")
        return 1, 1

    monkeypatch.setattr(background.xbmc.Monitor, "abortRequested", lambda self: True)
    monkeypatch.setattr(background.pluginbusy, "wait_while_busy", lambda monitor: None)
    monkeypatch.setattr(background.clientfactory, "make_client", lambda: object())
    monkeypatch.setattr(background.kodipvr, "export", export)
    background._export(_Progress())
    assert exported == [] and not [m for m, level in kodi.LOG if "failed" in str(m)]


def test_after_an_update_the_files_are_exported_once_whatever_the_schedule(kodi, monkeypatch):
    from resources.lib.service import background

    started = []
    monkeypatch.setattr(background, "_export", lambda progress: started.append(type(progress).__name__))
    monkeypatch.setitem(kodi.Addon.INFO, "version", "0.8.161")
    _read_by_iptv_simple(kodi, monkeypatch)
    # Never refreshed by itself; last exported a minute ago, by the version before.
    kodi.SETTINGS.update(pvr_interval=0, pvr_last_at=str(int(time.time()) - 60), pvr_last_version="0.8.160")
    schedule = background.ExportSchedule()
    monitor = background._Monitor()
    schedule.look(monitor)
    schedule.export_if_wanted()
    assert started == []  # not in Kodi's first FIRST_DELAY
    schedule.update_due_at -= background.FIRST_DELAY
    schedule.look(monitor)
    schedule.export_if_wanted()
    schedule.exporting.join()
    schedule.look(monitor)
    schedule.export_if_wanted()
    assert started == ["Progress"]  # once, silently
