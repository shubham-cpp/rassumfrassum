#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# s1: immediate diagnostics
# s2: 500ms delay (well within 1000ms timeout)

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ../drop-tardy-notification/server.py --name s1 \
    -- "$PYTHON" ../drop-tardy-notification/server.py --name s2 --delay-diagnostics 500
