#!/bin/bash
# rass keeps a document's text mirror only when one of its servers
# needs it (full sync, or ranged-only).
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2
"$PYTHON" ../yoyo.py ./client.py --full --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --text-document-sync 1 \
    2>&1 | tee /dev/stderr | grep -qF \
    'Malformed content changes for file:///tmp/dcmu/a.py; dropping didChange'
echo "didchange-mirror-unneeded: ok"
