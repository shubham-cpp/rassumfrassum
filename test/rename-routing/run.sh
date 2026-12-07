#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# s1 (primary) does NOT have renameProvider
# s2 (secondary) has renameProvider
# s3 (tertiary) has renameProvider
# Expected: rename request goes ONLY to s2 (first with capability), NOT to s3

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --has-rename \
    -- "$PYTHON" ./server.py --name s3 --has-rename
