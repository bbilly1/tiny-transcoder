import asyncio
from pathlib import Path

from sqlmodel import Session, col, select

from .database import State, Task, engine, now
from .media import cleanup, work_dirs
from .transcode import Transcode


def recover() -> None:
    with Session(engine) as db:
        for item in db.exec(select(Task).where(Task.state == State.transcoding)):
            if item.started and item.mtime_ns is not None:
                for folder in work_dirs(item):
                    cleanup(folder)
            item.state = State.failed
            item.error = "Interrupted by restart"
            item.finished = now()
        db.commit()


def claim(item_id: int | None) -> Task | None:
    with Session(engine, expire_on_commit=False) as db:
        if item_id is None:
            query = (
                select(Task).where(Task.state == State.pending).order_by(col(Task.id))
            )
            item = db.exec(query.limit(1)).first()
        else:
            item = db.get(Task, item_id)
            if not item:
                raise LookupError("Item not found")
        if not item or item.state in (State.completed, State.transcoding):
            return None
        item.state = State.transcoding
        item.started = now()
        item.finished = item.error = None
        db.commit()
        return item


async def process_item(item: Task, job: Transcode) -> None:
    dest = str(Path(item.path).with_suffix(".mkv"))
    try:
        if item.path != dest:
            with Session(engine) as db:
                if db.exec(select(Task).where(Task.path == dest)).first():
                    raise ValueError("Output already in queue")
        item.output_size = await job.run(item)
        item.state = State.completed
        item.path = dest
    except Exception as exc:
        item.state = State.failed
        item.error = "Transcode interrupted" if job.cancelled.is_set() else str(exc)
    item.finished = now()
    with Session(engine) as db:
        db.add(item)
        db.commit()


class Runner:
    """Claim synchronously before yielding to other requests."""

    def __init__(self) -> None:
        self.worker: asyncio.Task | None = None
        self.current: Transcode | None = None
        self.continuous = False
        self.lock = asyncio.Lock()

    def start(self, item_id: int | None = None) -> bool:
        if self.worker:
            raise ValueError("Queue is already running")
        item = claim(item_id)
        if not item:
            return False
        self.continuous = item_id is None
        self.current = Transcode()
        self.worker = asyncio.create_task(self.run(item))
        return True

    async def run(self, item: Task) -> None:
        try:
            while self.current:
                await process_item(item, self.current)
                following = claim(None) if self.continuous else None
                if not following:
                    break
                item = following
                self.current = Transcode()
        finally:
            self.current = None
            self.worker = None

    async def stop(self) -> None:
        self.continuous = False
        worker = self.worker
        if self.current and worker:
            await self.current.cancel()
            await worker
