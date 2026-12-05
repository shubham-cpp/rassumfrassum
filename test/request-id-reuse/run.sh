#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --has-definition --as-link \
    -- "$PYTHON" ./server.py --name s2 --has-definition --in-dict
