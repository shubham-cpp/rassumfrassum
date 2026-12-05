#!/bin/bash
# A secondary's death: one Warning showMessage, one Warning logMessage,
# exact texts (SPEC-crash-isolation §5), each once at warn on stderr.
# Run 1: s2's last stderr line is 300 characters, cut to 200.  Run 2:
# no stderr, no 'Last stderr:' clause.
set -e
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
line="$("$PYTHON" -c "print(''.join(chr(97 + i % 26) for i in range(300)))")"
for run in 1 2; do
    [ $run = 1 ] && export STDERR_LINE="$line" || export STDERR_LINE=
    "$PYTHON" ../yoyo.py ./client.py --rass-- ./toys.py >"$dir/out$run" 2>&1 ||
        { cat "$dir/out$run"; exit 1; }
    for text in '[rass] s2 stopped (exit code 3); other servers' \
        '[rass] s2 stopped (exit code 3) after '; do
        n=$(grep -cF "WARN: $text" "$dir/out$run" || true)
        if [ "$n" != 1 ]; then
            cat "$dir/out$run"; echo "want one warn for: $text, got $n"; exit 1
        fi
    done
done
echo "crash-notify: ok"
