#!/bin/bash
# A client id "rass0" never collides with rass's own ids (§4.4)
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)

if ! "$PYTHON" ../yoyo.py ./client.py --rass-- --stream-diagnostics \
    -- "$PYTHON" ./server.py 2>"$dir/stderr"; then
    tail -c 3000 "$dir/stderr"
    echo "FAIL (outputs in $dir)"
    exit 1
fi
echo "client-string-id-rass0: ok"
