#!/bin/bash
# A hook exception on one client message doesn't end the session.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
"$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    -- "$PYTHON" ../silent-targets/server.py --name s1 2>"$dir/stderr" \
    || fail session
grep -q "ERROR: .*textDocument/didOpen" "$dir/stderr" || fail "no error for didOpen"
echo "client-malformed-params: ok"
