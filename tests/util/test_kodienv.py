"""Where the add-on runs: Android, and InputStream Adaptive there."""

import pytest

from resources.lib.util import kodienv


@pytest.mark.parametrize(("android", "expected"), [(True, False), (False, True)])
def test_only_android_widevine_is_trusted(kodi, android, expected):
    kodi.CONDITIONS["System.Platform.Android"] = android
    assert kodienv.untrusted_widevine() is expected
