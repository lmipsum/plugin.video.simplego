"""The mark of a plugin call on its way, which the background export waits for."""

import pytest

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


@pytest.fixture
def monitor(monkeypatch):
    """Install a Monitor (see above) for pluginbusy; return a function that sets one up."""

    def install(**kwargs):
        made = Monitor(**kwargs)
        monkeypatch.setattr(pluginbusy.xbmc, "Monitor", lambda: made)
        return made

    return install


def test_no_call_on_its_way_means_no_wait(kodi, monitor):
    waiting = monitor()
    pluginbusy.wait_while_busy()
    assert waiting.waits == []


def test_the_export_waits_until_the_call_is_done(kodi, monitor):
    waiting = monitor(during_wait=pluginbusy.end)
    pluginbusy.begin()
    pluginbusy.wait_while_busy()
    assert waiting.waits == [pluginbusy.WAIT_STEP]


def test_kodi_asking_the_add_on_to_stop_ends_the_wait(kodi, monitor):
    waiting = monitor(abort=True)
    pluginbusy.begin()  # Never ended: only the abort ends the wait.
    pluginbusy.wait_while_busy()
    assert waiting.waits == [pluginbusy.WAIT_STEP]


def test_a_failed_calls_stale_mark_is_not_waited_for(kodi, monitor, monkeypatch):
    waiting = monitor()
    pluginbusy.begin()
    started = pluginbusy.time.time()
    monkeypatch.setattr(pluginbusy.time, "time", lambda: started + pluginbusy.STALE + 1)
    pluginbusy.wait_while_busy()
    assert waiting.waits == []
