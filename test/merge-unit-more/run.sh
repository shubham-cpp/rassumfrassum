#!/bin/bash
# More pure asserts over strategy.py, merge.py and stash.py
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" check.py
