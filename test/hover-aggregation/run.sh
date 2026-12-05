#!/bin/bash
# Hover goes to every server with hoverProvider and is merged into one
# MarkupContent in rank order (SPEC-RA §3 hover row).
set -e
cd "$(dirname "$0")"
. ../env.sh

for format in markdown plaintext; do
    FORMAT=$format DELAY_MS=$(scaled_ms 200) \
        "$PYTHON" ../yoyo.py ./client.py --rass-- \
        -- "$PYTHON" ./server.py --name s1 \
        -- "$PYTHON" ./server.py --name s2
done
echo "hover-aggregation: ok"
