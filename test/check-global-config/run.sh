#!/bin/bash
# rass check reports the global rass.toml: config: line, PATH added by
# config, JSON env fields, findings (SPEC-global-config §4-§5; SC 6-7)
cd "$(dirname "$0")"
. ../env.sh
skip_on_windows
tmp=$(mk_tmp)
"$PYTHON" check.py "$tmp" || exit 1
cleanup "$tmp"
exit 0
