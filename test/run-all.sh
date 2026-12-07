#!/bin/bash
# Run all tests in parallel and report results

TIMEOUT_SCALE=${TIMEOUT_SCALE:-1.0}
TIMEOUT=$(awk "BEGIN {printf \"%.1f\", ${TIMEOUT:-30} * $TIMEOUT_SCALE}")
BATCH_SIZE=${BATCH_SIZE:-8}

# macOS has no 'timeout', but Homebrew's coreutils has 'gtimeout'
if ! command -v timeout >/dev/null; then
    command -v gtimeout >/dev/null ||
        { echo "No 'timeout' (on macOS: brew install coreutils)" >&2; exit 1; }
    timeout() { gtimeout "$@"; }
fi

# BSD/macOS 'date' has no %N
now() { python -c 'import time; print(time.time())'; }

# Colorize helper (set to false to disable colors)
USE_COLOR=true
colorize() {
    if [ "$USE_COLOR" = true ]; then
        case "$2" in
            green) echo -e "\033[32m$1\033[0m" ;;
            yellow) echo -e "\033[33m$1\033[0m" ;;
            red) echo -e "\033[31m$1\033[0m" ;;
            *) echo "$1" ;;
        esac
    else
        echo "$1"
    fi
}
export -f colorize
export USE_COLOR

# Find all test directories (those containing run.sh).
# (-perm -u+x instead of -executable: works in BSD/macOS find too)
TEST_DIRS=$(find test -mindepth 2 -maxdepth 2 -name "run.sh" -type f -perm -u+x | sed 's|/run.sh$||' | sort)

if [ -z "$TEST_DIRS" ]; then
    echo "No tests found"
    exit 1
fi

# Create temp dir for outputs.  It is not deleted: kept when a test
# fails (its path is printed), otherwise moved to the trash where 'gio'
# exists (best effort; no 'gio' on macOS or Windows).
OUTDIR=$(mktemp -d)

# The slowest scenarios (5 s and up when idle) start first, so none of
# them is left running alone at the end; the rest follow in name order.
SLOW_FIRST=(streaming-pull-retrigger-bounded cancel-replies-once vue
    aggregation-hygiene initialize-never-answered crash-log-hygiene
    doc-snippets request-server-deadline lifecycle-shutdown-exit
    drop-tardy-response check-hover-sample initialize-late-primary
    parallel-server-requests)
ORDERED=()
for n in "${SLOW_FIRST[@]}"; do
    for d in $TEST_DIRS; do
        [ "$d" = "test/$n" ] && ORDERED+=("$d")
    done
done
for d in $TEST_DIRS; do
    case " ${SLOW_FIRST[*]} " in
        *" ${d#test/} "*) ;;
        *) ORDERED+=("$d") ;;
    esac
done

run_one() {
    local d=$1 n
    n=$(basename "$d")
    echo "Start: $n"

    # Run in background, capturing output and timing
    (
        start=$(now)
        output=$(timeout "$TIMEOUT" "$d/run.sh" 2>&1)
        rc=$?
        end=$(now)
        elapsed=$(awk "BEGIN {printf \"%.3f\", $end - $start}")

        # Determine status with colors
        case $rc in
            0) status=$(colorize "PASSED" green) ;;
            77) status=$(colorize "SKIPPED" yellow) ;;
            124) status=$(colorize "TIMED OUT" red) ;;
            *) status=$(colorize "FAILED" red) ;;
        esac

        # Save results
        echo "$rc" > "$OUTDIR/$n.rc"
        echo "$elapsed" > "$OUTDIR/$n.time"
        echo "$output" > "$OUTDIR/$n.output"

        # Print completion message
        printf "%s: %s (%ss)\n" "$status" "$n" "$elapsed"
    ) &
}

# Wait until one background test ends: 'wait -n' where bash has it
# (4.3+), else poll (macOS's bash 3.2)
if [ "${BASH_VERSINFO[0]}" -gt 4 ] ||
    { [ "${BASH_VERSINFO[0]}" -eq 4 ] && [ "${BASH_VERSINFO[1]}" -ge 3 ]; }; then
    wait_one() { wait -n; }
else
    wait_one() { sleep 0.1; }
fi

# A rolling pool: at most BATCH_SIZE tests run at once, and a new one
# starts as soon as any ends
for d in "${ORDERED[@]}"; do
    while [ $(($(jobs -pr | wc -l))) -ge "$BATCH_SIZE" ]; do
        wait_one
    done
    run_one "$d"
done
wait

echo

# Collect results
PASSED=0
FAILED=0
TIMEDOUT=0
SKIPPED=0
FAILED_TESTS=()
TIMEDOUT_TESTS=()
SKIPPED_TESTS=()

for d in $TEST_DIRS; do
    n=$(basename "$d")
    rc=$(cat "$OUTDIR/$n.rc")

    case $rc in
        0)
            PASSED=$((PASSED + 1))
            ;;
        77)
            SKIPPED=$((SKIPPED + 1))
            SKIPPED_TESTS+=("$n")
            ;;
        124)
            TIMEDOUT=$((TIMEDOUT + 1))
            TIMEDOUT_TESTS+=("$n")
            ;;
        *)
            FAILED=$((FAILED + 1))
            FAILED_TESTS+=("$n")
            ;;
    esac
done

# Print outputs for non-passing tests
if [ ${#FAILED_TESTS[@]} -gt 0 ]; then
    for test in "${FAILED_TESTS[@]}"; do
        echo "--- Output from $test ---"
        cat "$OUTDIR/$test.output"
        echo "--- End of $test ---"
        echo
    done
fi

if [ ${#TIMEDOUT_TESTS[@]} -gt 0 ]; then
    for test in "${TIMEDOUT_TESTS[@]}"; do
        echo "--- Output from $test ---"
        cat "$OUTDIR/$test.output"
        echo "--- End of $test ---"
        echo
    done
fi

if [ ${#SKIPPED_TESTS[@]} -gt 0 ]; then
    for test in "${SKIPPED_TESTS[@]}"; do
        echo "--- Output from $test ---"
        cat "$OUTDIR/$test.output"
        echo "--- End of $test ---"
        echo
    done
fi

echo "$PASSED passed, $FAILED failed, $SKIPPED skipped, $TIMEDOUT timed out"

if [ $FAILED -gt 0 ]; then
    echo "Failed tests:"
    for test in "${FAILED_TESTS[@]}"; do
        echo "  - $test"
    done
fi

if [ $TIMEDOUT -gt 0 ]; then
    echo "Timed-out tests:"
    for test in "${TIMEDOUT_TESTS[@]}"; do
        echo "  - $test"
    done
fi

if [ $SKIPPED -gt 0 ]; then
    echo "Skipped tests:"
    for test in "${SKIPPED_TESTS[@]}"; do
        echo "  - $test"
    done
fi

rc=0
if [ $FAILED -gt 0 ] || [ $TIMEDOUT -gt 0 ]; then
    rc=1
    echo "Test outputs kept in $OUTDIR"
else
    command -v gio >/dev/null && gio trash "$OUTDIR" 2>/dev/null || true
fi
exit $rc
