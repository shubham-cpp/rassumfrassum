#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ./check.py
