# Simple GO

[![Tests](https://img.shields.io/github/actions/workflow/status/lmipsum/plugin.video.simplego/tests.yml?branch=main&label=tests&style=plastic)](https://github.com/lmipsum/plugin.video.simplego/actions/workflows/tests.yml)
[![Secrets scan](https://img.shields.io/github/actions/workflow/status/lmipsum/plugin.video.simplego/secrets-scan.yml?branch=main&label=secrets%20scan&style=plastic)](https://github.com/lmipsum/plugin.video.simplego/actions/workflows/secrets-scan.yml)
[![Release](https://img.shields.io/github/v/release/lmipsum/plugin.video.simplego?style=plastic)](https://github.com/lmipsum/plugin.video.simplego/releases/latest)
[![License](https://img.shields.io/badge/dynamic/xml?url=https%3A%2F%2Fraw.githubusercontent.com%2Flmipsum%2Fplugin.video.simplego%2Fmain%2Faddon.xml&query=%2F%2Flicense&label=license&color=blue&style=plastic)](LICENSE.txt)
[![Kodi](https://img.shields.io/badge/dynamic/xml?url=https%3A%2F%2Fraw.githubusercontent.com%2Flmipsum%2Fplugin.video.simplego%2Fmain%2Faddon.xml&query=substring-before(%2F%2Fimport%5B%40addon%3D'inputstream.adaptive'%5D%2F%40version%2C'.')&suffix=%2B&label=Kodi&logo=kodi&logoColor=white&color=17B2E7&style=plastic)](https://kodi.tv/)
[![Ruff](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Flmipsum%2Fplugin.video.simplego%2Fmain%2F.pre-commit-config.yaml&query=%24.repos%5B1%5D.rev&label=ruff&logo=ruff&logoColor=white&color=D7FF64&style=plastic)](https://github.com/astral-sh/ruff)

Simple GO (`plugin.video.simplego`) is an unofficial [Kodi](https://kodi.tv/) add-on for Magyar Telekom's
[TV GO](https://player.telekomtvgo.hu/) service: live TV and radio with your own subscription,
watching back, and, if you want it, the channels plus programme guide in Kodi's TV section.

This add-on is not affiliated with or endorsed by Magyar Telekom Nyrt. You need a valid Telekom TV GO
subscription. Use it at your own risk: you are responsible for using it within your subscription's terms,
and, to the extent permitted by law, the authors accept no liability for any consequence, including
restrictions on your account.

## Where to watch

In the add-on's own lists under *Add-ons → Video add-ons*, and, once set up in IPTV Simple Client,
in Kodi's TV section with its programme guide (see [Kodi TV](#kodi-tv)). The two work side by side.

*Settings → General* applies to both: the guide's category colours, and the cast on the
information page, by programme type.

## Features

- Live TV and radio of your subscription, with what is on now and next; the web guide's channel
  lists and your favourite channels, in your account's own channel order.
- *Play from beginning* for the programme on air, from the channel's context menu, as far as the web
  player allows it.
- Watching back: your favourite programmes' airings in a picker (a series by its seasons), any
  programme of the last 7 days in the TV menu's guide.
- *Continue watching*: where you left a programme off, here or in the Telekom apps.
- *My content*: your channels, favourite programmes, rented titles and *Continue watching* in one menu.
- *Filmpremier*: the web player's genres and film search; free, rented and subscribed films and
  series play, with their trailers; the others list their offers and prices, to rent or buy on the Telekom TV GO website.
  Renting and buying are left to the website. A front page offer of films, such as free films for a
  holiday, gets a highlighted main menu row while it runs.
- Favourite channels and programmes, the channel order and watching positions are saved to your
  account, so the web and the mobile app show them too.
- Parental lock with the account's PIN, as in the Telekom apps: by age rating, per programme, wherever
  it plays. Kodi's own channel lock (*Settings → PVR & Live TV → Parental control*) is separate: it
  locks whole channels, in the TV section only.
- Login from a phone by QR code; Kodi counts as one device.

## Requirements

- Kodi 20 (Nexus) or newer on Android, with InputStream Adaptive (installed automatically).
- Kodi on other systems is refused: the licence server does not accept their Widevine module.

| Platform | Minimum to try | Tested on | Result |
|---|---|---|---|
| Android TV / Google TV | Android 5.0 | Android 14 | Works |
| Android phone, tablet | Android 5.0 | Android 13 | Works |

Tested on another device or version? Please [open an issue](https://github.com/lmipsum/plugin.video.simplego/issues/new/choose).

## Installation

From Kodi's official repository, which installs its updates too: *Settings → Add-ons → Install
from repository → Kodi Add-on repository → Video add-ons → Simple GO*.

A version newer than the repository's: download `plugin.video.simplego-<version>.zip` from the
[latest release](https://github.com/lmipsum/plugin.video.simplego/releases/latest), enable *Unknown
sources* (*Settings → System → Add-ons*), then *Settings → Add-ons → Install from zip file*.

## Logging in

Choose *Log in* in the main menu. On a phone or tablet, tap the address under the QR code; on other
devices, scan the QR code with a phone on the same network. Tap *Log in with Telekom account*, log in
with your TV GO e-mail address and password, then copy the **web address** of the page you land on
(not its text) and send it back on the add-on's page.
The login lasts about a year. The add-on never sees your password, only the login it gets back.

## Kodi TV

The add-on serves the channels and the guide on this device to PVR IPTV Simple Client, which shows them
in Kodi's TV section. *Settings → TV menu → Set up the TV menu…* shows these steps and opens its
add-on configurations.

1. Install *Add-ons → Install from repository → PVR clients → PVR IPTV Simple Client*.
2. In its add-on configurations, add one:
   - *General*: name *Simple GO*; *Location* *Remote path (Internet address)*; *M3U playlist URL*
     `http://127.0.0.1:52100/channels.m3u`; *Auto refresh mode* *Repeated refresh*, *Refresh interval* 60.
   - *Catchup*: *Enable catchup* on.
   - Optional, for the genres' colours and names: *Genres*: *Use genre text from XMLTV when mapping
     genres* on; *Location* *Remote path (Internet address)*; *Genres URL* `http://127.0.0.1:52100/genres.xml`.
3. To remove it, disable or remove the configuration there.

The *Set up the TV menu…* row shows when IPTV Simple Client last read the channels. The add-on exports
only while it does, on its schedule (*Refresh*) and right after a change that affects the files. The
guide covers the days Kodi's own guide shows (*Settings → PVR & Live TV → Guide*). *Port* (52100)
changes the addresses above.

## Devices

Telekom allows only a few devices per account. *Log out* removes Kodi from the account, and
*Settings → General → My devices* lists the account's devices so you can remove the ones no longer used.

Log out before uninstalling the add-on together with its data; otherwise remove the old device under
*My devices* from the new login, or in the provider's own apps.

## Troubleshooting

| Message | Cause |
|---|---|
| Playback is refused from this internet address. | The provider blocks some addresses, mostly VPN, proxy or data-centre ones; another exit or no VPN helps. |
| The licence server does not accept this device's Widevine module | Kodi not on Android; see [Requirements](#requirements). |
| `max sessions for platform group exceeded` (2413) | Too many streams at once on the account (other devices, or a crashed Kodi's sessions not timed out yet). |
| The login has expired or was used elsewhere | Log in again. |
| Telekom TV GO no longer accepts the add-on's requests | The web player changed; an update of the add-on is needed. |

## Support

Bug reports and questions: [GitHub issues](https://github.com/lmipsum/plugin.video.simplego/issues).
Contributions: see [CONTRIBUTING.md](CONTRIBUTING.md).

### Reporting a problem

A bug report needs the Kodi log of the problem, with debug logging on:

1. *Settings → System → Logging → Enable debug logging*.
2. Do what goes wrong once more.
3. Upload `kodi.log` with Kodi's own *Kodi Logfile Uploader* add-on, or take it from
   `Android/data/org.xbmc.kodi/files/.kodi/temp/kodi.log` on the device's storage.

The add-on's own lines start with `[plugin.video.simplego]`. Before posting, remove tokens and login
addresses (anything with `access_token` or `refresh_token`), account and device identifiers and IP
addresses. Switch debug logging off again afterwards: it makes the log grow fast.

## License

Copyright (C) 2026 lmipsum. Released under the [GNU General Public License v3.0 or later](LICENSE.txt).

Telekom and TV GO are trademarks of their respective owners; they are used here only to name the
service the add-on works with.
