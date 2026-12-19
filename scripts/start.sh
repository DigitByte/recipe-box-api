#!/usr/bin/env bash
# Run all three services in one Render instance. Only the gateway is public.
set -eu
PORT="${PORT:-5000}"
: "${JWT_SECRET:?Set JWT_SECRET}"
: "${INTERNAL_SERVICE_TOKEN:?Set INTERNAL_SERVICE_TOKEN}"
# SQLite IDs can be reused after the demo disk resets. Expire earlier sessions.
session="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export JWT_SECRET="$JWT_SECRET.$session"

python -m services.migrate

pids=()
cleanup() {
    if [ "${#pids[@]}" -gt 0 ]; then
        kill "${pids[@]}" 2>/dev/null || true
        wait || true
    fi
}
trap cleanup EXIT
trap 'exit 0' TERM INT
gunicorn --no-control-socket --bind 127.0.0.1:5001 services.users_service:app &
pids+=("$!")
gunicorn --no-control-socket --bind 127.0.0.1:5002 services.recipes_service:app &
pids+=("$!")
gunicorn --no-control-socket --bind "0.0.0.0:${PORT}" gateway.app:app &
pids+=("$!")

# Exit when any server stops, including on Bash versions without wait -n.
while true; do
    for pid in "${pids[@]}"; do
        kill -0 "$pid" 2>/dev/null || exit 1
    done
    sleep 1
done
