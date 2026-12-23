"""The guide's blocks kept on disk: written whole or not at all, good as long as the provider says, parsed once per file."""

import os
import threading
import time

from resources.lib.provider import guideblocks
from resources.lib.util import atomicfile

DAY, OFFSET = "2026-10-27", 15


def test_a_block_whose_folder_is_missing_is_not_kept(tmp_path):
    path = guideblocks.block_path(str(tmp_path / "gone"), DAY, OFFSET)
    guideblocks.store_block(path, None, {"1001": []})  # fetched again next time
    assert not (tmp_path / "gone").exists()


def test_a_block_that_cannot_be_written_leaves_no_file_behind(tmp_path, monkeypatch):
    def full_disk(src, dst):
        raise OSError("No space left on device")

    monkeypatch.setattr(atomicfile.os, "replace", full_disk)
    guideblocks.store_block(guideblocks.block_path(str(tmp_path), DAY, OFFSET), None, {"1001": []})
    assert list(tmp_path.iterdir()) == []  # the half-written temp file is gone too


def test_a_block_read_again_is_not_parsed_again_until_its_file_changes(tmp_path, monkeypatch):
    path = guideblocks.block_path(str(tmp_path), DAY, OFFSET)
    guideblocks.store_block(path, None, {"1001": [{"start_time": "a"}]})
    parsed = []
    original = guideblocks.json.loads
    monkeypatch.setattr(guideblocks.json, "loads", lambda text: parsed.append(1) or original(text))
    assert guideblocks.read_channels(path, None) == guideblocks.read_channels(path, {"1001"})
    assert len(parsed) == 1
    guideblocks.store_block(path, None, {"1001": [{"start_time": "b"}]})
    os.utime(path, ns=(0, os.stat(path).st_mtime_ns + 10**9))  # fetched again
    assert guideblocks.read_channels(path, None)["1001"][0]["start_time"] == "b" and len(parsed) == 2


def _kept_since(path, seconds):
    """Make a kept block look fetched this many seconds ago."""
    then = time.time() - seconds
    os.utime(path, (then, then))


def _upcoming(days_ahead=0):
    """Return (date, offset) of a block starting `days_ahead` days after the next block's start."""
    start = (int(time.time()) // guideblocks.BLOCK_SECONDS + 1) * guideblocks.BLOCK_SECONDS + days_ahead * guideblocks.DAY_SECONDS
    return time.strftime("%Y-%m-%d", time.gmtime(start)), time.gmtime(start).tm_hour


def test_a_block_not_over_stays_good_as_long_as_the_providers_max_age(tmp_path):
    date, offset = _upcoming()
    path = guideblocks.block_path(str(tmp_path), date, offset)
    guideblocks.store_block(path, None, {"1001": []}, max_age=600)
    _kept_since(path, 500)
    assert guideblocks.block_header(path, None, date, offset) is not None
    _kept_since(path, 700)
    assert guideblocks.block_header(path, None, date, offset) is None


def test_a_block_without_a_max_age_is_fetched_again_unless_over(tmp_path):
    date, offset = _upcoming()
    path = guideblocks.block_path(str(tmp_path), date, offset)
    guideblocks.store_block(path, None, {"1001": []})  # kept before the max-age was noted, or none said
    assert guideblocks.block_header(path, None, date, offset) is None
    over = guideblocks.block_path(str(tmp_path), DAY, OFFSET)
    guideblocks.store_block(over, None, {"1001": []})  # fetched after it ended: never changes
    assert guideblocks.block_header(over, None, DAY, OFFSET) is not None


def test_a_far_block_is_kept_longer_than_the_providers_max_age(tmp_path):
    date, offset = _upcoming(days_ahead=3)
    path = guideblocks.block_path(str(tmp_path), date, offset)
    guideblocks.store_block(path, None, {"1001": []}, max_age=900)
    _kept_since(path, 3600)
    assert guideblocks.block_header(path, None, date, offset) is not None
    _kept_since(path, guideblocks.FAR_BLOCK_FRESH + 60)
    assert guideblocks.block_header(path, None, date, offset) is None


def test_a_block_fetched_again_unchanged_has_the_same_digest(tmp_path):
    # Whatever temporary file (process, thread) it was written under: an unchanged block is not made again.
    path = guideblocks.block_path(str(tmp_path), DAY, OFFSET)
    channels = {"1001": [{"start_time": "a"}]}
    writer = threading.Thread(target=guideblocks.store_block, args=(path, None, channels, 900))
    writer.start()
    writer.join()
    before = guideblocks.GuideBlock(path, None, 1).digest()
    guideblocks.store_block(path, None, channels, 900)
    assert guideblocks.GuideBlock(path, None, 1).digest() == before
