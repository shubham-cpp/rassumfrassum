#!/bin/bash
# The coloured human report paints the status word, and only it, by
# status: an ok server without serverInfo is green, and the comma
# before its timings stays plain
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" colour.py
