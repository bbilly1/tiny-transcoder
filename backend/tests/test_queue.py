import asyncio

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

from src import api, config, queue
from src.database import State, Task
from src.media import work_dirs
from src.transcode import Transcode


@pytest.fixture
def queued_pair(tmp_path, monkeypatch):
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(queue, "engine", engine)
    monkeypatch.setattr(config, "CACHE", tmp_path)
    monkeypatch.setattr(config, "MEDIA", tmp_path)
    with Session(engine) as db:
        for name in ["first.mkv", "second.mkv"]:
            db.add(Task(path=str(tmp_path / name), size=1, mtime_ns=1, duration=1))
        db.commit()
    return engine


def test_runner_is_exclusive_and_stops_before_next_item(queued_pair, monkeypatch):
    async def wait_for_stop(self):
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
    with Session(queued_pair) as db:
        assert list(db.exec(select(Task.state))) == [State.failed, State.pending]


def test_pause_finishes_current_and_leaves_next_pending(queued_pair, monkeypatch):
    async def encode(self):
        assert not self.cancelled.is_set()
        return 1

    monkeypatch.setattr(Transcode, "run", encode)
    monkeypatch.setattr(api, "engine", queued_pair)
    monkeypatch.setattr(api, "runner", queue.Runner())

    async def run():
        await api.run_queue()
        assert (await api.snapshot()).continuous
        await api.pause_queue()
        view = await api.snapshot()
        assert view.progress and view.progress.id == 1
        assert not view.continuous
        assert api.runner.worker
        await api.runner.worker

    asyncio.run(run())
    with Session(queued_pair) as db:
        assert list(db.exec(select(Task.state))) == [State.completed, State.pending]


def test_failed_completion_write_stops_queue_and_allows_restart(
    queued_pair, monkeypatch
):
    with queued_pair.begin() as db:
        db.exec_driver_sql("""
            CREATE TRIGGER fail_result BEFORE UPDATE ON tasks
            WHEN NEW.id = 1 AND NEW.state = 'completed'
            BEGIN SELECT RAISE(ABORT, 'Cannot save result'); END
        """)

    async def encode(self):
        return 1

    monkeypatch.setattr(Transcode, "run", encode)

    async def run():
        runner = queue.Runner()
        for item_id in (1, 2):
            assert runner.start()
            assert runner.current and runner.current.progress.id == item_id
            assert runner.worker
            await runner.worker
            assert runner.current is None
            with Session(queued_pair) as db:
                assert db.get(Task, 1).state == State.failed
                assert db.get(Task, 2).state == (
                    State.pending if item_id == 1 else State.completed
                )

    asyncio.run(run())


def test_clear_requires_explicit_scope(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    engine = create_engine(f"sqlite:///{tmp_path}/queue.db")
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(api, "engine", engine)
    with Session(engine) as db:
        for state in (State.pending, State.completed):
            db.add(
                Task(path=f"{state}.mkv", size=1, mtime_ns=1, duration=1, state=state)
            )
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


def test_restart_cleans_only_the_interrupted_jobs_files(tmp_path, monkeypatch):
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(queue, "engine", engine)
    monkeypatch.setattr(config, "CACHE", tmp_path)
    monkeypatch.setattr(config, "MEDIA", tmp_path)
    source = tmp_path / "clip.mkv"
    source.write_bytes(b"original")
    with Session(engine) as db:
        db.add(Task(path=str(source), mtime_ns=1, size=8, duration=1))
        db.commit()
    job = queue.claim(None)
    assert job
    cache, staging = work_dirs(job.item)
    for folder in (cache, staging):
        folder.mkdir()
        (folder / "output.mkv").write_bytes(b"partial")
    unrelated = tmp_path / ".tiny-transcoder-other-cache"
    unrelated.mkdir()
    (unrelated / "output.mkv").write_bytes(b"other")

    queue.recover()

    assert not cache.exists() and not staging.exists()
    assert source.read_bytes() == b"original"
    assert (unrelated / "output.mkv").read_bytes() == b"other"
    with Session(engine) as db:
        assert db.exec(select(Task.state)).one() == State.failed
