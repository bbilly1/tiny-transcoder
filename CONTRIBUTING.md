# Contributing to Tiny Transcoder

## Local setup

Install Python 3.14 with pip 25.1 or newer, Node.js 24 with npm, FFmpeg (including FFprobe), Bash and tmux. From the repository root run

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --group backend/pyproject.toml:runtime --group backend/pyproject.toml:dev
npm ci --prefix frontend
./devstart.sh
```

The script starts a `tiny-transcoder` tmux session with two panes. Run it again to reattach. Detach with `Ctrl-b d` or stop both servers with `tmux kill-session -t tiny-transcoder`.

- Uvicorn runs FastAPI with reload on [port 8000](http://127.0.0.1:8000/docs) by default. The backend pane applies migrations first.
- Open [Vite on port 5173](http://localhost:5173) for React hot reload. Vite proxies `/api` to the backend using `TT_PORT`.

Use **disposable copies** in `.dev/media/`. Successful jobs replace the source files here too. The other local defaults are `.dev/data/` and `.dev/cache/`. Set any [configuration variables](README.md#configuration) before creating the session. Use absolute paths for overrides.

## Design

One Uvicorn worker owns one async queue runner. SQLite stores tasks and their outcomes. Live progress and the FFmpeg process handle belong to the runner. Starting more workers would allow concurrent transcodes against the same queue.

To make a schema change, edit `backend/src/database.py`, then run these commands with the virtual environment active. Review the generated migration before applying it.

```bash
cd backend
export TT_APP="$PWD/../.dev/data"
alembic upgrade head
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

## Checks

Run `./check.sh` from the root or `./check.sh --fix` to apply automatic fixes first. The script runs Ruff, ty, a fresh Alembic upgrade and schema comparison, pytest, ESLint, Prettier, TypeScript, the Vite production build and codespell. Focus tests on tricky behaviour such as replacement, cancellation and queue coordination.

To test the production image locally, run the following from the repository root with disposable media in `.dev/media`.

```bash
mkdir -p .dev/media
docker build -t tiny-transcoder:local .
docker run --rm -p 127.0.0.1:8080:8000 \
  -v "$PWD/.dev/media:/media" \
  -e TT_FFMPEG='{"c:v":"libx264","crf":23}' tiny-transcoder:local
```

Open [localhost:8080](http://localhost:8080). Docker builds the frontend with Vite and copies only the compiled files into the Python image. The entrypoint runs migrations under tini before starting Uvicorn.

## Releases

GitHub Actions runs the same checks and builds the container on pull requests. A push to `master` publishes `ghcr.io/bbilly1/tiny-transcoder:unstable`. To release, publish a GitHub release for a Docker-compatible version tag such as `v0.2.0`. Release builds publish the exact tag and `unstable` for Linux AMD64 and ARM64. Only stable releases also update `latest`. Publishing runs queue up so they cannot write shared tags concurrently. The footer displays the release tag or the short commit ID for unstable builds. Pushing a tag alone does not publish an image.
