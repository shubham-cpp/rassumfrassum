#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# s1 (primary) is incremental, s2 (secondary) is full: rass must
# advertise Incremental and translate didChange for the full server
# (#55).  The third one poses as ruby-lsp, which rejects range-less
# changes, so rass must reopen the document instead.
"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --text-document-sync 2 \
    -- "$PYTHON" ./server.py --name s2 --text-document-sync 1 \
    -- "$PYTHON" ./server.py --name 'Ruby LSP' --text-document-sync 2
