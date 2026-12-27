import asyncio

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

from src import queue
from src.database import State, Task
from src.transcode import Transcode


def test_runner_is_exclusive_and_stops_before_next_item(monkeypatch):
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(queue, "engine", engine)
    with Session(engine) as db:
        for path in ["first.mkv", "second.mkv"]:
            db.add(Task(path=path, size=1, duration=1))
        db.commit()

    async def wait_for_stop(self, path):
        await self.cancelled.wait()
        raise InterruptedError("Cancelled")

    monkeypatch.setattr(Transcode, "run", wait_for_stop)

    async def run():
        runner = queue.Runner()
        runner.start()
        with pytest.raises(ValueError, match="already running"):
            runner.start(2)
        await runner.stop()
        assert runner.current is None

    asyncio.run(run())
    with Session(engine) as db:
        assert list(db.exec(select(Task.state))) == [State.failed, State.pending]
