# Sourced by test scenarios: . ../env.sh
#
# Makes a scenario hermetic: it runs this tree's rass with $PYTHON, never
# an installed 'rass'.  Scenarios leave temp dirs in place or 'gio trash'
# them.
#
# Oldest supported Python (3.11) lane:
#   uv venv --python 3.11 /tmp/rass-py311 &&
#     PYTHON=/tmp/rass-py311/bin/python test/run-all.sh

_rass_repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# src: this tree's rassumfrassum; test: the test2 harness module
export PYTHONPATH="$_rass_repo/src:$_rass_repo/test${PYTHONPATH:+:$PYTHONPATH}"
export PYTHON="${PYTHON:-python3}"
# An absolute path, so scenarios that narrow PATH (to /usr/bin:/bin, say)
# still run this interpreter, not whatever python3 is found there.  Not
# on Windows, where sys.executable is a C:\ path (and those scenarios skip).
if [[ "$OSTYPE" != msys && "$OSTYPE" != cygwin ]]; then
    _rass_py=$("$PYTHON" -c 'import sys; print(sys.executable)' 2>/dev/null) &&
        [ -n "$_rass_py" ] && PYTHON=$_rass_py
fi
export TIMEOUT_SCALE="${TIMEOUT_SCALE:-1}"
# No global rass.toml: a developer's own file must not change outcomes
# (SPEC-global-config §1).  A scenario that wants one sets RASS_CONFIG.
export RASS_CONFIG=

rass() { "$PYTHON" -m rassumfrassum "$@"; }

# scaled_ms MS: MS times TIMEOUT_SCALE (which may be a float), as an int
scaled_ms() {
    awk -v ms="$1" -v s="$TIMEOUT_SCALE" 'BEGIN { printf "%d", ms * s }'
}

mk_tmp() { mktemp -d; }

# fail MSG...: report a failed check and exit 1.  With $dir set (the
# scenario's mk_tmp dir), first shows the tail of $dir/stderr and says
# where the outputs are.  A scenario that wants more defines its own.
fail() {
    if [ -n "${dir:-}" ]; then
        tail -c 3000 "$dir/stderr" 2>/dev/null
        echo "FAIL: $* (outputs in $dir)"
    else
        echo "FAIL: $*"
    fi
    exit 1
}

# wait_dead MS PID...: succeed once every PID is gone (test2.pid_alive);
# fail, printing the live ones, if any is still alive after MS
# milliseconds times TIMEOUT_SCALE.  No PID at all fails too.
wait_dead() {
    "$PYTHON" - "$(scaled_ms "$1")" "${@:2}" <<'PY'
import sys, time
from test2 import pid_alive
end = time.monotonic() + int(sys.argv[1]) / 1000
pids = [int(p) for p in sys.argv[2:]]
if not pids:
    sys.exit('wait_dead: no pids')
while any(pid_alive(p) for p in pids):
    if time.monotonic() > end:
        print('alive:', [p for p in pids if pid_alive(p)])
        sys.exit(1)
    time.sleep(0.05)
PY
}

# cleanup PATH...: move PATHs to the trash where 'gio' exists (best
# effort: none on macOS or Windows).  Always succeeds.
cleanup() {
    if command -v gio >/dev/null; then gio trash "$@" 2>/dev/null || true; fi
}

# on_windows: succeed on Windows (MSYS / Cygwin bash)
on_windows() {
    [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "${WINDIR:-}" ]]
}

# skip_on_windows: skip the scenario (exit 77) on Windows
skip_on_windows() {
    if on_windows; then echo "Windows, skipping test" >&2; exit 77; fi
}

# need CMD...: skip the scenario (exit 77) unless every CMD is on PATH
need() {
    local c
    for c in "$@"; do
        command -v "$c" >/dev/null 2>&1 ||
            { echo "$c not found, skipping test" >&2; exit 77; }
    done
}
