#!/bin/bash
# Pure asserts over routing.py (SPEC-preset-routing, R13)
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" routing_helpers.py
