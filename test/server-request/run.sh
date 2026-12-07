#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# Each server asks the client for workspace/configuration after
# initialized, and notifies custom/requestResponseOk on the right answer
toy=(--request-after-init workspace/configuration '{"items": [{"section": "python"}]}'
     --expect-response '[{"pythonPath": "/usr/bin/python3"}]')
"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 "${toy[@]}" \
    -- "$PYTHON" ./server.py --name s2 "${toy[@]}"
