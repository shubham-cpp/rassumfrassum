#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# s1 (primary) does NOT have codeActionProvider
# s2 (secondary) has codeActionProvider
# s3 (tertiary) has codeActionProvider
# Expected: codeAction request goes to s2 and s3, responses aggregated

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --has-code-actions \
    -- "$PYTHON" ./server.py --name s3 --has-code-actions
