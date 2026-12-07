#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# s1: immediate diagnostics
# s2: 500ms delay (well within 1000ms timeout)

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --delay-diagnostics 500
