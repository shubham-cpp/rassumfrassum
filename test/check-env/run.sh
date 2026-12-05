#!/bin/bash
# --env-from-systemd: the systemd env replaces os.environ, --path still
# applies after it, and a failing systemctl is a usage error (exit 2)
cd "$(dirname "$0")"
. ../env.sh

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

dir=$(mk_tmp)
py=$("$PYTHON" -c "import sys; print(sys.executable)")
srv=$(cd ../check-ok && pwd)/server.py
servers=(-- "$py" "$srv" --name alpha --lsp-exit -- "$py" "$srv" --name beta --lsp-exit)

check() { # NAME BINDIR WANT-RC ARGS...
    local name=$1 bin=$2 want=$3 rc=0
    shift 3
    CHECK_ENV_LEAK=1 PATH="$PWD/$bin:$PATH" \
        rass check --json --env-from-systemd "$@" "$PWD/probe.py" "${servers[@]}" \
        >"$dir/$name.out" 2>"$dir/$name.err" || rc=$?
    [ $rc = "$want" ] || {
        echo "FAIL: $name: exit $rc, want $want" >&2
        cat "$dir/$name".* >&2
        exit 1
    }
}
check systemd bin 0
check override bin 0 --path /usr/bin:/bin
check fail bin-fail 2

rc=0
"$PYTHON" assert.py "$dir" || rc=1
[ $rc = 0 ] && { command -v gio >/dev/null && gio trash "$dir" 2>/dev/null; }
exit $rc
