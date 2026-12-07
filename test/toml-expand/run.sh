#!/bin/bash
# TOML presets expand only ~ and ${env:NAME}, in cmd, cwd, env, PATH.prepend
cd "$(dirname "$0")"
. ../env.sh
tmp=$(mk_tmp)
HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg" "$PYTHON" check.py "$tmp"
