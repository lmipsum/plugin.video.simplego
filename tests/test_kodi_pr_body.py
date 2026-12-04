"""The Kodi submission's description brought up to the version: its version number and news, the rest as it is."""

import kodi_pr_body
import pytest

BODY = """### Add-on details:

  - Version number: 1.0.1
  - Kodi/repository version: nexus

### Description of changes:

v1.0.1 (2026-01-01)
- Old

### Checklist:

- [x] Done"""
XML = """<addon id="plugin.video.simplego" name="Simple GO" version="1.0.2" provider-name="x">
        <news>v1.0.2 (2026-01-02)
- New &amp; better

v1.0.1 (2026-01-01)
- Old</news>
</addon>"""


def test_the_version_and_the_news_are_this_versions():
    body = kodi_pr_body.updated(BODY, XML)
    assert "  - Version number: 1.0.2\n  - Kodi/repository version: nexus" in body
    assert "changes:\n\nv1.0.2 (2026-01-02)\n- New & better\n\nv1.0.1 (2026-01-01)\n- Old\n\n### Checklist:" in body
    assert body.endswith("- [x] Done")


def test_a_description_not_as_the_template_has_it_is_left_alone():
    with pytest.raises(ValueError):
        kodi_pr_body.updated("Something else.", XML)
