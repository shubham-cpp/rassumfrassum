#!/bin/bash
# rass NAME and rass check NAME find NAME.toml beside NAME.py (spec §4)
cd "$(dirname "$0")"
. ../env.sh
tmp=$(mk_tmp)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg"
mkdir -p "$HOME"
"$PYTHON" check.py "$tmp"
