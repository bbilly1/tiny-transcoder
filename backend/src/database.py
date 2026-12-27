from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import URL
from sqlmodel import Field, SQLModel, create_engine

from .config import DATA

engine = create_engine(URL.create("sqlite", database=str(DATA / "tiny-transcoder.db")))


def now() -> datetime:
    return datetime.now(UTC)


class State(StrEnum):
    pending = "pending"
    paused = "paused"
    transcoding = "transcoding"
    completed = "completed"
    failed = "failed"


class Task(SQLModel, table=True):
    __tablename__ = "tasks"
    __table_args__ = {"sqlite_autoincrement": True}

    id: int | None = Field(default=None, primary_key=True)
    path: str = Field(unique=True)
    size: int
    mtime_ns: int | None = Field(default=None, exclude=True)
    duration: float
    state: State = State.pending
    added: datetime = Field(default_factory=now)
    started: datetime | None = None
    finished: datetime | None = None
    output_size: int | None = None
    error: str | None = None
