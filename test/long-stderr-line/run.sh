#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

err=$(mktemp)
timeout "$(scaled_ms 20000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- --max-log-length 0 \
    -- "$PYTHON" ./server.py 2>"$err" || {
    tail -c 2000 "$err" >&2
    exit 1
}
fail=0
grep -q '^\[server\] AFTERMARK$\|\] AFTERMARK$' "$err" || {
    echo "marker after the long line was not forwarded" >&2
    fail=1
}
grep -q 'Error reading stderr' "$err" && {
    echo "stderr forwarding failed" >&2
    fail=1
}
# With --max-log-length 0 the long line is forwarded in full, in pieces
n=$(grep -o 'y' "$err" | wc -l)
[ "$n" -ge $((200 * 1024)) ] || {
    echo "long line lost: $n of $((200 * 1024)) bytes forwarded" >&2
    fail=1
}
[ $fail = 0 ] && command -v gio >/dev/null && gio trash "$err" 2>/dev/null || true
exit $fail
