import asyncio
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, select

from .database import State, Task, engine
from .media import inspect_media
from .queue import Runner
from .transcode import Progress

router = APIRouter(prefix="/api")
runner = Runner()
import_lock = asyncio.Lock()
DISPLAY_ORDER = (
    State.transcoding,
    State.pending,
    State.paused,
    State.failed,
    State.completed,
)


class Add(BaseModel):
    path: str = Field(min_length=1)


class Action(BaseModel):
    action: Literal["pause", "resume", "run"]


class QueueView(BaseModel):
    items: list[Task]
    progress: Progress | None
    continuous: bool


@router.get("/queue")
async def snapshot() -> QueueView:
    with Session(engine) as db:
        items = db.exec(select(Task).order_by(col(Task.id))).all()
        return QueueView(
            items=sorted(items, key=lambda item: DISPLAY_ORDER.index(item.state)),
            progress=runner.current.progress if runner.current else None,
            continuous=runner.continuous,
        )


@router.post("/queue", status_code=201)
async def add(body: Add) -> dict[str, int]:
    try:
        async with import_lock:
            items = await inspect_media(body.path)
            with Session(engine) as db:
                db.add_all(items)
                db.commit()
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(409, "File already in queue") from exc
    return {"added": len(items)}


def start(item_id: int | None = None) -> None:
    try:
        if not runner.start(item_id):
            raise HTTPException(409, "No runnable item")
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/queue/start", status_code=202)
async def run_queue() -> None:
    async with runner.lock:
        start()


@router.post("/queue/pause", status_code=204)
async def pause_queue() -> None:
    """Finish the current transcode without claiming another item."""
    async with runner.lock:
        runner.continuous = False


@router.post("/queue/{item_id}", status_code=204)
async def interact(item_id: int, body: Action) -> None:
    async with runner.lock:
        if body.action == "run":
            start(item_id)
            return
        with Session(engine) as db:
            item = db.get(Task, item_id)
            if not item:
                raise HTTPException(404, "Item not found")
            if body.action == "pause" and item.state == State.pending:
                item.state = State.paused
            elif body.action == "resume" and item.state == State.paused:
                item.state = State.pending
            else:
                raise HTTPException(409, "Cannot change this item's state")
            db.commit()


@router.delete("/queue/{item_id}", status_code=204)
async def delete_item(item_id: int) -> None:
    async with runner.lock:
        with Session(engine) as db:
            item = db.get(Task, item_id)
            if not item:
                raise HTTPException(404, "Item not found")
            active = (
                runner.current is not None and runner.current.progress.id == item_id
            )
            resume = active and runner.continuous
        if active:
            await runner.stop()
        with Session(engine) as db:
            db.delete(item)
            db.commit()
        if resume:
            runner.start()


@router.delete("/queue", status_code=204)
async def clear(
    state: Literal["pending", "paused", "completed", "failed", "all"],
) -> None:
    if import_lock.locked():
        raise HTTPException(409, "Wait for the current import or clear to finish")
    async with import_lock, runner.lock:
        query = delete(Task)
        if state == "all":
            await runner.stop()
        else:
            query = query.where(col(Task.state) == state)
        with Session(engine) as db:
            db.exec(query)
            db.commit()
