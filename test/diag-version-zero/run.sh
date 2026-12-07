#!/bin/bash
# Diagnostics published for version 0 of a document now at version 1
# are stale and dropped (0 is a version, not "no version")
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1
