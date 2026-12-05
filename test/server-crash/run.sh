#!/bin/bash
# s2 crashes after initialized: rass serves on with s1 and exits 0
# after shutdown/exit (SPEC-crash-isolation §6).
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- ./toys.py
