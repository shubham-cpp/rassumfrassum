#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# rass can't directly spawn npm's .cmd shims on Windows.
skip_on_windows

need tsc

# Older tsc versions don't implement LSP.
case "$(tsc --version)" in
    "Version "[0-6].*)
        echo "TypeScript 7 or newer required, skipping test" >&2
        exit 77
        ;;
esac

"$PYTHON" ../yoyo.py ./client.py --rass-- --stream-diagnostics \
    -- tsc --lsp --stdio
