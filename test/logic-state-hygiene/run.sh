#!/bin/bash
# State rass keeps for diagnostics does not outlive what it is for:
# a streamed URI its server cleared; a dead server's diagnostic data.
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- --stream-diagnostics \
    --logic-class stats_logic.StatsLogic \
    -- "$PYTHON" ../crash-diagnostics-cleared/server.py --name s1 --diag a.py
echo "logic-state-hygiene: close ok"

"$PYTHON" ../yoyo.py ./client_death.py --rass-- \
    --logic-class stats_logic.StatsLogic \
    -- "$PYTHON" ../crash-diagnostics-cleared/server.py --name s1 --diag a.py \
    -- "$PYTHON" ../crash-diagnostics-cleared/server.py --name s2 --diag a.py \
    --crash-on textDocument/didSave
echo "logic-state-hygiene: death ok"
