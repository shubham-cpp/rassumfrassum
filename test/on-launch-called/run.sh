#!/bin/bash
# run_multiplexer(on_launch=...) is called once per launched server
cd "$(dirname "$0")"
. ../env.sh
exec "$PYTHON" ./driver.py
