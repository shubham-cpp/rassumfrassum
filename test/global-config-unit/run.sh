#!/bin/bash
# globalconfig: lookup, RASS_CONFIG, schema, expansion, PATH edits
# (SPEC-global-config §1-§2)
cd "$(dirname "$0")"
. ../env.sh
[ "${RASS_CONFIG-unset}" = "" ] || { echo "FAIL: env.sh must export RASS_CONFIG=" >&2; exit 1; }
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || {
    echo "SKIP: TOML needs Python >= 3.11 (3.10 path: global-config-errors)"; exit 77; }
tmp=$(mk_tmp)
HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg" "$PYTHON" unit.py "$tmp" || exit 1
command -v gio >/dev/null && gio trash "$tmp" 2>/dev/null
exit 0
