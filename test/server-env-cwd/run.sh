#!/bin/bash
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

RASS_TEST_TMP=$(mk_tmp)
export RASS_TEST_TMP RASS_TEST_CWD=$PWD RASS_UNSET=present
unset RASS_T
mkdir "$RASS_TEST_TMP/work"

"$PY" ../yoyo.py ./client.py --rass-- --log-level debug ./toys.py \
    2>"$RASS_TEST_TMP/rass.err" ||
    { cat "$RASS_TEST_TMP/rass.err" >&2; echo "FAIL: session"; exit 1; }
"$PY" ./check.py || { echo "FAIL: server-env-cwd"; exit 1; }
command -v gio >/dev/null && gio trash "$RASS_TEST_TMP" 2>/dev/null || true
echo "server-env-cwd: ok"
