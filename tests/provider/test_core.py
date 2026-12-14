"""The provider's web API core: the refresh token in pasted text, the account header, token expiry, network failures,
the web client's constants from the startup page, and the provider refusing the client."""

import base64
import json
import time

import pytest

from resources.lib import provider
from resources.lib.provider import core
from resources.lib.provider import statefile

# A JWT-shaped placeholder, not a real token.
TOKEN = "aaaa.bbbb.cccc"
EXPIRY = 1824576516


@pytest.mark.parametrize(
    "text",
    [
        TOKEN,
        "  %s \n" % TOKEN,
        '"%s"' % TOKEN,
        "https://player.example/robots.txt?oauth=x&access_token=AAA&refresh_token=%s&expires_in=5#frag" % TOKEN,
    ],
)
def test_extract_refresh_token(text):
    assert core.extract_refresh_token(text) == TOKEN


@pytest.mark.parametrize("text", ["", None, "hello", "User-agent: *\nDisallow: /", "refresh_token=nodots"])
def test_extract_refresh_token_rejects_text_without_one(text):
    assert core.extract_refresh_token(text) == ""


def test_account_details_header():
    acc = {
        "account_type": "TYPE",
        "user_id": "1",
        "is_recording_enabled": False,
        "channelMap_id": "2",
        "rightsGroup_ids": "3,4",
        "release_slot": "5",
        "account_id": "1",
        "managed_settings": {"TVSOA-setting-VodEnabled": "true"},
    }
    header = core.account_details(acc)
    assert header == (
        '{"accountType":"TYPE","userId":"1","recordingEnabledDVR":false,"channelMapId":"2",'
        '"rightsGroupIds":"3,4","releaseSlot":"5","accountId":"1","vodEnabled":"true"}'
    )


def test_a_network_failure_is_an_api_error(tmp_path):
    with pytest.raises(provider.ApiError):
        core.Api(statefile.State(str(tmp_path / core.STATE_FILE))).http.get("http://127.0.0.1:1/", timeout=5)


def test_a_tokens_expiry_is_read_from_its_payload():
    payload = base64.urlsafe_b64encode(json.dumps({"exp": EXPIRY, "typ": "Refresh"}).encode()).decode().rstrip("=")
    assert core.token_expiry("aaaa.%s.cccc" % payload) == EXPIRY


@pytest.mark.parametrize("text", ["not a jwt", None])
def test_a_text_without_a_token_has_no_expiry(text):
    assert core.token_expiry(text) is None


# Placeholders, not the web client's values.
CONSTANTS = {
    "BFF_BASE_URL": "https://bff.example/bifrost",
    "NATCO_KEY": "natco-placeholder",
    "CMS_CONFIGURATION_API_KEY": "app-placeholder",
    "APP_VERSION": "1.0",
}
A_DAY = 24 * 3600


class Page:
    """Stands in for the startup page's HTTP response."""

    ok = True
    status_code = 200
    headers = {}

    def __init__(self, constants):
        script = "<script>window.APP_CONSTANTS = %s</script>" % json.dumps(constants) if constants is not None else ""
        self.text = "<html>%s</html>" % script
        self.content = self.text.encode()
        self.cookies = self

    def get_dict(self):
        return {"deviceId": "d", "sessionId": "s"}


class Http:
    """Stands in for the transport: answers the startup page with `page`."""

    def __init__(self, page):
        self.page = page

    def get(self, url, timeout=None):
        return self.page


def _bootstrapped(tmp_path, constants, kept=None):
    """Return (state, warnings) after a startup page with these constants; `kept`: the state's from an earlier page."""
    state = statefile.State(str(tmp_path / core.STATE_FILE))
    state.update(kept or {})
    warnings = []
    api = core.Api(state, warning=warnings.append)
    api._http = Http(Page(constants))
    api.bootstrap(force=True)
    return state, warnings


def test_the_web_clients_constants_come_from_the_startup_page(tmp_path):
    state, warnings = _bootstrapped(tmp_path, dict(CONSTANTS, OTHER="not ours"))
    assert state["consts"] == CONSTANTS and state["consts_at"] > time.time() - 60
    assert warnings == []


def test_a_page_without_one_goes_on_with_the_kept_one_and_says_since_when(tmp_path):
    read_at = time.time() - 30 * A_DAY
    kept = {"consts": dict(CONSTANTS, APP_VERSION="0.9"), "consts_at": read_at}
    page = {k: v for k, v in CONSTANTS.items() if k != "CMS_CONFIGURATION_API_KEY"}
    state, (warning,) = _bootstrapped(tmp_path, page, kept)
    assert state["consts"] == CONSTANTS  # the page's where it has them
    assert state["consts_at"] == read_at  # not a whole page's since
    assert "CMS_CONFIGURATION_API_KEY" in warning and time.strftime("%Y-%m-%d", time.localtime(read_at)) in warning


def test_a_page_without_the_script_goes_on_with_the_kept_ones(tmp_path):
    state, (warning,) = _bootstrapped(tmp_path, None, {"consts": CONSTANTS})
    assert state["consts"] == CONSTANTS
    assert all(k in warning for k in CONSTANTS)


def test_a_page_without_one_never_kept_is_the_provider_refusing_the_client(tmp_path):
    with pytest.raises(provider.errors.ClientRefusedError):
        _bootstrapped(tmp_path, {k: v for k, v in CONSTANTS.items() if k != "NATCO_KEY"})


class Answer:
    """Stands in for a bifrost error answer."""

    ok = False
    status_code = 400

    def __init__(self, code):
        self.text = json.dumps({"code": code, "displayMessage": "API Argument Not Valid"})
        self.content = self.text.encode()

    def json(self):
        return json.loads(self.text)


def test_the_provider_refusing_the_client_is_its_own_error():
    with pytest.raises(provider.errors.ClientRefusedError) as e:
        core.answer(Answer(core.CODE_CLIENT_REFUSED), "GET", "/epg/channel")
    assert e.value.code == core.CODE_CLIENT_REFUSED


def test_another_bad_request_is_a_plain_api_error():
    with pytest.raises(provider.ApiError) as e:
        core.answer(Answer(1234), "GET", "/epg/channel")
    assert not isinstance(e.value, provider.errors.ClientRefusedError)


@pytest.mark.parametrize(
    ("cache_control", "seconds"),
    [("public, max-age=900", 900), ("max-age=0", 0), ("no-store", None), (None, None)],
)
def test_a_responses_max_age_is_read_from_its_cache_control(cache_control, seconds):
    from providerfakes import Answer

    assert core.max_age(Answer(headers={"Cache-Control": cache_control} if cache_control else {})) == seconds
