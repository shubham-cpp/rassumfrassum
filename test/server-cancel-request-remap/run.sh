#!/bin/bash
# A server's $/cancelRequest is remapped to the id the client saw.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
"$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 2>"$dir/stderr" \
    || { tail -c 3000 "$dir/stderr"; echo "FAIL (outputs in $dir)"; exit 1; }
echo "server-cancel-request-remap: ok"
