#!/bin/bash
# TOML presets expand only ~ and ${env:NAME}, in cmd, cwd, env, PATH.prepend
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
    echo "SKIP: TOML presets need Python >= 3.11"; exit 77; }
tmp=$(mk_tmp)
HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg" "$PYTHON" check.py "$tmp"
