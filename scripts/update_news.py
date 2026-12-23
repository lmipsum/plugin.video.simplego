#!/usr/bin/env python3
"""Put this version's changes into addon.xml's <news>: the feat: and fix: commits since the last version tag.

A breaking change's note (its commit's "BREAKING CHANGE:" footer) follows its line: what it asks of users.

Run on the release pull request, which raises the version (.github/workflows/news.yml); the release takes
the news from addon.xml as it is (.github/workflows/release.yml).
`update_news.py notes` prints this version's block from addon.xml, for the release notes; none: exit 1.
Other commits (refactor:, test:, ci:, docs: ...) tell users nothing and stay out. Kodi shows the news on
the add-on's page; kodi-addon-checker warns over LIMIT characters, so older versions' blocks go first.
Prints this version's block, for the release notes.
"""

import datetime
import os
import re
import subprocess
import sys
from xml.sax.saxutils import escape
from xml.sax.saxutils import unescape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMIT = 1500
# A Conventional Commits subject that users would care about: "feat: ..." or "fix(scope): ...".
USER_FACING = re.compile(r"^(?:feat|fix)(?:\([^)]*\))?!?:\s*(.+?)(?:\s+\(#\d+\))?$")
NEWS = re.compile(r"\n?[ \t]*<news>(.*?)</news>", re.S)
# A breaking change's note in a commit's body, as Conventional Commits write it.
BREAKING = re.compile(r"^BREAKING[ -]CHANGE:\s*(.+?)\.?\s*$", re.M)
# git log's separators of a commit's subject and body, and of the commits.
FIELD, RECORD = "\x1f", "\x1e"


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)


def last_tag():
    """Return the latest version tag; None before the first release.

    By version, not by reachability: a release tags main's merge of dev, which dev does not reach.
    """
    found = git("tag", "--list", "v*", "--sort=-v:refname")
    tags = found.stdout.split() if found.returncode == 0 else []
    return tags[0] if tags else None


def changes(commits):
    """Return the user-facing lines of commits, (subject, body) pairs, oldest first.

    Their prefixes are dropped, and the pull request's number a squash merge puts at the end ("(#58)");
    a breaking change's notes follow its line.
    """
    lines = []
    for subject, body in commits:
        found = USER_FACING.match(subject.strip())
        if found:
            lines += [_capitalized(text) for text in [found.group(1)] + BREAKING.findall(body)]
    return lines


def commits(log):
    """Return git log's commits, written with FIELD and RECORD (see main), as (subject, body) pairs."""
    return [tuple((record.strip("\n") + FIELD).split(FIELD)[:2]) for record in log.split(RECORD) if record.strip()]


def _capitalized(text):
    return text[:1].upper() + text[1:]


def block(version, date, lines):
    """Return one version's news: a heading line, then its changes."""
    return "v%s (%s)\n%s" % (version, date, "\n".join("- " + line for line in lines or ["Maintenance update."]))


def merged(new, old):
    """Return the new block followed by as many older blocks as fit in LIMIT; an older one of its version is left out."""
    out, version = new, new.split(" ", 1)[0] + " "
    for older in (b.strip() for b in old.split("\n\n")):
        if older and not older.startswith(version) and len(out) + 2 + len(older) <= LIMIT:
            out += "\n\n" + older
    return out[:LIMIT]


def with_news(xml, news):
    """Return addon.xml with its <news> replaced (or added after <assets>)."""
    element = "\n        <news>%s</news>" % escape(news)
    if NEWS.search(xml):
        return NEWS.sub(lambda m: element, xml, count=1)
    return xml.replace("</assets>", "</assets>" + element, 1)


def notes(xml, version):
    """Return this version's block of addon.xml's news; None if it has none."""
    old = NEWS.search(xml)
    blocks = unescape(old.group(1)).split("\n\n") if old else []
    return next((b.strip() for b in blocks if b.startswith("v%s " % version)), None)


def main(argv=()):
    path = os.path.join(ROOT, "addon.xml")
    with open(path, encoding="utf-8") as f:
        xml = f.read()
    version = re.search(r'<addon [^>]*version="([^"]+)"', xml).group(1)
    if list(argv) == ["notes"]:
        found = notes(xml, version)
        if not found:
            sys.stderr.write("addon.xml has no news for v%s: run update_news.py with the version raised\n" % version)
            return 1
        print(found)
        return 0
    since = last_tag()
    log = git("log", "--no-merges", "--reverse", "--format=%s%x1f%b%x1e", *(["%s..HEAD" % since] if since else []))
    if log.returncode:
        sys.stderr.write(log.stderr)
        return 1
    new = block(version, datetime.date.today().isoformat(), changes(commits(log.stdout)))
    old = NEWS.search(xml)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(with_news(xml, merged(new, unescape(old.group(1)) if old else "")))
    print(new)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
