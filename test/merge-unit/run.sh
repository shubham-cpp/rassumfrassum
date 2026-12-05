#!/bin/bash
# Pure asserts over strategy.py, merge.py and stash.py (no processes)
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" check.py
