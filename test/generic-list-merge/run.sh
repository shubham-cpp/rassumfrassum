#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    --logic-class list_logic.ListLogic \
    -- "$PYTHON" ./server.py --name s1 --symbol alpha \
    -- "$PYTHON" ./server.py --name s2 --symbol beta
