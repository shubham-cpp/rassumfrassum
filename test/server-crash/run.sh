#!/bin/bash
cd $(dirname "$0")

# Server s2 will crash after initialization
# We expect rass to exit with error code 1 (and the client with 0)

# On Windows rass can't make its fatal exit while the stdin-reading
# executor thread is blocked (see the FIXME in test2.py), so this
# scenario isn't testable there
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

python ../yoyo.py --expect-rass-rc 1 ./client.py --rass-- \
    -- python ./server.py --name s1 \
    -- python ./server.py --name s2 --crash-after-init
