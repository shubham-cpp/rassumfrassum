#!/bin/bash
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"
"$PY" ../yoyo.py ./client.py --rass-- -- "$PY" ./server.py
