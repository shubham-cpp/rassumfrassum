#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

need biome

need typescript-language-server

"$PYTHON" ../yoyo.py ./client.py --rass-- tsbiome
