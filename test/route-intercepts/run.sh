#!/bin/bash
# Routes on a family the final logic class intercepts are rejected
# before launch; the class's own targets answer (SPEC-preset-routing
# §4, SC 7).
set -e
cd "$(dirname "$0")"
. ../env.sh
export PYTHONPATH="$PWD:$PYTHONPATH"

rejected() {  # rejected WHAT ARGS...: exit 2, nothing launched
    local what=$1; shift
    export ROUTE_REC=$(mk_tmp)
    rc=0
    rass "$@" </dev/null 2>"$ROUTE_REC/err" >/dev/null || rc=$?
    [ "$rc" = 2 ] || { echo "$what: rc $rc, want 2"; cat "$ROUTE_REC/err"; exit 1; }
    grep -qF "'hover' is handled by InterceptLogic (intercepts)" "$ROUTE_REC/err" || {
        echo "$what: wrong error"; cat "$ROUTE_REC/err"; exit 1; }
    [ ! -e "$ROUTE_REC/launched" ] || { echo "$what: a server launched"; exit 1; }
}

ROUTE_MODE=route rejected "preset class" ./preset.py
ROUTE_MODE=lspl rejected "--logic-class" \
    --logic-class intercept_logic.InterceptLogic ./preset.py

# No route: the class answers from every capable server
export ROUTE_REC=$(mk_tmp)
ROUTE_MODE=plain WANT=s1,s2 "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
# --logic-class to a class without intercepts: the route stands
export ROUTE_REC=$(mk_tmp)
ROUTE_MODE=route WANT=s2 "$PYTHON" ../yoyo.py ./client.py --rass-- \
    --logic-class LspLogic ./preset.py
echo "route-intercepts: ok"
