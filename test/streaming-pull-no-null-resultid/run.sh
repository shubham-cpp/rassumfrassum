#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- --stream-diagnostics \
    -- "$PYTHON" ./server.py --name s1
