#!/bin/bash
# LSP methods without a hand-written row still reach only the servers
# that advertise their capability, and fan-outs merge (SPEC-RA §3).
set -e
cd "$(dirname "$0")"
. ../env.sh

# s1 advertises none of them but willRename; s2 all of them
"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --will-rename \
    -- "$PYTHON" ./server.py --name s2 --all
echo "lsp-methods-routing: ok"
