import asyncio
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import config
from .database import Task
from .media import (
    check_destination,
    check_links,
    install,
    media_path,
    work_dirs,
    workspace,
)


@dataclass
class Progress:
    id: int
    seconds: float = 0
    fps: float = 0
    speed: float = 0
    size: int = 0

    def update(self, line: bytes) -> None:
        key, _, value = line.strip().partition(b"=")
        if value == b"N/A":
            return
        match key:
            case b"out_time_us":
                self.seconds = max(0, int(value) / 1_000_000)
            case b"fps":
                self.fps = float(value)
            case b"speed":
                self.speed = float(value.rstrip(b"x"))
            case b"total_size":
                self.size = int(value)


def command(source: Path, output: Path) -> list[str]:
    args = [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-xerror",
        "-abort_on",
        "empty_output",
        "-progress",
        "pipe:1",
        "-nostats",
    ]
    if config.HWACCEL:
        args.extend(["-hwaccel", config.HWACCEL])
    args.extend(["-i", str(source)])
    for key, value in config.OPTIONS.items():
        for item in value if isinstance(value, list) else [value]:
            args.append(f"-{key}")
            if item is not None:
                args.append(str(item))
    return [*args, str(output)]


async def stop(process: asyncio.subprocess.Process) -> None:
    if process.returncode is None:
        try:
            process.terminate()
        except ProcessLookupError:
            return
        try:
            await asyncio.wait_for(process.wait(), timeout=5)
        except TimeoutError:
            process.kill()
            await process.wait()


class Transcode:
    def __init__(self, item: Task) -> None:
        assert item.id is not None
        self.item = item
        self.progress = Progress(item.id)
        self.cancelled = asyncio.Event()
        self.process: asyncio.subprocess.Process | None = None

    async def cancel(self) -> None:
        self.cancelled.set()
        if self.process:
            await stop(self.process)

    async def run(self) -> int:
        item = self.item
        source = media_path(item.path)
        if str(source) != item.path or not source.is_file():
            raise ValueError("Source path changed")
        original = source.stat()
        if (original.st_size, original.st_mtime_ns) != (item.size, item.mtime_ns):
            raise ValueError("Source changed. Remove and add it again.")
        dest = check_destination(source)
        cache, staging = work_dirs(item)
        with workspace(cache) as output, workspace(staging) as staged:
            if dest != source:
                check_links(staged)
            await self.encode(source, output)
            if self.cancelled.is_set():
                raise InterruptedError("Cancelled")
            return await install(source, output, staged, original, self.cancelled)

    async def encode(self, source: Path, output: Path) -> None:
        with tempfile.TemporaryFile(dir=output.parent) as errors:
            process = await asyncio.create_subprocess_exec(
                *command(source, output),
                stdout=asyncio.subprocess.PIPE,
                stderr=errors,
            )
            self.process = process
            try:
                if self.cancelled.is_set():
                    raise InterruptedError("Cancelled")
                assert process.stdout
                async for line in process.stdout:
                    self.progress.update(line)
                if await process.wait():
                    errors.seek(max(0, errors.tell() - 1000))
                    message = errors.read().decode(errors="replace").strip()
                    raise ValueError(message or "FFmpeg failed")
            finally:
                await stop(process)
                self.process = None
