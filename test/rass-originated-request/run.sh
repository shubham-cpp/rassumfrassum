#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# Add current test directory to PYTHONPATH
# so rass can import the custom_logic module
export PYTHONPATH="$(pwd):${PYTHONPATH}"

"$PYTHON" ../yoyo.py ./client.py --rass-- --logic-class custom_logic.CustomLogic \
    -- "$PYTHON" ./server.py
