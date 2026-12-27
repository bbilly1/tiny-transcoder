#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$PWD/.venv/bin:$PATH"

case "${1:-}" in
    --fix)
        (cd backend && ruff check --fix . && ruff format .)
        (cd frontend && npm run lint -- --fix && npm run format)
        ;;
    "") ;;
    *) echo "Usage: $0 [--fix]" >&2; exit 2 ;;
esac

(
    cd backend
    ruff check .
    ruff format --check .
    ty check
    export TT_APP
    TT_APP=$(mktemp -d)
    trap 'rm -rf -- "$TT_APP"' EXIT
    alembic upgrade head
    alembic check
    pytest -q
)
(
    cd frontend
    npm run lint
    npm run format:check
    npm run typecheck
    npm run build
)
codespell --skip='*/node_modules,*/dist,*/font,*/package-lock.json,*.svg' \
    backend frontend *.sh Dockerfile README.md CONTRIBUTING.md .github
