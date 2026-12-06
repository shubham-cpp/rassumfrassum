#!/bin/bash
# Completion from two servers: one CompletionList, isIncomplete OR'd,
# items by rank, each list's itemDefaults materialised into its own
# items, others' allCommitCharacters copied into their items (SPEC-RA
# §3 completion row, §5 per-field, §6.1).
set -e
cd "$(dirname "$0")"
. ../env.sh

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2
# [emacs] One responder, a client that takes itemDefaults
MODE=single "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --own
echo "completion-merge-fixes: ok"
