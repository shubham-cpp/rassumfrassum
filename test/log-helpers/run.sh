#!/bin/bash
# Pure checks of the logging helpers (SPEC-logging, log-helpers row).
cd "$(dirname "$0")"
. ../env.sh
exec "$PYTHON" check.py
