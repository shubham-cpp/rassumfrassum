#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

need ty ruff

"$PYTHON" ../yoyo.py ./client.py --rass-- -- ty server -- ruff server
