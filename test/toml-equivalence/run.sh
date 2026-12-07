#!/bin/bash
# x.toml and x.py with the same content give equal Presets (TP-6)
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" check.py pairs
