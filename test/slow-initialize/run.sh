#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# S1 (primary) responds immediately
# S2 (secondary) delays initialize response by 4000ms, beyond the usual
# 3000ms aggregation timeout but within the initialize timeout, and is
# the only definition provider

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --initialize-delay 4000 --definition
