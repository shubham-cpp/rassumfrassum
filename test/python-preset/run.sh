#!/bin/bash
set -e
set -o pipefail
cd "$(dirname "$0")"
. ../env.sh

need ty ruff

# Never read the user's real presets (a python.toml there would win)
tmp=$(mktemp -d)
export XDG_CONFIG_HOME="$tmp/xdg" HOME="$tmp/home"

"$PYTHON" ../yoyo.py ./client.py --rass-- python
