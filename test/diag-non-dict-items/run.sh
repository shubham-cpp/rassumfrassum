#!/bin/bash
# A server's diagnostic list with a non-object in it doesn't crash rass.
set -e
cd "$(dirname "$0")"
. ../env.sh

for mode in "" --stream; do
    "$PYTHON" ../yoyo.py ./client.py $mode --rass-- \
        ${mode:+--stream-diagnostics} \
        -- "$PYTHON" ./server.py --name s1
done
echo "diag-non-dict-items: ok"
