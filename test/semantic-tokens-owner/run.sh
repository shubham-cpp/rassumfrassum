#!/bin/bash
# Semantic tokens have one owner, fixed at initialize: the legend and
# every token request are its alone, with no fall-through.
set -e
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)

# The owner answers initialize last: still the owner
MODE=slow "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --tokens \
    --initialize-delay "$(scaled_ms 500)" \
    -- "$PYTHON" ./server.py --name s2 --tokens

# The primary has no tokens: s2 owns them
MODE=nocap "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --tokens

# admits refuses the owner for b.py: null, and s2 never asked
MODE=admits "$PYTHON" ../yoyo.py ./client.py --rass-- \
    --logic-class no_s1_for_b.NoS1ForB \
    -- "$PYTHON" ./server.py --name s1 --tokens \
    -- "$PYTHON" ./server.py --name s2 --tokens --record "$dir/s2"
if grep -q '"method": "textDocument/semanticTokens' "$dir/s2"; then
    echo "FAIL: s2 got a semantic tokens request"
    exit 1
fi
echo "semantic-tokens-owner: ok"
