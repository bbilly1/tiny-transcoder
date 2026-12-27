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


def test_clear_requires_explicit_scope(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from src import api

    engine = create_engine(f"sqlite:///{tmp_path}/queue.db")
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(api, "engine", engine)
    with Session(engine) as db:
        for state in (State.pending, State.completed):
            db.add(Task(path=f"{state}.mkv", size=1, duration=1, state=state))
        db.commit()

    app = FastAPI()
    app.include_router(api.router)
    with TestClient(app) as client:
        url = "/api/queue"
        for query in ("", "?filter=completed", "?state=unknown"):
            assert client.delete(url + query).status_code == 422
        assert len(client.get(url).json()["items"]) == 2
        assert client.delete(url + "?state=completed").status_code == 204
        assert [i["state"] for i in client.get(url).json()["items"]] == ["pending"]
        assert client.delete(url + "?state=all").status_code == 204
        assert client.get(url).json()["items"] == []
