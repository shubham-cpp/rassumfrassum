#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# s1: 1500ms delay (exceeds 1000ms timeout, diagnostics discarded)
# s2: immediate diagnostics

"$PYTHON" ../yoyo.py ./client.py --rass-- --drop-tardy \
    -- "$PYTHON" ./server.py --name s1 --delay-diagnostics 1500 \
    -- "$PYTHON" ./server.py --name s2
