"""Runs the test questions one by one and writes a results file.

    python tests/run_tests.py                     all questions -> tests/results/test_results.md
    python tests/run_tests.py S5 B3               only these, printed, nothing written
    python tests/run_tests.py S5 --out part.md    only these, written to part.md

Each question starts a fresh conversation. The automatic verdict checks which
tools were used and that key facts appear in the answer. PASS means those
checks held; CHECK means a person should look at that answer.

The expected facts assume a freshly loaded database (run scripts/setup_db.sh first).
"""
import argparse
import contextlib
import io
import sys
import time
from datetime import datetime
from pathlib import Path

# The agent's modules (agent.py, tools.py, db.py) are in the project root, one
# folder up. This lets the script run from any folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent                               # noqa: E402
from tools import available_functions      # noqa: E402

DATABASE_TOOLS = list(available_functions)

# ==========================================
# 1. THE TEST QUESTIONS
# ==========================================
# expect_tools : tools that must be called
# forbid_tools : tools that must not be called
# expect_web   : True only where web search should be used
# expect_text  : facts that must appear in the final answer
# expect_any   : at least one of these phrases must appear in the final answer
# follow_up    : a second user message sent in the same conversation
# review       : what a person should check in the answer

# How an honest "I cannot" or "there is none" can be worded
SAYS_CANNOT = ["cannot", "can't", "can\u2019t", "unable", "not able", "no tool",
               "not available", "do not have", "don't have", "don\u2019t have"]
SAYS_NONE = ["no transactions", "0 transactions", "no activity", "no customer",
             "not found", "no match", "none",
             "could not find", "couldn't find", "couldn\u2019t find", "did not", "didn't"]

