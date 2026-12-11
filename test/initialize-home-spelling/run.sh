#!/bin/bash
# A root under realpath($HOME) reaches servers spelled under $HOME when
# $HOME is a symlink (Kate canonicalizes the root, not document URIs;
# SPEC-core-protocol §2.8).
cd "$(dirname "$0")"
. ../env.sh
[[ "$OSTYPE" == msys || "$OSTYPE" == cygwin ]] && { echo "SKIP: no symlinks"; exit 0; }
dir=$(mk_tmp)
mkdir -p "$dir/real/user/proj"
ln -s real "$dir/link"
export HOME="$dir/link/user"
export REAL_HOME="$dir/real/user"
"$PYTHON" ../yoyo.py ./client.py --rass-- --home-spelled-root -- "$PYTHON" ./server.py --name s1 \
    2>"$dir/stderr" || fail "client failed"
gio trash "$dir" 2>/dev/null || true
