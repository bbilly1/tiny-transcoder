#!/bin/sh
set -eu

alembic upgrade head
export UVICORN_PORT="${TT_PORT:-8000}"
exec "$@"
