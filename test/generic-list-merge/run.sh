#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

"${PYTHON:-python}" ../yoyo.py ./client.py --rass-- \
    --logic-class list_logic.ListLogic \
    -- "${PYTHON:-python}" ./server.py --name s1 --symbol alpha \
    -- "${PYTHON:-python}" ./server.py --name s2 --symbol beta
