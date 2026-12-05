#!/bin/bash
# Invalid client messages are answered -32600, and the session goes on.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }
"$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    -- "$PYTHON" ../silent-targets/server.py --name s1 2>"$dir/stderr" \
    || fail session
grep -q "WARN: .*id.*null" "$dir/stderr" || fail "no warn for the id-null response"
echo "client-parse-error: ok"
