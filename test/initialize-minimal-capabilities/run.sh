#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ../toy.py --name s1
