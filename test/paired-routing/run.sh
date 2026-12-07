#!/bin/bash
# Single-server methods reach the first server that can answer them,
# and their follow-ups (PAIR) the same server.
set -e
cd "$(dirname "$0")"
. ../env.sh

# s2 alone has rename+prepare, willSaveWaitUntil, ranges formatting
# and code lens
MODE=owner "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --rename --prepare --will-save \
    --ranges --code-lens

# s2 has rename without prepareProvider: none advertised, none routed
MODE=noprepare "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --rename

# Both can; admits refuses s1 for b.py: both requests on b.py go to s2
MODE=admits "$PYTHON" ../yoyo.py ./client.py --rass-- \
    --logic-class no_s1_for_b.NoS1ForB \
    -- "$PYTHON" ./server.py --name s1 --rename --prepare \
    -- "$PYTHON" ./server.py --name s2 --rename --prepare
