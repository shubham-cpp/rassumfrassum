#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# rass spawns the servers directly (no shell), which can't run the
# .cmd shims npm creates on Windows
skip_on_windows

# Needed to npm-install the fixture and by the servers themselves
need npm

# Install fixture dependencies: vue-language-server v3,
# typescript-language-server, tailwindcss-language-server, etc.
(cd fixture && npm install --silent >/dev/null 2>&1) || {
    echo "npm install failed in fixture, skipping test" >&2
    exit 77
}

# Use the fixture-pinned servers regardless of what's in PATH
export PATH="$PWD/fixture/node_modules/.bin:$PATH"

"$PYTHON" ../yoyo.py ./client.py --rass-- vue
"$PYTHON" ../yoyo.py ./client.py --rass-- vuetail
