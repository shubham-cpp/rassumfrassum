#!/bin/bash
# rass NAME and rass check NAME find NAME.toml beside NAME.py (spec §4)
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
    echo "SKIP: TOML presets need Python >= 3.11"; exit 77; }
tmp=$(mk_tmp)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg"
mkdir -p "$HOME"
"$PYTHON" check.py "$tmp"
