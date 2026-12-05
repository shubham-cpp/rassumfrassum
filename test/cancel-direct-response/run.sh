#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

err=$(mktemp)
"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py 2>"$err" || {
    cat "$err" >&2
    exit 1
}
if grep -q 'Traceback\|TypeError\|exception was never retrieved' "$err"; then
    cat "$err" >&2
    echo "rass raised while handling the cancelled DirectResponse" >&2
    exit 1
fi
command -v gio >/dev/null && gio trash "$err" 2>/dev/null || true
