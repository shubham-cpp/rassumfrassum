#!/bin/bash
# A server whose shebang interpreter is missing is never started
cd "$(dirname "$0")"
. ../env.sh

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

dir=$(mk_tmp)
chmod 755 bin/bad-interp-ls bin/abs-python-ls

# run_bs RUN INTERP [ARGS...]
run_bs() {
    local run=$1 interp=$2 rc=0
    shift 2
    CHECK_BS_RUN=$run rass check --json "$@" "$PWD/toys.py" \
        >"$dir/$run.out" 2>"$dir/$run.err" || rc=$?
    if [ "$rc" != 1 ]; then
        echo "FAIL: run $run: rass check exited $rc, want 1" >&2
        cat "$dir/$run.out" "$dir/$run.err" >&2
        return 1
    fi
    "$PYTHON" assert.py "$interp" "$dir/$run.out" || {
        cat "$dir/$run.err" >&2
        return 1
    }
    if pgrep -f "bin/(bad-interp|abs-python)-ls" >/dev/null; then
        echo "FAIL: run $run: the server was started" >&2
        return 1
    fi
}

rc=0
run_bs 1 rass-check-no-such-interp || rc=1
run_bs 2 python3 --path "$PWD/empty" || rc=1
command -v gio >/dev/null && gio trash "$dir" 2>/dev/null
exit $rc
