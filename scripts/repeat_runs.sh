#!/usr/bin/env bash
# Runs every test question several times and counts the passes.
# One run can hide a failure that happens one time in three, so this is the
# check to use after changing the system instructions or a tool description.
#
#   ./scripts/repeat_runs.sh <repeats> [true|false]
#
# The second argument is PARALLEL_TOOL_CALLS (default true).
# Each repeat makes 23 question runs against the OpenAI API, all at once.
# Run it with the virtual environment active, or set PYTHON to the interpreter.

REPEATS="${1:-4}"; PAR="${2:-true}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python}"
OUT="$(mktemp -d)"
IDS="L1-1 L1-2 L1-3 L1-4 L1-5 L1-6 L1-7 S1 S2 S3 S4 S5 S6 S7 S8 S9 S10 B1 B2 B3 B4 B5 B6"

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "Cannot find '$PYTHON'. Activate the virtual environment first (see README.md)."
  exit 1
fi

for rep in $(seq 1 "$REPEATS"); do
  for id in $IDS; do
    PARALLEL_TOOL_CALLS="$PAR" "$PYTHON" "$ROOT/tests/run_one_test.py" "$id" \
      >> "$OUT/all.out" 2>> "$OUT/err.out" &
  done
  wait
done

total=$(grep -c -E ' (PASS|CHECK) ' "$OUT/all.out")
echo "several tools per round: $PAR | runs: $total | PASS: $(grep -c ' PASS ' "$OUT/all.out") | CHECK: $(grep -c ' CHECK ' "$OUT/all.out")"
echo "--- PASS count per question, of $REPEATS ---"
for id in $IDS; do printf "%s:%s  " "$id" "$(grep -c -E "^$id +PASS" "$OUT/all.out")"; done; echo
echo "--- runs that need a look ---"
grep ' CHECK ' "$OUT/all.out" | cut -c1-220
echo "--- runs that crashed: $(grep -c 'Traceback' "$OUT/err.out" 2>/dev/null) ---"
if [ -s "$OUT/err.out" ]; then
  echo "Error output is in $OUT/err.out"
fi
