#!/usr/bin/env python3
"""Bring the Kodi submission pull request's description up to this version; the kodi-submit workflow runs it.

    gh pr view N --json body -q .body | kodi_pr_body.py

The submitter writes the description (its version number and the news) only when it opens the pull
request, and a newer version goes into the open one: this prints the description it read with
addon.xml's version and news in place of the old ones, the rest as it is.
"""

import os
import re
import sys
from xml.sax.saxutils import unescape

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

import update_news  # noqa: E402  (beside it: the script's own folder is on the path)

VERSION = re.compile(r'<addon id="[^"]+" name="[^"]*" version="([^"]+)"')
# The submitter's template (kodi-addon-submitter's pr-template.md): the line and the section it fills in.
VERSION_LINE = re.compile(r"(- Version number: ).*")
CHANGES = re.compile(r"(### Description of changes:\n\n).*?(\n\n### Checklist:)", re.S)


def updated(body, xml):
    """Return the description with addon.xml's version and news; ValueError if either is missing from it."""
    news = update_news.NEWS.search(xml)
    if not VERSION_LINE.search(body) or not CHANGES.search(body) or not news:
        raise ValueError("the description or addon.xml is not as the submitter's template has it")
    body = VERSION_LINE.sub(lambda m: m.group(1) + VERSION.search(xml).group(1), body, count=1)
    return CHANGES.sub(lambda m: m.group(1) + unescape(news.group(1).strip()) + m.group(2), body, count=1)


def main():
    with open(os.path.join(ROOT, "addon.xml"), encoding="utf-8") as f:
        xml = f.read()
    sys.stdout.write(updated(sys.stdin.read().replace("\r\n", "\n"), xml))


if __name__ == "__main__":
    main()
