#!/bin/bash

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

export DO_NOT_TRACK=1
export DISABLE_TELEMETRY=1
export PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
PATH="$(python3 -c 'import os, sys; print(os.path.dirname(sys.executable))'):$PATH"
export PATH

HARNESS_LOGS="$(mktemp -d "${TMPDIR:-/tmp}/awesome-agent-harness.XXXXXX")"
export HARNESS_LOGS

PARALLEL_SUITES=(
    "bash tests/test_remote_skills.sh"
    "bash tests/test_sync_args.sh"
    "bash tests/test_transform.sh"
    "bash tests/test_prompt_unification.sh"
    "bash tests/test_no_self_block.sh"
    "bash tests/test_agent_gates.sh"
    "bash tests/test_browser_windows.sh"
    "bash tests/test_heavy_jobs.sh"
    "python3 -B tests/test_heavy_line.py"
    "python3 -B tests/test_github_account.py"
    "python3 -B tests/test_stop_guard.py"
    "python3 -B tests/test_stop_calls.py"
    "python3 -B tests/test_harness_eval.py"
    "python3 -B tests/test_clean_shit_up.py"
    "python3 -B tests/test_work_ticks.py"
    "python3 -B tests/test_recall.py"
    "python3 -B tests/test_memory_notes.py"
    "python3 -B tests/test_coding_time.py"
    "python3 -B tests/test_keep_going.py"
    "python3 -B tests/test_needs_you.py"
    "python3 -B tests/test_phone.py"
    "python3 -B tests/test_receptionist_board.py"
    "python3 -B tests/test_question_line.py"
    "python3 -B tests/test_memory_guard.py"
    "python3 -B tests/test_t3_backup.py"
    "python3 -B tests/test_machine_limits.py"
    "python3 -B tests/test_model_rule.py"
)
SERIAL_SUITE="node --test --test-concurrency=1 tests/test_design_episodes.mjs"

run_suite() {
    local log="$HARNESS_LOGS/$(basename "$1").log" started=$SECONDS
    if $1 > "$log" 2>&1; then
        printf 'ok   %4ds  %s\n' "$((SECONDS - started))" "$1"
    else
        printf 'FAIL %4ds  %s\n%s\n' "$((SECONDS - started))" "$1" "$(tail -n 40 "$log")"
        return 1
    fi
}
export -f run_suite

status=0
printf '%s\0' "${PARALLEL_SUITES[@]}" | xargs -0 -n 1 -P "${HARNESS_JOBS:-3}" bash -c 'run_suite "$1"' _ || status=1
run_suite "$SERIAL_SUITE" || status=1

if [ "$status" -eq 0 ]; then
    rm -rf "$HARNESS_LOGS"
else
    echo "Suite logs: $HARNESS_LOGS" >&2
fi
exit "$status"
