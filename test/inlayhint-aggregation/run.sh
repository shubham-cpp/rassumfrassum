#!/bin/bash
# inlayHint fans out: concatenated, deduped, sorted by position; resolve
# reaches the hint's origin (SPEC-RA §3, §7).
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --no-resolve
