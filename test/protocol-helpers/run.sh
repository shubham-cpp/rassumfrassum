#!/bin/bash
# Unit checks of the protocol helpers (plain asserts).
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

"$PYTHON" ./helpers.py
