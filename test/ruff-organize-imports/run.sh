#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

need ruff

"$PYTHON" ../yoyo.py ./client.py --rass-- -- ruff server
