#!/bin/bash
# The ways a client ends a session: rass's rc, the servers' view
cd "$(dirname "$0")"
. ../env.sh

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

run_mode() {
    local mode=$1 want_rc=$2 dir err extra
    dir=$(mk_tmp)
    err="$dir/stderr"
    local srv=()
    for s in s1 s2; do
        extra=()
        if [ "$s" = s2 ]; then
            case $mode in
                stubborn) extra=(--ignore-exit) ;;
                # Not scaled: rass's 2 s shutdown limit is fixed, so a scaled
                # delay reaches it at TIMEOUT_SCALE=2
                slow-reply) extra=(--shutdown-delay-ms 1000) ;;
                never-replies | eof-while-held)
                    extra=(--never-answer-shutdown) ;;
                dies-on-shutdown) extra=(--crash-on shutdown) ;;
            esac
        fi
        srv+=(-- "$PYTHON" ./server.py --name "$s" --lsp-exit "${extra[@]}"
              --record "$dir/$s.rec" --pid-file "$dir/$s.pid")
    done
    if ! "$PYTHON" ../yoyo.py --expect-rass-rc "$want_rc" \
        ./client.py "$mode" "$dir" --rass-- "${srv[@]}" 2>"$err"; then
        cat "$err"
        echo "FAIL: mode $mode (outputs in $dir)"
        return 1
    fi
    # Ending the session is not a crash, even without 'shutdown'
    if grep -qE 'died unexpectedly|crashed' "$err"; then
        grep -E 'died unexpectedly|crashed' "$err"
        echo "FAIL: mode $mode: rass reported a crash (outputs in $dir)"
        return 1
    fi
    echo "mode $mode: ok"
    cleanup "$dir"
    return 0
}

rc=0
run_mode kate 0 || rc=1
run_mode eglot 0 || rc=1
run_mode no-shutdown 1 || rc=1
run_mode stubborn 0 || rc=1
run_mode slow-reply 0 || rc=1
run_mode never-replies 0 || rc=1
run_mode eof-while-held 0 || rc=1
run_mode dies-on-shutdown 0 || rc=1
exit $rc
