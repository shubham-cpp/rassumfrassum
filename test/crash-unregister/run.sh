#!/bin/bash
# s2 registered watchers and dies: rass unregisters them with the id
# the client saw, only for a client that advertised watcher
# dynamicRegistration (run 1), never for Kate (run 2)
# (SPEC-crash-isolation §2 #8).
set -e
cd "$(dirname "$0")"
. ../env.sh

SERVER=../registration-id-namespacing/server.py
for dynamic in 1 0; do
    DYNAMIC=$dynamic "$PYTHON" ../yoyo.py ./client.py --rass-- \
        -- "$PYTHON" "$SERVER" --name s1 \
        -- "$PYTHON" "$SERVER" --name s2 --crash-on textDocument/didSave
done
