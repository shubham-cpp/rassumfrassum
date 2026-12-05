#!/bin/bash
# Real Ruff offers its F401 fix when the codeAction context echoes the
# diagnostic as Kate does: no data, code as a string (SPEC-RA §8).
set -e
cd "$(dirname "$0")"

if ! command -v ruff >/dev/null 2>&1; then
    echo "ruff not found, skipping test" >&2
    exit 77
fi

python ../yoyo.py ./client.py --rass-- -- ruff server
