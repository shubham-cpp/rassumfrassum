#!/bin/bash
# PATH entries are expanded once: a `~` that ${env:NAME} brings into a
# TOML PATH.prepend or a rass.toml PATH list stays literal
cd "$(dirname "$0")"
. ../env.sh
tmp=$(mk_tmp)
HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg" "$PYTHON" check.py "$tmp" || exit 1
command -v gio >/dev/null && gio trash "$tmp" 2>/dev/null
exit 0
