#!/bin/bash
# doc-filters: pure matcher/parser asserts (docfilter.py)
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" unit.py || exit 1
