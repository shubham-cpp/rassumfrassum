#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

if ! command -v ruff >/dev/null 2>&1; then
    echo "ruff not found, skipping test" >&2
    exit 77
fi

"$PYTHON" ../yoyo.py ./client.py --rass-- -- ruff server
