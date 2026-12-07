#!/bin/bash
set -e
cd $(dirname "$0")

# Each server asks the client for workspace/configuration after
# initialized, and notifies custom/requestResponseOk on the right answer
toy=(--request-after-init workspace/configuration '{"items": [{"section": "python"}]}'
     --expect-response '[{"pythonPath": "/usr/bin/python3"}]')
python ../yoyo.py ./client.py --rass-- \
    -- python ./server.py --name s1 "${toy[@]}" \
    -- python ./server.py --name s2 "${toy[@]}"
