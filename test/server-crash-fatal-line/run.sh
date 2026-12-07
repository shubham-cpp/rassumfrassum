#!/bin/bash
# A crashing primary gives exactly one fatal line, printed by main alone,
# naming the server.  Shares server-crash/fatal_line.sh.
exec "$(dirname "$0")/../server-crash/fatal_line.sh" server-crash-fatal-line
