#!/bin/bash
cd "$(dirname "$0")"
. ../env.sh
PY="$PYTHON"
"$PY" ../yoyo.py ./client.py --rass-- -- "$PY" ./server.py
