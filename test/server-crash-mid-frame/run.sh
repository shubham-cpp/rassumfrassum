#!/bin/bash
# A primary that dies partway through a frame body is a crash like any
# other: one fatal line naming it, not a stuck reader.  Shares
# server-crash/fatal_line.sh.
exec "$(dirname "$0")/../server-crash/fatal_line.sh" server-crash-mid-frame --truncate
