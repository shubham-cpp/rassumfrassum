#!/bin/bash
# A cancelled request gets exactly one reply (U2)
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
if ! "$PYTHON" ../yoyo.py ./client.py "$dir" --rass-- \
    -- "$PYTHON" ./server.py --name s1 --command test.slow --record "$dir/s1.rec" \
    -- "$PYTHON" ./server.py --name s2 --delay 1000 --command test.never --record "$dir/s2.rec"
then
    echo "FAIL (outputs in $dir)"
    exit 1
fi
command -v gio >/dev/null && gio trash "$dir" 2>/dev/null
exit 0
