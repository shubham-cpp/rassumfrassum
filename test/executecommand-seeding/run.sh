#!/bin/bash
# executeCommand map (SPEC-RA §9): seeded by rank whatever order the
# initialize replies come in; advertised list deduped; a command a
# resolved item carries goes to its emitter.
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --initialize-delay 300 \
    -- "$PYTHON" ./server.py --name s2
