# Sourced by test scenarios: . ../env.sh
#
# Makes a scenario hermetic: it runs this tree's rass with $PYTHON, never
# an installed 'rass'.  Scenarios leave temp dirs in place or 'gio trash'
# them.
#
# Python 3.10 lane:
#   uv venv --python 3.10 /tmp/rass-py310 &&
#     PYTHON=/tmp/rass-py310/bin/python test/run-all.sh

_rass_repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# src: this tree's rassumfrassum; test: the test2 harness module
export PYTHONPATH="$_rass_repo/src:$_rass_repo/test${PYTHONPATH:+:$PYTHONPATH}"
export PYTHON="${PYTHON:-python3}"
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
