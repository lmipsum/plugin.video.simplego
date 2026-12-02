"""The mark of a plugin call on its way, which the background export waits for."""

from resources.lib.util import pluginbusy


class Monitor:
    """Stands in for xbmc.Monitor: records the waits, runs `during_wait` in each, says whether Kodi asks to stop."""

    def __init__(self, during_wait=lambda: None, abort=False):
        self.waits = []
        self.during_wait = during_wait
        self.abort = abort

    def waitForAbort(self, timeout):
        self.waits.append(timeout)
        self.during_wait()
        return self.abort


def test_no_call_on_its_way_means_no_wait(kodi):
    waiting = Monitor()
    pluginbusy.wait_while_busy(waiting)
    assert waiting.waits == []


def test_the_export_waits_until_the_call_is_done(kodi):
    waiting = Monitor(during_wait=pluginbusy.end)
    pluginbusy.begin()
    pluginbusy.wait_while_busy(waiting)
    assert waiting.waits == [pluginbusy.WAIT_STEP]


def test_kodi_asking_the_add_on_to_stop_ends_the_wait(kodi):
    waiting = Monitor(abort=True)
    pluginbusy.begin()  # Never ended: only the abort ends the wait.
    pluginbusy.wait_while_busy(waiting)
    assert waiting.waits == [pluginbusy.WAIT_STEP]


def test_a_failed_calls_stale_mark_is_not_waited_for(kodi, monkeypatch):
    waiting = Monitor()
    pluginbusy.begin()
    started = pluginbusy.time.time()
    monkeypatch.setattr(pluginbusy.time, "time", lambda: started + pluginbusy.STALE + 1)
    pluginbusy.wait_while_busy(waiting)
    assert waiting.waits == []
