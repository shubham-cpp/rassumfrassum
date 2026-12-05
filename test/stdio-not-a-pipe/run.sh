#!/bin/bash
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
"${PYTHON:-python}" ./check.py || { echo "FAIL: stdio-not-a-pipe"; exit 1; }
echo "stdio-not-a-pipe: ok"
