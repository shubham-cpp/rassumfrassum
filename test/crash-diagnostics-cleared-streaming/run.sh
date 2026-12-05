#!/bin/bash
# --stream-diagnostics: s2 dies; every URI it streamed gets an empty
# $/streamDiagnostics under its token (SPEC-crash-isolation §2 #12).
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- --stream-diagnostics \
    -- "$PYTHON" ../crash-diagnostics-cleared/server.py --name s1 --diag a.py \
    -- "$PYTHON" ../crash-diagnostics-cleared/server.py --name s2 --diag a.py --diag b.py \
    --diag raw-c.py --pull d.py --quiet-on d.py --crash-on textDocument/didSave
