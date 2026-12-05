#!/bin/bash
# Every way an aggregated request ends (complete, timeout, early
# dispatch, shortened wait, cancel) drops its aggregation state.
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    --logic-class hygiene_logic.HygieneLogic \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2
echo "aggregation-hygiene: ok"
