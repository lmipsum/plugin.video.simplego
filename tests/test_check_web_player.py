"""The daily web player check's verdict: answered, the client refused (an issue), or not checked."""

import check_web_player
import pytest

from resources.lib import provider
from resources.lib.provider import core


@pytest.mark.parametrize(
    "outcome, status",
    [
        ({"channels": [{}, {}]}, 0),
        (provider.errors.ClientRefusedError("startup page has no NATCO_KEY, and none was kept"), check_web_player.REFUSED),
        (provider.ApiError("startup page -> HTTP 503"), 1),
    ],
)
def test_the_checks_exit_status(monkeypatch, capsys, outcome, status):
    def call(api, *args, **kwargs):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(core.Api, "call", call)
    assert check_web_player.main() == status
    assert capsys.readouterr().out.strip()  # a line for the run's log and the issue
