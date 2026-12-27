import asyncio
import errno
import subprocess
from pathlib import Path

import pytest

from src import config
from src.media import install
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


def test_transcode_and_replace_twice(source):
    dest = source.with_suffix(".mkv")
    for path in [source, dest]:
        job = Transcode()
        size = asyncio.run(job.run(str(path)))
        assert size == dest.stat().st_size > 0
        assert job.progress.seconds > 0
        assert list(source.parent.iterdir()) == [dest]


def test_failure_and_collision_leave_files_alone(source, monkeypatch):
    original = source.read_bytes()
    monkeypatch.setattr(config, "OPTIONS", {"c:v": "no-such-codec"})
    with pytest.raises(ValueError, match="no-such-codec"):
        asyncio.run(Transcode().run(str(source)))
    assert list(source.parent.iterdir()) == [source]
    dest = source.with_suffix(".mkv")
    dest.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        asyncio.run(Transcode().run(str(source)))
    assert dest.read_bytes() == b"existing"
    assert source.read_bytes() == original


def test_cancel_during_cross_mount_copy(source, monkeypatch):
    original = source.read_bytes()
    output = source.parent / "cache.mkv"
    output.write_bytes(b"new")
    cancelled = asyncio.Event()

    def cross_mount(self, target):
        cancelled.set()
        raise OSError(errno.EXDEV, "Different mount")

    monkeypatch.setattr(Path, "replace", cross_mount)
    with pytest.raises(InterruptedError):
        asyncio.run(install(source, output, source.stat(), cancelled))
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
