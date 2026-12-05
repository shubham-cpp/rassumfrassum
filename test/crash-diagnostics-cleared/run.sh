#!/bin/bash
# s2 dies: its diagnostics leave every document; a document only it
# flagged gets [] (SPEC-crash-isolation §2 #10, #11).
set -e
cd "$(dirname "$0")"
. ../env.sh

WITHIN_MS=$(scaled_ms 500) "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --diag a.py --diag c.py --diag raw-d.py \
    --diag raw-e.py --diag raw-f.py \
    -- "$PYTHON" ./server.py --name s2 --diag a.py --diag b.py --diag raw-c.py --diag raw-d.py \
    --diag raw-e.py --diag raw-f.py \
    --quiet-on c.py --crash-on textDocument/didSave
