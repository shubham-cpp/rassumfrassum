#!/bin/bash
# Unit tests for rass check's pure helpers
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" unit.py
