#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# No capable server: s1 advertises nothing, not even hover
MODE=none "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --no-hover

# Every capable server answers empty
MODE=empty "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --caps \
    -- "$PYTHON" ./server.py --name s2 --caps
