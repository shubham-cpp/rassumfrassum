#!/bin/bash
# Servers that cannot launch are reported without being started
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

dir=$(mk_tmp)
# git may not keep the mode: make sure it is not executable
chmod 644 bin/noexec-ls
# A well-known install dir that is not on PATH has the missing binary
mkdir -p "$dir/home/.cargo/bin"
printf '#!/bin/sh\n' >"$dir/home/.cargo/bin/rass-check-no-such-ls"
chmod 755 "$dir/home/.cargo/bin/rass-check-no-such-ls"
for run in 1 2 3 4; do
    rc=0
    HOME="$dir/home" CHECK_MB_RUN=$run rass check --json "$PWD/toys.py" \
        >"$dir/$run.out" 2>"$dir/$run.err" || rc=$?
    if [ "$rc" != 1 ]; then
        echo "FAIL: run $run: rass check exited $rc, want 1" >&2
        cat "$dir/$run.out" "$dir/$run.err" >&2
        exit 1
    fi
    "$PYTHON" assert.py $run "$dir/$run.out" || {
        cat "$dir/$run.err" >&2
        exit 1
    }
done
command -v gio >/dev/null && gio trash "$dir" 2>/dev/null || true
