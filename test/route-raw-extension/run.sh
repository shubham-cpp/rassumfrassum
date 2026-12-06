#!/bin/bash
# Raw extension method keys route end to end (SPEC-preset-routing §1,
# §8, §9): --route tsserver/request=s2 warns nothing; a preset's
# unknown textDocument/ key warns once and still routes.
set -e
cd "$(dirname "$0")"
. ../env.sh

warns() { grep -c "route key .* is not a known method" "$1" || true; }

export ROUTE_REC=$(mk_tmp)
err=$ROUTE_REC/err1
RAW_METHOD=tsserver/request "$PYTHON" ../yoyo.py ./client.py --rass-- \
    --log-level warn --route tsserver/request=s2 ./preset.py 2>"$err" \
    || { cat "$err"; exit 1; }
[ "$(warns "$err")" = 0 ] || { echo "unexpected route warning"; cat "$err"; exit 1; }

export ROUTE_REC=$(mk_tmp)
err=$ROUTE_REC/err2
RAW_ROUTES=1 RAW_METHOD=textDocument/fooBar "$PYTHON" ../yoyo.py ./client.py \
    --rass-- --log-level warn ./preset.py 2>"$err" || { cat "$err"; exit 1; }
n=$(warns "$err")
[ "$n" = 1 ] || { echo "expected 1 warning, got $n"; cat "$err"; exit 1; }
grep -q "route key 'textDocument/fooBar' is not a known method; routing it anyway" "$err"
echo "route-raw-extension: ok"
