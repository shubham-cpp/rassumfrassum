#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

need basedpyright-langserver ty

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- basedpyright-langserver --stdio \
    -- ty server
