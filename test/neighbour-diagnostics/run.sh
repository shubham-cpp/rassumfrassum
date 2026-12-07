#!/bin/bash
set -e
cd "$(dirname "$0")"
. ../env.sh

# The servers run as plain 'python': client.py expects the labels rass
# derives from argv[0]'s basename ('python', 'python#1')
"$PYTHON" ../yoyo.py ./client.py --rass-- --stream-diagnostics \
    -- python ./server.py --name s1 --inter-file \
    -- python ./server.py --name s2
