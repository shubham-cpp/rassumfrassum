#!/bin/bash
# s2 dies with a begun and a never-begun progress token: the begun one
# is ended with the token the client saw, the other dropped silently
# (SPEC-crash-isolation §2 #9).
set -e
cd "$(dirname "$0")"
. ../env.sh

SERVER=../progress-token-namespacing/server.py
"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" "$SERVER" --name s1 \
    -- "$PYTHON" "$SERVER" --name s2 --crash-on textDocument/didSave
