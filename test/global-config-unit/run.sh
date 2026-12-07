#!/bin/bash
# globalconfig: lookup, RASS_CONFIG, schema, expansion, PATH edits
# (SPEC-global-config §1-§2)
cd "$(dirname "$0")"
. ../env.sh
[ "${RASS_CONFIG-unset}" = "" ] || { echo "FAIL: env.sh must export RASS_CONFIG=" >&2; exit 1; }
tmp=$(mk_tmp)
HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/xdg" "$PYTHON" unit.py "$tmp" || exit 1
cleanup "$tmp"
exit 0
