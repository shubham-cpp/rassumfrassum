#!/bin/bash
# Pure checks of the logging helpers (SPEC-logging, log-helpers row).
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
exec "${PYTHON:-python}" check.py
