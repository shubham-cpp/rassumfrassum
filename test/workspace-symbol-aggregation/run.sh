#!/bin/bash
# workspace/symbol fans out: rank order, deduped, mixed shapes; resolve
# reaches the symbol's origin with no document open (SPEC-RA §3, §7).
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --delay 0.3 \
    -- "$PYTHON" ./server.py --name s2
