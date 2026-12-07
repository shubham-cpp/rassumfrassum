#!/bin/bash
# A pull fanned out to two servers never leaks one server's resultId,
# and an 'unchanged' report keeps that server's diagnostics
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --flaky
