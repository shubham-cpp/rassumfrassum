#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

err=$(mktemp)
"$PYTHON" ../yoyo.py ../session.py --rass-- --quiet-server \
    -- "$PYTHON" ./server.py 2>"$err" || {
    cat "$err" >&2
    exit 1
}
if grep -q QUIETMARK "$err"; then
    echo "server stderr leaked through --quiet-server" >&2
    exit 1
fi
cleanup "$err"
