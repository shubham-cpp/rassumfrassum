#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
