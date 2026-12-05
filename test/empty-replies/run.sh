#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# No capable server: s1 advertises hover only
MODE=none "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1

# Every capable server answers empty
MODE=empty "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --caps \
    -- "$PYTHON" ./server.py --name s2 --caps
