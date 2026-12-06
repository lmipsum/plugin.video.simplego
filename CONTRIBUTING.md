# Contributing to plugin.video.simplego

Thanks for considering a contribution! These are guidelines, not hard rules;
use your best judgment and feel free to propose changes to this document.

## What belongs here

The add-on plays Telekom TV GO with the user's own subscription. Changes are welcome when they:

- follow a change of the web player or the backend it talks to;
- add a feature the web player has (catch-up, recordings, more of the guide);
- fix a bug, improve tests or documentation, or support another Kodi version or platform.

Out of scope: anything that bypasses the subscription, the login's reCAPTCHA,
the geo-restriction, the concurrent stream limit or the DRM.

## Getting started

```bash
python -m pip install -r requirements-dev.txt
pip install pre-commit && pre-commit install
python -m pytest
python scripts/build_zip.py
```

What the Kodi repository's reviewers' bot will say about the zip's content (unzipped into `build/`):

```bash
kdk addon validate --release nexus build/plugin.video.simplego
```

On an Android TV device with the add-on installed and logged in (adb connected; in Kodi, debug
logging and *Allow remote control from applications on this system* on):

```bash
python scripts/device_check.py --device <device-ip>:5555 --background
```

## Style

- Follow the existing code: ruff (`ruff check`, `ruff format`) with the settings in `ruff.toml`.
- Write for Python 3.8: the Kodi repository's checkers take it as the floor on Nexus (ruff checks the syntax,
  not the standard library, so no `zip(strict=...)` or other 3.9+ names). The tests run on 3.11, as Kodi does on Android.
- Explain *why* in comments where the platform forces something unusual.
- Add or update tests for every behaviour change outside Kodi-only code.
- Write code, comments, commit messages and issues in English.
- Start commit subjects with a [Conventional Commits](https://www.conventionalcommits.org/) type, no
  scope, and reference an issue in the message: the commit-msg hook (`pre-commit install`) and CI check it.
  `feat:` and `fix:` subjects become the add-on's news at the next release, so write them for users
  (`feat: remove expired rows from Continue watching`); `refactor:`, `test:`, `ci:`, `docs:` stay out.

## No secrets, no personal setups

Never commit tokens, login redirect URLs, account or device identifiers, IP
addresses or logs that contain them — not even as examples. Use placeholders such
as `aaaa.bbbb.cccc`. CI refuses anything shaped like a token.

## Pull requests

Open pull requests against the `dev` branch; `dev` and `main` take changes through pull requests. A pull
request into `dev` is squash-merged: its title becomes the commit's subject and its body the message, so
the *commit-rules* check refuses a title and body that break the commit rules, and the *pr-rules* check,
required like the tests, refuses one whose body closes no open issue (`Closes #12`: the issue closes when
the commit reaches `main`), that takes out a `TODO(#N)` without closing #N, or adds a private IP address.
Dependabot's updates need no issue to close.
The *Kodi add-on checker* check fails a pull request that adds a finding of the Kodi repository reviewers'
bot (`kdk compare` against the base), hints too; what the base already has does not count.

## Releases

Merge `dev` into `main` with a pull request. release-please keeps a release pull request open on `main`
with the next version from the commit types, and the *news* workflow writes the version's news into its
`addon.xml` (the `feat:` and `fix:` commits since the last release). Merging it tags `vX.Y.Z` and
publishes the release: the zip, its notes the version's news. To submit a version to Kodi's official
repository, run the *kodi-submit* workflow with its tag.
To try a branch on a device first, run the *build* workflow on it and take the zip from its artifacts.
