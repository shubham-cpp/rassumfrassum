#!/bin/bash
set -e
set -o pipefail
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --version 1.0.0 \
    -- "$PYTHON" ./server.py --name s2 --version 2.0.0
