#!/bin/bash
# Forwarded log and show messages get a '[label] ' prefix only when two
# or more servers are running (counted after optional servers drop).
cd "$(dirname "$0")"
. ../env.sh
fail() { echo "FAIL: $*"; exit 1; }

RASS_TEST_ATTR=two "$PYTHON" ../yoyo.py ./client.py s1,s2 prefixed --rass-- ./toys.py ||
    fail "two servers: want '[s1] hello' and '[s2] hello'"
RASS_TEST_ATTR=one "$PYTHON" ../yoyo.py ./client.py s1 plain --rass-- ./toys.py ||
    fail "one server: want plain 'hello'"
RASS_TEST_ATTR=optional "$PYTHON" ../yoyo.py ./client.py s1 plain --rass-- ./toys.py ||
    fail "s1 plus a dropped optional: want plain 'hello'"
echo "message-attribution: ok"
