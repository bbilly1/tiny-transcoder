import asyncio
import logging
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, col, select

from .database import State, Task, engine, now
from .media import cleanup, work_dirs
from .transcode import Transcode


def recover() -> None:
    with Session(engine) as db:
        for item in db.exec(select(Task).where(Task.state == State.transcoding)):
            if item.started:
                for folder in work_dirs(item):
                    cleanup(folder)
            item.state = State.failed
            item.error = "Interrupted. Check the source and output before retrying."
            item.finished = now()
        db.commit()


def claim(item_id: int | None) -> Transcode | None:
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
        return Transcode(item)


async def process_item(job: Transcode) -> None:
    item = job.item
    dest = str(Path(item.path).with_suffix(".mkv"))
    try:
        if item.path != dest:
            with Session(engine) as db:
                if db.exec(select(Task).where(Task.path == dest)).first():
                    raise ValueError("Output already in queue")
        item.output_size = await job.run()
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
        recover()
        self.current = claim(item_id)
        if not self.current:
            return False
        self.continuous = item_id is None
        self.worker = asyncio.create_task(self.run())
        return True

    async def run(self) -> None:
        try:
            while self.current:
                await process_item(self.current)
                self.current = claim(None) if self.continuous else None
        except Exception:
            logging.exception("Queue worker stopped unexpectedly")
            try:
                recover()
            except SQLAlchemyError:
                logging.exception("Queue recovery failed. Will retry on next start.")
        finally:
            self.continuous = False
            self.current = None
            self.worker = None

    async def stop(self) -> None:
        self.continuous = False
        worker = self.worker
        if self.current and worker:
            await self.current.cancel()
            await worker
