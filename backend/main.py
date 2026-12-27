from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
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

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})

    class Assets(StaticFiles):
        async def get_response(self, path, scope):
            response = await super().get_response(path, scope)
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return response

    app.mount("/assets", Assets(directory=DIST / "assets"))
