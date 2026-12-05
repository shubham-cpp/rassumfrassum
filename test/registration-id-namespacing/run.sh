#!/bin/bash
# Registration ids are namespaced per server (SPEC-core-protocol §4.1)
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)

if ! "$PYTHON" ../yoyo.py ./client.py "$dir" --rass-- \
    -- "$PYTHON" ./server.py --name s1 --record "$dir/s1.rec" \
    -- "$PYTHON" ./server.py --name s2 --record "$dir/s2.rec" \
    2>"$dir/stderr"; then
    tail -c 3000 "$dir/stderr"
    echo "FAIL (outputs in $dir)"
    exit 1
fi
echo "registration-id-namespacing: ok"
