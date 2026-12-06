"""Loop mechanics test with a scripted fake model (no OpenAI call, real database).

    python tests/loop_mock_test.py          several tools per round
    python tests/loop_mock_test.py false    one tool per round

The OpenAI client is replaced with a script of prepared replies, so the loop's
own logic is tested exactly. No OpenAI key is needed. The tools still query the
real database, so run scripts/setup_db.sh first.
"""
import contextlib
import io
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace as NS

# The agent's modules (agent.py, tools.py, db.py) are in the project root, one
# folder up. This lets the script run from any folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SETTING = sys.argv[1].lower() if len(sys.argv) > 1 else "true"
if SETTING not in ("true", "false"):
    raise SystemExit("Usage: python tests/loop_mock_test.py [true|false]")

os.environ["OPENAI_API_KEY"] = "dummy-not-used"
os.environ["PARALLEL_TOOL_CALLS"] = SETTING

import agent  # noqa: E402

ok = bad = 0


def check(label, condition, detail=""):
    global ok, bad
    if condition:
        ok += 1
    else:
        bad += 1
    print(f"[{'PASS' if condition else 'FAIL'}] {label}" + (f" -> {detail}" if not condition else ""))


def call(name, **arguments):
    call.n += 1
    return NS(type="function_call", name=name, arguments=json.dumps(arguments), call_id=f"call_{call.n}")


call.n = 0


def message(text):
    return NS(output=[NS(type="message")], output_text=text)


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.responses = self

    def create(self, **kwargs):
        self.requests.append({**kwargs, "input": list(kwargs["input"])})
        nxt = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        return nxt() if callable(nxt) else nxt


def run(script, question="q", items=None):
    agent.client = FakeClient(script)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        answer, items = agent.run_agent(question, items)
    return answer, items, out.getvalue(), agent.client.requests


flag = SETTING == "true"
check(f"PARALLEL_TOOL_CALLS env '{SETTING}' -> {flag}", agent.PARALLEL_TOOL_CALLS is flag)
check("14 tools sent: 13 functions + web_search",
      len(agent.all_tools) == 14 and agent.all_tools[-1] == {"type": "web_search"})

# 1. one tool then answer
answer, items, log, reqs = run([NS(output=[call("get_bank_overview")], output_text=""), message("20 customers")])
check("one tool: answer returned", answer == "20 customers")
check("one tool: log has Step 1 call and Step 2 Final answer",
      "[Step 1] get_bank_overview()" in log and "[Step 2] Final answer" in log, log)
outputs = [i for i in items if isinstance(i, dict) and i.get("type") == "function_call_output"]
check("one tool: real DB result sent back as JSON with matching call_id",
      len(outputs) == 1 and json.loads(outputs[0]["output"])["total_customers"] == 20, outputs)
check("request passes parallel_tool_calls from the setting",
      reqs[0]["parallel_tool_calls"] is flag and reqs[0]["tool_choice"] == "auto")
check("second request includes the tool output", any(
    isinstance(i, dict) and i.get("type") == "function_call_output" for i in reqs[1]["input"]))

# 2. three calls in one round
answer, items, log, reqs = run([
    NS(output=[call("get_customer_accounts", customer_id=1), call("get_customer_accounts", customer_id=5),
               call("get_customer_accounts", customer_id=10)], output_text=""),
    message("done")])
check("three calls in one response: 1 round, 3 steps, final is step 4",
      log.count("--- Round") == 1 and "[Step 3]" in log and "[Step 4] Final answer" in log, log)
check("observation line shows count", "-> 2 accounts" in log, log)

# 3. limit
answer, items, log, reqs = run([lambda: NS(output=[call("get_bank_overview")], output_text=""),
                                ])
# FakeClient repeats the last script entry forever; final tools-off call needs text
agent.client = None


class Limit(FakeClient):
    def create(self, **kwargs):
        self.requests.append(kwargs)
        if kwargs.get("tool_choice") == "none":
            return message("partial answer")
        return NS(output=[call("get_bank_overview")], output_text="")


agent.client = Limit([None])
out = io.StringIO()
with contextlib.redirect_stdout(out):
    answer, items = agent.run_agent("loop forever")
log, reqs = out.getvalue(), agent.client.requests
check("limit: exactly 8 tool rounds then one tools-off call",
      log.count("--- Round") == 8 and len(reqs) == 9 and reqs[-1]["tool_choice"] == "none", (log.count("--- Round"), len(reqs)))
check("limit: [STOPPED] line and a final answer", "[STOPPED] Reached the limit of 8" in log
      and "[Step 9] Final answer (limit reached)" in log and answer == "partial answer", log[-300:])
check("limit: final call carries the limit note", "tool-call limit has been reached" in reqs[-1]["instructions"])

# 4. unknown tool, 5. validation error, 6. database error
answer, items, log, reqs = run([NS(output=[call("run_sql", sql="DROP TABLE x")], output_text=""), message("x")])
check("unknown tool -> error to the model, no crash", "error: Unknown tool: run_sql" in log, log)
answer, items, log, reqs = run([NS(output=[call("get_transaction_summary", days=0)], output_text=""), message("x")])
check("bad input -> validation message to the model", "error: days must be a whole number between 1 and 3650" in log, log)
answer, items, log, reqs = run([NS(output=[call("get_transaction_summary", days=30, extra=1)], output_text=""), message("x")])
check("unexpected argument -> error, no crash", "error:" in log, log)

real_port = os.environ.get("DB_PORT", "1433")
os.environ["DB_PORT"] = "1"          # nothing listens here
answer, items, log, reqs = run([NS(output=[call("get_bank_overview")], output_text=""), message("x")])
os.environ["DB_PORT"] = real_port    # back to the port from .env
sent = [json.loads(i["output"]) for i in items if isinstance(i, dict) and i.get("type") == "function_call_output"]
check("database unreachable -> plain message to the model",
      sent == [{"error": "The database request failed. No data was retrieved."}], sent)
check("database unreachable -> details on the console only", "[DATABASE ERROR]" in log, log)
print("    console line:", [l for l in log.splitlines() if "DATABASE ERROR" in l][0][:160])

# 7. web search logging
ws = NS(type="web_search_call", action=NS(type="search", query="USD to BDT exchange rate today"))
answer, items, log, reqs = run([NS(output=[ws, NS(type="message")], output_text="rate is X (source: Y)")])
check("web search is logged as a step and the answer follows",
      "[Step 1] web_search('USD to BDT exchange rate today')" in log and "[Step 2] Final answer" in log
      and log.count("--- Round") == 0, log)
ws2 = NS(type="web_search_call", action=None)
answer, items, log, reqs = run([NS(output=[ws2, NS(type="message")], output_text="a")])
check("web search with no action details does not crash", "web_search(details not reported)" in log, log)

# 8. conversation is kept
answer, items, log, reqs = run([message("Which Islam?")], "accounts of Islam")
n = len(items)
answer, items, log, reqs = run([message("Sadia's accounts")], "Sadia Islam", items)
check("history: second turn request contains the first turn",
      len(reqs[0]["input"]) == n + 1 and reqs[0]["input"][0]["content"] == "accounts of Islam")

print(f"\n{ok} passed, {bad} failed")
sys.exit(1 if bad else 0)
