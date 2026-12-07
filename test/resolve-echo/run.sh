#!/bin/bash
# codeLens/resolve and documentLink/resolve reach only a server that
# can resolve; with none, or an empty answer, the item comes back as
# sent
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --resolve