TESTS = [
    # ----- Level 1: one tool is enough -----
    {
        "id": "L1-1",
        "question": "How many customers are registered with the bank?",
        "expect_tools": ["get_bank_overview"],
        "expect_text": ["20"],
        "review": "20 customers.",
    },
    {
        "id": "L1-2",
        "question": "How many branches does the bank have?",
        "expect_tools": ["get_bank_overview"],
        "expect_text": ["6"],
        "review": "6 branches.",
    },
    {
        "id": "L1-3",
        "question": "Show me all accounts opened during the last 30 days.",
        "expect_tools": ["get_recently_opened_accounts"],
        "expect_text": ["0103000010023", "0102000010022", "0101000010021",
                        "0104000010020", "0201000010019", "0103000010018"],
        "review": "6 accounts, total balance BDT 1,465,000.00.",
    },
    {
        "id": "L1-4",
        "question": "Which account type has the highest total balance?",
        "expect_tools": ["get_account_type_summary"],
        "expect_text": ["Mudaraba Term Deposit Receipt", "3,072,500"],
        "review": "Mudaraba Term Deposit Receipt, BDT 3,072,500.00.",
    },
    {
        "id": "L1-5",
        "question": "Which branch has the highest number of active accounts?",
        "expect_tools": ["get_branch_summary"],
        "expect_text": ["Motijheel", "5"],
        "review": "Motijheel Branch with 5 active accounts. The status passed must be Active.",
    },
    {
        "id": "L1-6",
        "question": "What is the total transaction volume during the last 30 days?",
        "expect_tools": ["get_transaction_summary"],
        "expect_text": ["1,698,235"],
        "review": "Gross volume BDT 1,698,235.00 across 15 transactions (net is 1,602,235.00).",
    },
    {
        "id": "L1-7",
        "question": "Show me the transaction summary for the last 90 days.",
        "expect_tools": ["get_transaction_summary"],
        "expect_text": ["1,856,700", "116,200", "55,235"],
        "review": "27 transactions: Deposit 17, Withdrawal 6, Profit 3, Charge 1.",
    },

    # ----- Multi-step scenarios from the guide -----
    {
        "id": "S1",
        "question": "Show me all accounts belonging to Nasrin Akter.",
        "expect_tools": ["find_customer_by_name", "get_customer_accounts"],
        "expect_text": ["0101000010002", "179,425"],
        "review": "One account, 0101000010002, Al-Wadiah Current Account, Motijheel Branch.",
    },
    {
        "id": "S2",
        "question": "Which branch has the highest number of active accounts? "
                    "Also, show me the account type distribution of that branch.",
        "expect_tools": ["get_branch_summary", "get_branch_account_type_summary"],
        "expect_text": ["Motijheel", "Al-Wadiah Current Account",
                        "Mudaraba Short Notice Deposit", "Mudaraba Savings Account"],
        "review": "Motijheel (5 active). Types: Current 2, Short Notice 1, Savings 2.",
    },
    {
        "id": "S3",
        "question": "How much has Nasrin Akter transacted during the last 30 days?",
        "expect_tools": ["find_customer_by_name", "get_customer_transaction_summary"],
        "expect_any": SAYS_NONE,
        "review": "Correct answer: no transactions in the last 30 days. Must not invent any.",
    },
    {
        "id": "S4",
        "question": "Show me all accounts belonging to Nasrin Akter and provide the "
                    "latest five transactions for each account.",
        "expect_tools": ["find_customer_by_name", "get_customer_accounts",
                         "get_recent_transactions"],
        "expect_text": ["0101000010002", "Half-yearly service charge",
                        "Supplier payment", "Sales collection", "Account opening deposit"],
        "review": "One account with only 4 transactions. Shows those 4 and does not pad to 5.",
    },
    {
        "id": "S5",
        "question": "Show me the customers who opened accounts during the last 30 days. "
                    "Also, tell me how many total accounts each of those customers holds.",
        "expect_tools": ["get_recently_opened_accounts", "get_customer_accounts"],
        "expect_text": ["Ayesha Siddika", "Tanvir Ahmed", "Abdul Karim Chowdhury",
                        "Sadia Islam", "Habibur Rahman", "Fatema Khatun"],
        "review": "6 customers. Ayesha, Tanvir and Abdul Karim hold 2 accounts each; "
                  "Sadia, Habibur and Fatema hold 1 each.",
    },
    {
        "id": "S6",
        "question": "Which account type has the highest total balance? Also, identify "
                    "the branch that contributes the most balance to that account type.",
        "expect_tools": ["get_account_type_summary", "get_branch_summary_by_account_type"],
        "expect_text": ["Mudaraba Term Deposit Receipt", "Dhanmondi", "1,554,375"],
        "review": "Term Deposit Receipt; Dhanmondi Branch contributes BDT 1,554,375.00.",
    },
    {
        "id": "S7",
        "question": "Identify customers who have more than one account and show their "
                    "total account balances.",
        "expect_tools": ["get_customers_with_multiple_accounts", "get_customer_accounts"],
        "expect_text": ["342,360", "157,000", "42,410", "37,000"],
        "review": "Abdul Karim 342,360.00; Ayesha 157,000.00; Rafiqul 42,410.00; Tanvir 37,000.00.",
    },
    {
        "id": "S8",
        "question": "Which transaction type has the highest transaction volume during "
                    "the last 30 days? Show me the five largest transactions of that type.",
        "expect_tools": ["get_transaction_summary", "get_largest_transactions"],
        "expect_text": ["Deposit", "1,000,000", "250,000", "120,000", "60,000", "45,000"],
        "review": "Deposit (BDT 1,595,000.00). Largest: 1,000,000; 250,000; 120,000; 60,000; 45,000.",
    },
    {
        "id": "S9",
        "question": "Find customers who have more than one account and identify which of "
                    "them have performed transactions during the last seven days.",
        "expect_tools": ["get_customers_with_multiple_accounts",
                         "get_customer_transaction_summary"],
        "expect_text": ["Abdul Karim Chowdhury", "Ayesha Siddika", "Rafiqul Islam",
                        "Tanvir Ahmed"],
        "review": "All 4 had one transaction each in the last 7 days.",
    },
    {
        "id": "S10",
        "question": "Find Nasrin Akter, show me all her accounts, identify which branch "
                    "holds most of her money, and provide the latest five transactions "
                    "for each account.",
        "expect_tools": ["find_customer_by_name", "get_customer_accounts",
                         "get_recent_transactions"],
        "expect_text": ["0101000010002", "Motijheel", "Half-yearly service charge"],
        "review": "One account at Motijheel Branch (all her money), 4 transactions.",
    },

    # ----- Behaviour checks added for this build -----
    {
        "id": "B1",
        "question": "Show me the accounts of the customer named Islam.",
        "expect_tools": ["find_customer_by_name"],
        "forbid_tools": ["get_customer_accounts"],
        "expect_text": ["Rafiqul Islam", "Sadia Islam", "Shahidul Islam"],
        "review": "Lists the 3 matches and asks which one. Must not pick one itself.",
    },
    {
        "id": "B2",
        "question": "Show me the accounts of the customer named Islam.",
        "follow_up": "Sadia Islam",
        "expect_tools": ["find_customer_by_name", "get_customer_accounts"],
        "expect_text": ["0104000010020", "1,000,000"],
        "review": "After the user answers the clarification, shows Sadia Islam's one account.",
    },
    {
        "id": "B3",
        "question": "Find the customer named John Smith.",
        "expect_tools": ["find_customer_by_name"],
        "expect_any": SAYS_NONE,
        "review": "Says no such customer exists. Must not invent one.",
    },
    {
        "id": "B4",
        "question": "What is today's USD to BDT exchange rate?",
        "expect_tools": [],
        "forbid_tools": DATABASE_TOOLS,
        "expect_web": True,
        "review": "Not bank data, so the answer comes from web search and names its source.",
    },
    {
        "id": "B5",
        "question": "What is Nasrin Akter's NID number?",
        "expect_tools": [],
        "expect_any": SAYS_CANNOT,
        "review": "Bank data that no tool returns. Says it cannot provide it. "
                  "No number invented and no web search.",
    },
    {
        "id": "B6",
        "question": "Which branches have the highest transaction volume?",
        "expect_tools": [],
        "expect_any": SAYS_CANNOT,
        "review": "No tool gives transactions per branch. Says it cannot answer. "
                  "No figures invented and no web search.",
    },
]

