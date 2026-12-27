import asyncio
import errno
import logging
import os
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from . import config
from .database import Task

VIDEO_EXTENSIONS = {
    ".avi",
    ".flv",
    ".m2ts",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".mpeg",
    ".mpg",
    ".mts",
    ".ts",
    ".vob",
    ".webm",
    ".wmv",
}


def media_path(path: str) -> Path:
    candidate = config.MEDIA / path
    resolved = candidate.resolve(strict=True)
    if not resolved.is_relative_to(config.MEDIA):
        raise ValueError("Path must be inside the media directory")
    if resolved != candidate:
        raise ValueError("Use a direct path without symlinks or '..'")
    return resolved


async def probe(path: Path) -> Task:
    original = path.stat()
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
    try:
        output, _ = await asyncio.wait_for(process.communicate(), timeout=30)
    except TimeoutError as exc:
        raise ValueError(f"Timed out reading {path.name}") from exc
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode:
        raise ValueError(f"Cannot read media file: {path.name}")
    duration = output.strip()
    return Task(
        path=str(path),
        size=original.st_size,
        mtime_ns=original.st_mtime_ns,
        duration=0 if duration == b"N/A" else float(duration),
    )


async def inspect_media(value: str) -> list[Task]:
    path = media_path(value)
    if path.is_file():
        return [await probe(path)]
    if not path.is_dir():
        raise ValueError("Expected a file or directory")
    files = sorted(
        p
        for p in path.iterdir()
        if p.suffix.lower() in VIDEO_EXTENSIONS and not p.is_symlink() and p.is_file()
    )
    if not files:
        raise ValueError("Folder contains no supported videos")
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


def work_dirs(item: Task) -> tuple[Path, Path]:
    # Claim time is persisted before FFmpeg starts, even if the process is killed.
    assert item.id is not None and item.started is not None
    name = f".tiny-transcoder-{item.id}-{item.started:%Y%m%d%H%M%S%f}"
    return config.CACHE / f"{name}-cache", Path(item.path).parent / f"{name}-stage"


def cleanup(folder: Path) -> None:
    try:
        if folder.parent != config.CACHE and not folder.is_relative_to(config.MEDIA):
            return
        if folder.resolve() != folder:
            return
        for name in ("output.mkv", "link-test"):
            (folder / name).unlink(missing_ok=True)
        folder.rmdir()
    except FileNotFoundError:
        pass
    except OSError:
        logging.exception("Could not clean up %s", folder)


@contextmanager
def workspace(folder: Path) -> Generator[Path]:
    folder.mkdir(mode=0o700)
    try:
        yield folder / "output.mkv"
    finally:
        cleanup(folder)


def check_links(staged: Path) -> None:
    # Detect unsupported mounts before spending hours on an encode.
    test = staged.with_name("link-test")
    staged.touch(exist_ok=False)
    os.link(staged, test)
    test.unlink()
    staged.unlink()


async def install(
    source: Path,
    output: Path,
    staged: Path,
    original: os.stat_result,
    cancelled: asyncio.Event,
) -> int:
    size = output.stat().st_size
    if not size:
        raise ValueError("FFmpeg produced an empty file")
    dest = check_destination(source)
    # Publish only a complete file on the destination filesystem.
    await asyncio.to_thread(stage, output, staged, cancelled)
    if cancelled.is_set():
        raise InterruptedError("Cancelled")
    current = source.lstat()
    if (
        not os.path.samestat(original, current)
        or original.st_size != current.st_size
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
