#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

"${PYTHON:-python}" ../yoyo.py ./client.py --rass-- \
    -- "${PYTHON:-python}" ./server.py --name s1 \
    -- "${PYTHON:-python}" ./server.py --name s2