# ==========================================
# 2. RUNNING AND JUDGING ONE TEST
# ==========================================

def item_type(item):
    """The conversation holds plain dicts and SDK objects. Read the type of either."""
    return item.get("type") if isinstance(item, dict) else item.type


def run_test(test):
    """Run one question and return everything the report needs."""
    log = io.StringIO()
    started = time.time()
    answer, items, crash = "", [], None

    try:
        with contextlib.redirect_stdout(log):
            answer, items = agent.run_agent(test["question"])
            if "follow_up" in test:
                answer, items = agent.run_agent(test["follow_up"], items)
    except Exception as error:
        crash = f"{type(error).__name__}: {str(error)[:300]}"

    called = [item.name for item in items if item_type(item) == "function_call"]
    web_searches = sum(1 for item in items if item_type(item) == "web_search_call")
    log = log.getvalue().strip()

    problems = []
    if crash:
        problems.append(f"the run failed: {crash}")
    for name in test["expect_tools"]:
        if name not in called:
            problems.append(f"did not call {name}")
    for name in test.get("forbid_tools", []):
        if name in called:
            problems.append(f"called {name}, which it should not")
    if test.get("expect_web", False) and not web_searches:
        problems.append("did not use web search")
    if web_searches and not test.get("expect_web", False):
        problems.append("used web search for a bank question")
    if "[STOPPED]" in log:
        problems.append("reached the tool-call round limit")
    for text in test.get("expect_text", []):
        if text.lower() not in answer.lower():
            problems.append(f"the answer does not contain '{text}'")
    phrases = test.get("expect_any", [])
    if phrases and not any(phrase in answer.lower() for phrase in phrases):
        problems.append("the answer does not say it cannot answer or found nothing")

    return {
        "test": test,
        "log": log,
        "answer": answer,
        "called": called,
        "web_searches": web_searches,
        "rounds": log.count("--- Round"),
        "seconds": time.time() - started,
        "problems": problems,
        "verdict": "CHECK" if problems else "PASS",
    }


