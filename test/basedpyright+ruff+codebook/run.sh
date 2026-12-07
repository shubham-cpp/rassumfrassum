#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

need basedpyright-langserver ruff codebook-lsp

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- basedpyright-langserver --stdio \
    -- ruff server \
    -- codebook-lsp serve
