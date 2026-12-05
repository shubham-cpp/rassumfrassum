#!/bin/bash
# Every crash-* scenario, in parallel: none may log a BrokenPipeError,
# a ConnectionResetError or an unretrieved task exception, in its
# output or in the files it keeps (SPEC-crash-isolation SC 9).
cd "$(dirname "$0")/.."
. ./env.sh
work=$(mk_tmp)
export TMPDIR="$work"  # the scenarios' mk_tmp files land here too

ls -d crash-*/ | sed 's|/$||' | grep -vx crash-log-hygiene |
    xargs -P 8 -I{} sh -c 'bash {}/run.sh >"$TMPDIR/{}.out" 2>&1; echo $? >"$TMPDIR/{}.rc"'

rc=0
for f in "$work"/*.rc; do
    if [ "$(cat "$f")" != 0 ] && [ "$(cat "$f")" != 77 ]; then
        echo "FAIL: $(basename "$f" .rc) rc=$(cat "$f")"; rc=1
    fi
done
pat='BrokenPipeError|ConnectionResetError|Task exception was never retrieved'
if grep -rEl "$pat" "$work"; then
    grep -rEn "$pat" "$work" | head -20
    echo "FAIL: forbidden log lines"; rc=1
fi
n=$(ls "$work"/*.rc | wc -l)
[ $rc = 0 ] && echo "crash-log-hygiene: ok ($n scenarios)"
exit $rc
