#!/bin/bash
# A label route without the static capability is neither advertised
# nor forwarded, and warns once at advertisement (SPEC-preset-routing
# §7, SC 5).
set -e
cd "$(dirname "$0")"
. ../env.sh

export ROUTE_REC=$(mk_tmp)
"$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py --log-level warn \
    2>"$ROUTE_REC/stderr" || { cat "$ROUTE_REC/stderr"; exit 1; }
n=$(grep -c "route 'format' -> 's2': s2 does not advertise documentFormattingProvider" "$ROUTE_REC/stderr" || true)
[ "$n" = 1 ] || { echo "want 1 warning, got $n"; cat "$ROUTE_REC/stderr"; exit 1; }
echo "route-label-no-cap: ok"
