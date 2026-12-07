#!/bin/bash
# Unit checks of the protocol helpers (plain asserts).
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ./helpers.py
