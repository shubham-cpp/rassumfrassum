#!/bin/bash
# Real Ruff offers its F401 fix when the codeAction context echoes the
# diagnostic as Kate does: no data, code as a string (SPEC-RA §8).
set -e
cd "$(dirname "$0")"
. ../env.sh

need ruff

"$PYTHON" ../yoyo.py ./client.py --rass-- -- ruff server
