import asyncio
import errno
import os
import tempfile
from pathlib import Path

from . import config
from .database import Task


def media_path(path: str) -> Path:
    resolved = (config.MEDIA / path).resolve(strict=True)
    if not resolved.is_relative_to(config.MEDIA):
        raise ValueError("Path must be inside the media directory")
    return resolved


async def probe(path: Path) -> Task:
    process = await asyncio.create_subprocess_exec(
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    output, _ = await process.communicate()
    if process.returncode:
        raise ValueError(f"Cannot read media file: {path.name}")
    duration = output.strip()
    return Task(
        path=str(path),
        size=path.stat().st_size,
        duration=0 if duration == b"N/A" else float(duration),
    )


async def inspect_media(value: str) -> list[Task]:
    path = media_path(value)
    if path.is_file():
        return [await probe(path)]
    if not path.is_dir():
        raise ValueError("Expected a file or directory")
    files = sorted(p for p in path.iterdir() if not p.is_symlink() and p.is_file())
    if not files:
        raise ValueError("Folder contains no files")
    return [await probe(p) for p in files]


def check_destination(source: Path) -> Path:
    dest = source.with_suffix(".mkv")
    if source != dest and (dest.exists() or dest.is_symlink()):
        raise FileExistsError(f"Output already exists: {dest.name}")
    return dest


def stage(output: Path, staged: Path, cancelled: asyncio.Event) -> None:
    try:
        output.replace(staged)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    # Separate Docker mounts often cannot be renamed across.
    with output.open("rb") as src, staged.open("xb") as target:
        while chunk := src.read(4 * 1024 * 1024):
            if cancelled.is_set():
                raise InterruptedError("Cancelled")
            target.write(chunk)


async def install(
    source: Path, output: Path, original: os.stat_result, cancelled: asyncio.Event
) -> int:
    size = output.stat().st_size
    if not size:
        raise ValueError("FFmpeg produced an empty file")
    dest = check_destination(source)
    # Publish only a complete file on the destination filesystem.
    with tempfile.TemporaryDirectory(dir=source.parent, prefix=".tiny-") as folder:
        staged = Path(folder) / "output.mkv"
        await asyncio.to_thread(stage, output, staged, cancelled)
        if cancelled.is_set():
            raise InterruptedError("Cancelled")
        current = source.lstat()
        if (
            not os.path.samestat(original, current)
            or original.st_mtime_ns != current.st_mtime_ns
            or media_path(str(source)) != source
        ):
            raise ValueError("Source changed during transcode")
        if os.geteuid() == 0:
            os.chown(staged, original.st_uid, original.st_gid)
        staged.chmod(original.st_mode & 0o777)
        if dest == source:
            staged.replace(source)
        else:
            # Creating a link fails atomically if the name was taken mid-run.
            os.link(staged, dest)
            try:
                source.unlink()
            except OSError:
                dest.unlink()
                raise
    return size
