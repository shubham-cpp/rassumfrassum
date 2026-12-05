#!/bin/bash
# completionItem/resolve reaches the item's origin through a
# {"$rass": n} token (SPEC-RA §7).
set -e
cd "$(dirname "$0")"
. ../env.sh

# Both servers resolve: misses are echoed
MODE=both "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2

# s2 cannot resolve: its items are echoed, misses go to s1
MODE=one "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --no-resolve
