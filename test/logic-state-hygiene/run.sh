#!/bin/bash
# Per-document state rass keeps for streamed diagnostics does not
# outlive what it is for.
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- --stream-diagnostics \
    --logic-class stats_logic.StatsLogic \
    -- "$PYTHON" ../crash-diagnostics-cleared/server.py --name s1 --diag a.py
echo "logic-state-hygiene: ok"
