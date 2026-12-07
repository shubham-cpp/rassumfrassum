#!/bin/bash
# Pure asserts: missing_caps for routes keyed by a derived method
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" check.py
