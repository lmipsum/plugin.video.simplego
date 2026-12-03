#!/usr/bin/env python3
"""Check that the provider still takes the add-on's calls; the web-player workflow runs it daily.

    check_web_player.py

As the add-on does with no state kept, and with its certificates (certifi's and resources/certs):
reads the web client's constants from the web player's startup page (see
provider.core.CLIENT_CONSTANTS) and makes a guest call with them (the channel list).
Prints what it found, never the constants' values.
Exits 0 if the call is answered; 2 if the provider refuses the client (the page lacks a constant,
or the call is refused with them: the add-on needs a change); 1 on any other failure (the network).
"""

import glob
import os
import sys
import tempfile

import certifi

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

from resources.lib.provider import core  # noqa: E402
from resources.lib.provider import errors  # noqa: E402
from resources.lib.provider import statefile  # noqa: E402

REFUSED = 2
# The certificates the web player's host fails to send (see clientfactory.ca_bundle).
CERTS = os.path.join(ROOT, "resources", "certs")


def main():
    with tempfile.TemporaryDirectory() as profile:
        bundle = os.path.join(profile, "ca-bundle.pem")
        with open(bundle, "w") as out:
            for path in [certifi.where()] + sorted(glob.glob(os.path.join(CERTS, "*.crt"))):
                with open(path) as f:
                    out.write(f.read() + "\n")
        api = core.Api(statefile.State(os.path.join(profile, core.STATE_FILE)), bundle)
        try:
            data = api.call("/epg/channel", "START_UP", "EPG_CHANNEL", params={"includeVirtualChannels": "false"})
        except errors.ClientRefusedError as e:
            print("The provider refuses the add-on's calls: %s" % e)
            return REFUSED
        except errors.ApiError as e:
            print("The check could not be made: %s" % e)
            return 1
    print("The provider answers the add-on's calls: %d channels in the public list." % len(data.get("channels") or []))
    return 0


if __name__ == "__main__":
    sys.exit(main())
