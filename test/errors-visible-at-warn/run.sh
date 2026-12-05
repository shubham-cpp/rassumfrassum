#!/bin/bash
# Errors reach stderr at --log-level warn
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
export PYTHONPATH="../../src${PYTHONPATH:+:$PYTHONPATH}"
PY="${PYTHON:-python}"

# (a) A server binary that does not exist
err=$("$PY" -m rassumfrassum --log-level warn -- does-not-exist-lsp </dev/null 2>&1 >/dev/null)
rc=$?
[ $rc = 1 ] || { echo "FAIL (a): rc=$rc, want 1"; exit 1; }
grep -q does-not-exist-lsp <<<"$err" ||
    { echo "FAIL (a): stderr does not name the binary: '$err'"; exit 1; }

# (b) needs the ./s1 shell wrapper
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping (b)" >&2
    exit 77
fi

# (b) The primary server crashes
err=$("$PY" ../yoyo.py --expect-rass-rc 1 ./client.py --rass-- --log-level warn \
    -- ./s1 -- "$PY" ./server.py --name s2 2>&1) ||
    { echo "FAIL (b): $err"; exit 1; }
grep -v '^\[' <<<"$err" | grep -q s1 ||
    { echo "FAIL (b): rass stderr does not name s1: '$err'"; exit 1; }
echo "errors-visible-at-warn: ok"