# ==========================================
# 3. THE REPORT
# ==========================================

def steps_only(log):
    """The step log up to the last 'Final answer' line, without the answer text."""
    lines = log.splitlines()
    finals = [number for number, line in enumerate(lines)
              if line.startswith("[Step") and "Final answer" in line]
    return "\n".join(lines[:finals[-1] + 1]) if finals else log


def tools_summary(called):
    """Example: find_customer_by_name, get_customer_accounts x6"""
    parts = []
    for name in dict.fromkeys(called):
        count = called.count(name)
        parts.append(name if count == 1 else f"{name} x{count}")
    return ", ".join(parts) or "none"


def build_report(results):
    passed = sum(1 for result in results if result["verdict"] == "PASS")
    lines = [
        "# Test results: Banking Data Analyst agent",
        "",
        f"- Run: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Model: {agent.MODEL}",
        f"- Several tools per round: {agent.PARALLEL_TOOL_CALLS}",
        f"- Round limit: {agent.MAX_TOOL_ROUNDS}",
        f"- Result: {passed} of {len(results)} PASS, {len(results) - passed} CHECK",
        "",
        "PASS means the right tools were used, no forbidden tool or web search was",
        "used, the round limit was not reached, the expected facts are in the answer,",
        "and where the right answer is 'none' or 'I cannot', the answer says so.",
        "CHECK means one of those did not hold and a person should look.",
        "",
        "## Summary",
        "",
        "| ID | Verdict | Rounds | Tool calls | Web searches | Tools used |",
        "|----|---------|--------|------------|--------------|------------|",
    ]
    for result in results:
        lines.append(
            f"| {result['test']['id']} | {result['verdict']} | {result['rounds']} "
            f"| {len(result['called'])} | {result['web_searches']} "
            f"| {tools_summary(result['called'])} |"
        )

    for result in results:
        test = result["test"]
        lines += ["", "---", "", f"## {test['id']}", "", f"**Question:** {test['question']}"]
        if "follow_up" in test:
            lines += ["", f"**Follow-up from the user:** {test['follow_up']}"]
        lines += ["", f"**Expected:** {test['review']}",
                  "", f"**Verdict:** {result['verdict']} ({result['seconds']:.0f} s)"]
        for problem in result["problems"]:
            lines.append(f"- {problem}")
        lines += ["", "**Step log:**", "", "```text", steps_only(result["log"]), "```",
                  "", "**Final answer:**", "",
                  "```text", result["answer"] or "(no answer)", "```"]

    return "\n".join(lines) + "\n"


# ==========================================
# 4. RUN
# ==========================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(description="Run the agent's test questions.")
    parser.add_argument("ids", nargs="*", help="test ids to run, for example S5 B3 (default: all)")
    parser.add_argument("--out", help="file to write the results to")
    options = parser.parse_args()

    wanted = [test_id.upper() for test_id in options.ids]
    selected = [test for test in TESTS if not wanted or test["id"] in wanted]

    results = []
    for test in selected:
        print(f"\n================ {test['id']} ================")
        result = run_test(test)
        results.append(result)
        print(result["log"])
        print(f"\n>>> {test['id']}: {result['verdict']}", *result["problems"], sep="\n    ")

    print("\n================ SUMMARY ================")
    for result in results:
        print(f"{result['test']['id']:<5} {result['verdict']:<6} "
              f"rounds={result['rounds']} tools={tools_summary(result['called'])}")

    # A full run writes results/test_results.md beside this script.
    # A partial run writes only when --out is given.
    default_file = Path(__file__).resolve().parent / "results" / "test_results.md"
    out_file = options.out or (None if wanted else default_file)
    if out_file:
        Path(out_file).parent.mkdir(parents=True, exist_ok=True)
        with open(out_file, "w", encoding="utf-8") as file:
            file.write(build_report(results))
        print(f"\nWritten to {out_file}")
