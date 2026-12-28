from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from src.api import router, runner
from src.config import CACHE
from src.queue import recover

DIST = Path(__file__).parent / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    CACHE.mkdir(parents=True, exist_ok=True)
    recover()
    try:
        yield
    finally:
        await runner.stop()


app = FastAPI(title="Tiny Transcoder", lifespan=lifespan)
app.include_router(router)


if DIST.is_dir():

    class Frontend(StaticFiles):
        async def get_response(self, path, scope):
            response = await super().get_response(path, scope)
            response.headers["Cache-Control"] = (
                "public, max-age=31536000, immutable"
                if path.startswith("assets/")
                else "no-cache"
            )
            return response

    app.mount("/", Frontend(directory=DIST, html=True))
