#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

need eslint-language-server

need typescript-language-server

# Install npm dependencies in fixture
(cd fixture && npm install --silent >/dev/null 2>&1) || {
    echo "npm install failed in fixture, skipping test" >&2
    exit 77
}

"$PYTHON" ../yoyo.py ./client.py --rass-- tslint --stream-diagnostics
