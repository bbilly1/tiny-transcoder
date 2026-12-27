import asyncio
import errno
import os
import subprocess
from pathlib import Path

import pytest

from src import config
from src.database import Task, now
from src.media import inspect_media, install, probe, workspace
from src.transcode import Transcode, command


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MEDIA", tmp_path)
    monkeypatch.setattr(config, "CACHE", tmp_path)
    monkeypatch.setattr(config, "HWACCEL", None)
    monkeypatch.setattr(config, "OPTIONS", {"c:v": "ffv1"})
    path = tmp_path / "test video.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=64x64:duration=1",
            "-c:v",
            "mpeg4",
            path,
        ],
        check=True,
    )
    return path


def queued(path: Path) -> Task:
    item = asyncio.run(probe(path))
    item.id = 1
    item.started = now()
    return item


def test_folder_skips_artwork_and_subfolders(source):
    video = source.rename(source.with_suffix(".MP4"))
    poster = video.with_name("poster.jpg")
    poster.write_bytes(video.read_bytes())
    (video.parent / "extras").mkdir()
    (video.parent / "alias.mp4").symlink_to(video)
    assert [i.path for i in asyncio.run(inspect_media("."))] == [str(video)]
    with pytest.raises(ValueError, match="symlink"):
        asyncio.run(inspect_media("alias.mp4"))
    assert asyncio.run(inspect_media("poster.jpg"))[0].path == str(poster)


def test_changed_source_is_rejected_before_encoding(source):
    item = queued(source)
    original = source.read_bytes()
    modified = source.stat().st_mtime_ns + 10_000_000_000
    os.utime(source, ns=(modified, modified))
    with pytest.raises(ValueError, match="Source changed"):
        asyncio.run(Transcode().run(item))
    assert source.read_bytes() == original
    assert list(source.parent.iterdir()) == [source]


def test_transcode_and_replace_twice(source):
    dest = source.with_suffix(".mkv")
    for path in [source, dest]:
        job = Transcode()
        size = asyncio.run(job.run(queued(path)))
        assert size == dest.stat().st_size > 0
        assert job.progress.seconds > 0
        assert list(source.parent.iterdir()) == [dest]


def test_failure_and_collision_leave_files_alone(source, monkeypatch):
    original = source.read_bytes()
    monkeypatch.setattr(config, "OPTIONS", {"c:v": "no-such-codec"})
    with pytest.raises(ValueError, match="no-such-codec"):
        asyncio.run(Transcode().run(queued(source)))
    assert list(source.parent.iterdir()) == [source]
    dest = source.with_suffix(".mkv")
    dest.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        asyncio.run(Transcode().run(queued(source)))
    assert dest.read_bytes() == b"existing"
    assert source.read_bytes() == original


def test_cancel_during_cross_mount_copy(source, monkeypatch):
    original = source.read_bytes()
    output = source.parent / "cache.mkv"
    output.write_bytes(b"x" * (4 * 1024 * 1024 + 1))
    cancelled = asyncio.Event()

    def cross_mount(self, target):
        raise OSError(errno.EXDEV, "Different mount")

    monkeypatch.setattr(Path, "replace", cross_mount)
    with workspace(source.parent / "staging") as staged:
        monkeypatch.setattr(cancelled, "is_set", lambda: staged.stat().st_size > 0)
        with pytest.raises(InterruptedError):
            asyncio.run(install(source, output, staged, source.stat(), cancelled))
        assert 0 < staged.stat().st_size < output.stat().st_size
    assert source.read_bytes() == original
    assert set(source.parent.iterdir()) == {source, output}


def test_options_are_ordered_and_preserve_spaces(monkeypatch):
    monkeypatch.setattr(config, "HWACCEL", "cuda")
    monkeypatch.setattr(
        config,
        "OPTIONS",
        {
            "c:v": "libx265",
            "crf": 23,
            "metadata": ["title=Two words", "year=2000"],
            "an": None,
        },
    )
    args = command(Path("input file"), Path("out.mkv"))
    assert args[args.index("-hwaccel") :] == [
        "-hwaccel",
        "cuda",
        "-i",
        "input file",
        "-c:v",
        "libx265",
        "-crf",
        "23",
        "-metadata",
        "title=Two words",
        "-metadata",
        "year=2000",
        "-an",
        "out.mkv",
    ]
