"""Run one test question once and print a one-line result.

    python tests/run_one_test.py S5

Used by scripts/repeat_runs.sh to measure how often a question passes.
"""
import sys

import run_tests    # the module beside this file; it adds the project root to the path

if len(sys.argv) != 2:
    raise SystemExit("Usage: python tests/run_one_test.py <test id>, for example S5")

test_id = sys.argv[1].upper()
test = next((t for t in run_tests.TESTS if t["id"] == test_id), None)
if test is None:
    raise SystemExit(f"Unknown test id: {test_id}")

result = run_tests.run_test(test)
problems = "; ".join(result["problems"])
print(f"{test_id:<4} {result['verdict']:<6} rounds={result['rounds']} "
      f"tools={run_tests.tools_summary(result['called'])}" + (f" | {problems}" if problems else ""))
