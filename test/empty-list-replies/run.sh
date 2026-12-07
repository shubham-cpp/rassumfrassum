#!/bin/bash
# documentColor and colorPresentation reply [] when no server can
# answer: their results are arrays, never null
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --colors
