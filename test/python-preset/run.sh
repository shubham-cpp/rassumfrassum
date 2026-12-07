#!/bin/bash
set -e
set -o pipefail
cd "$(dirname "$0")"
. ../env.sh

# Check if required LSP servers are available
if ! command -v ty >/dev/null 2>&1 || \
   ! command -v ruff >/dev/null 2>&1; then
    echo "Required LSP servers not found, skipping test" >&2
    exit 77
fi

# Never read the user's real presets (a python.toml there would win)
tmp=$(mktemp -d)
export XDG_CONFIG_HOME="$tmp/xdg" HOME="$tmp/home"

"$PYTHON" ../yoyo.py ./client.py --rass-- python
