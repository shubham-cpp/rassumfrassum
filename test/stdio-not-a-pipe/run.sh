#!/bin/bash
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" ./check.py || { echo "FAIL: stdio-not-a-pipe"; exit 1; }
echo "stdio-not-a-pipe: ok"
