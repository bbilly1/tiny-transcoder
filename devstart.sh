#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
session=tiny-transcoder

if ! tmux has-session -t "=$session" 2>/dev/null; then
    default_options='{}'
    mkdir -p .dev/{media,cache,data}
    tmux new-session -d -s "$session" -n dev -c "$PWD" \
        -e "TT_APP=${TT_APP:-$PWD/.dev/data}" \
        -e "TT_CACHE=${TT_CACHE:-$PWD/.dev/cache}" \
        -e "TT_MEDIA=${TT_MEDIA:-$PWD/.dev/media}" \
        -e "TT_FFMPEG=${TT_FFMPEG:-$default_options}" \
        -e "TT_HWACCEL=${TT_HWACCEL:-}" \
        -e "TT_PORT=${TT_PORT:-8000}" \
        '. .venv/bin/activate && cd backend && alembic upgrade head && exec uvicorn main:app --reload --port "$TT_PORT"'
    tmux split-window -h -t "$session:dev" -c "$PWD/frontend" 'exec npm run dev'
fi

if [[ -n ${TMUX:-} ]]; then
    exec tmux switch-client -t "$session"
fi
exec tmux attach-session -t "$session"
