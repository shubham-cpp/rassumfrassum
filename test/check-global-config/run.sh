#!/bin/bash
# rass check reports the global rass.toml: config: line, PATH added by
# config, JSON env fields, findings (SPEC-global-config §4-§5; SC 6-7)
cd "$(dirname "$0")"
. ../env.sh
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2; exit 77
fi
tmp=$(mk_tmp)
"$PYTHON" check.py "$tmp" || exit 1
command -v gio >/dev/null && gio trash "$tmp" 2>/dev/null
exit 0
