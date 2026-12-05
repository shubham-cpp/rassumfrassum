#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

err=$(mktemp)
"${PYTHON:-python}" ../yoyo.py ./client.py --rass-- --quiet-server \
    -- "${PYTHON:-python}" ./server.py 2>"$err" || {
    cat "$err" >&2
    exit 1
}
if grep -q QUIETMARK "$err"; then
    echo "server stderr leaked through --quiet-server" >&2
    exit 1
fi
command -v gio >/dev/null && gio trash "$err" 2>/dev/null || true
