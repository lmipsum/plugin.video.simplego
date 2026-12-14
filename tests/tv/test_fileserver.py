"""Kodi TV's file server: only the exported files, read-only, and when IPTV Simple read the playlist."""

import socket
import sys
import urllib.error
import urllib.request

import pytest

from resources.lib.tv import fileserver
from resources.lib.tv import iptvfiles
from resources.lib.tv import tvfiles


def _free_port():
    with socket.socket() as s:
        s.bind((fileserver.HOST, 0))
        return s.getsockname()[1]


@pytest.fixture
def served(kodi, tmp_path):
    (tmp_path / tvfiles.PLAYLIST).write_bytes(b"#EXTM3U\n")
    (tmp_path / iptvfiles.STATE).write_bytes(b"{}")
    files = fileserver.FileServer(str(tmp_path))
    assert files.serve(_free_port())
    yield files
    files.stop()


def _get(files, name):
    try:
        with urllib.request.urlopen(fileserver.address(files.port, name), timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def test_the_playlist_is_served_and_its_read_noted(served, kodi):
    assert fileserver.last_read() == 0
    assert _get(served, tvfiles.PLAYLIST) == (200, b"#EXTM3U\n")
    assert fileserver.last_read() > 0


def test_only_the_files_iptv_simple_reads_are_served(served):
    assert _get(served, iptvfiles.STATE)[0] == 404  # ours, not IPTV Simple's
    assert _get(served, "../" + tvfiles.PLAYLIST)[0] == 404
    assert _get(served, tvfiles.GUIDE)[0] == 404  # not exported yet


# HTTPServer sets SO_REUSEADDR, with which Windows binds a port in use; Android (Linux) does not.
@pytest.mark.skipif(sys.platform == "win32", reason="Windows binds a port in use with SO_REUSEADDR")
def test_a_taken_port_is_reported_and_nothing_served(served, kodi, tmp_path):
    other = fileserver.FileServer(str(tmp_path))
    assert not other.serve(served.port)
    assert other.port is None
