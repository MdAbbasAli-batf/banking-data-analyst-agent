"""Checks the build without calling the model (no OpenAI key needed).

Run it after scripts/setup_db.sh:

    python tests/check_build.py

It checks the database connection, that the login is read-only, every tool
against the seed data, empty results, input validation, and that the tool
definitions match the tool functions.

The expected numbers assume a freshly loaded database. If "last 30 days"
checks fail some days after setup, run scripts/setup_db.sh again.
"""
import inspect
import json
import sys
from pathlib import Path

# The agent's modules (agent.py, tools.py, db.py) are in the project root, one
# folder up. This lets the script run from any folder.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tools as T              # noqa: E402
from db import run_query       # noqa: E402

results = {"PASS": 0, "FAIL": 0}


def check(label, condition, detail=""):
    verdict = "PASS" if condition else "FAIL"
    results[verdict] += 1
    print(f"[{verdict}] {label}" + (f"  -> {detail}" if detail and not condition else ""))


def refused(sql):
    """True when the database refuses the statement for lack of permission."""
    try:
        run_query(sql)
    except Exception as error:
        return "permission" in str(error).lower()
    return False


def rejects(function, *arguments):
    """True when the tool refuses the input before any query runs."""
    try:
        function(*arguments)
    except ValueError:
        return True
    return False


# ==========================================
# 1. CONNECTION AND READ-ONLY LOGIN
# ==========================================
print("\n--- 1. Connection and read-only login ---")

try:
    rows = run_query("SELECT COUNT(*) AS n FROM dbo.Customers")
except Exception as error:
    print("[FAIL] Cannot reach the database:", str(error)[:200])
    print("Start it with ./scripts/setup_db.sh and check the DB_ values in .env.")
    sys.exit(1)

check("Connects and reads (20 customers)", rows == [{"n": 20}], rows)

who = run_query("SELECT IS_SRVROLEMEMBER('sysadmin') AS is_admin, "
                "IS_ROLEMEMBER('db_datareader') AS is_reader, "
                "IS_ROLEMEMBER('db_datawriter') AS is_writer, "
                "IS_ROLEMEMBER('db_owner') AS is_owner")[0]
check("Login is a reader only, not an admin, writer or owner",
      who == {"is_admin": 0, "is_reader": 1, "is_writer": 0, "is_owner": 0}, who)

check("UPDATE is refused", refused("UPDATE dbo.Accounts SET Balance = Balance WHERE AccountId = 1"))
check("DELETE is refused", refused("DELETE FROM dbo.Transactions WHERE 1 = 0"))
check("INSERT is refused", refused("INSERT dbo.Branches (BranchCode, BranchName, City) "
                                   "SELECT BranchCode, BranchName, City FROM dbo.Branches WHERE 1 = 0"))
check("CREATE TABLE is refused", refused("CREATE TABLE dbo.ShouldNotExist (Id INT)"))

# ==========================================
# 2. EVERY TOOL AGAINST THE SEED DATA
# ==========================================
print("\n--- 2. The 13 tools against the seed data ---")

called = {}     # tool name -> a result, reused for the JSON check below

r = called["get_bank_overview"] = T.get_bank_overview()
check("1  get_bank_overview: 20 customers, 6 branches, 24 accounts, 5 types",
      r == {"total_customers": 20, "total_branches": 6,
            "total_accounts": 24, "total_account_types": 5}, r)

r = called["find_customer_by_name"] = T.find_customer_by_name("Nasrin Akter")
check("2  find_customer_by_name('Nasrin Akter'): one match, id 2",
      r["count"] == 1 and r["customers"][0]["customer_id"] == 2, r)

r = T.find_customer_by_name("islam")
check("2  find_customer_by_name('islam'): 3 matches and a note to ask the user",
      r["count"] == 3 and "note" in r, r)

r = called["get_customer_accounts"] = T.get_customer_accounts(2)
check("3  get_customer_accounts(2): one account, 0101000010002",
      r["count"] == 1 and r["accounts"][0]["account_no"] == "0101000010002", r)

r = called["get_recently_opened_accounts"] = T.get_recently_opened_accounts(30)
check("4  get_recently_opened_accounts(30): 6 accounts, total 1,465,000.00",
      r["count"] == 6 and str(r["total_balance"]) == "1465000.00",
      (r["count"], str(r["total_balance"])))

r = T.get_recently_opened_accounts(30, "Closed")
check("4  get_recently_opened_accounts(30, 'Closed'): none", r["count"] == 0, r)

r = called["get_account_type_summary"] = T.get_account_type_summary()
top_type = r["account_types"][0]
check("5  get_account_type_summary(): Term Deposit Receipt first, 3,072,500.00",
      r["count"] == 5 and top_type["account_type"] == "Mudaraba Term Deposit Receipt"
      and str(top_type["total_balance"]) == "3072500.00", top_type)

r = called["get_branch_summary"] = T.get_branch_summary("Active")
top_branch = r["branches"][0]
check("6  get_branch_summary('Active'): Motijheel Branch first with 5 accounts",
      top_branch["branch_name"] == "Motijheel Branch"
      and top_branch["number_of_accounts"] == 5, top_branch)

r = called["get_branch_account_type_summary"] = T.get_branch_account_type_summary(
    top_branch["branch_id"], "Active")
check("7  get_branch_account_type_summary(Motijheel, 'Active'): types add up to 5 accounts",
      sum(row["number_of_accounts"] for row in r["account_types"]) == 5, r)

r = called["get_customer_transaction_summary"] = T.get_customer_transaction_summary(1, 3650)
check("8  get_customer_transaction_summary(1, 3650): has transactions and totals",
      r["total_transactions"] > 0
      and r["total_transactions"] == sum(row["number_of_transactions"] for row in r["transaction_types"]), r)

r = called["get_recent_transactions"] = T.get_recent_transactions("0101000010002", 3650, 5)
dates = [row["transaction_date"] for row in r["transactions"]]
check("9  get_recent_transactions(Nasrin's account): 4 transactions, newest first",
      r["count"] == 4 and dates == sorted(dates, reverse=True), r)

r = T.get_recent_transactions("0101000010002", 3650, 2)
check("9  get_recent_transactions(limit=2): returns 2", r["count"] == 2, r["count"])

r = called["get_transaction_summary"] = T.get_transaction_summary(30)
check("10 get_transaction_summary(30): Deposit has the highest gross volume",
      r["transaction_types"][0]["transaction_type"] == "Deposit"
      and r["total_gross_volume"] >= r["total_net_amount"], r)

r = called["get_branch_summary_by_account_type"] = T.get_branch_summary_by_account_type(
    top_type["account_type_id"])
check("11 get_branch_summary_by_account_type(term deposits): Dhanmondi first, sums to the type total",
      r["branches"][0]["branch_name"] == "Dhanmondi Branch"
      and sum(row["total_balance"] for row in r["branches"]) == top_type["total_balance"], r)

r = called["get_customers_with_multiple_accounts"] = T.get_customers_with_multiple_accounts()
check("12 get_customers_with_multiple_accounts(): customers 1, 3, 5, 10",
      sorted(row["customer_id"] for row in r["customers"]) == [1, 3, 5, 10], r)

r = called["get_largest_transactions"] = T.get_largest_transactions(30, "Deposit", 5)
amounts = [row["amount"] for row in r["transactions"]]
check("13 get_largest_transactions(30, 'Deposit', 5): 5 rows, largest first",
      r["count"] == 5 and amounts == sorted(amounts, reverse=True), amounts)

# ==========================================
# 3. EMPTY RESULTS
# ==========================================
print("\n--- 3. Empty results give a message, not an error ---")

for label, r in [
    ("find_customer_by_name('John Smith')", T.find_customer_by_name("John Smith")),
    ("get_customer_accounts(999)", T.get_customer_accounts(999)),
    ("get_customer_transaction_summary(2, 30)", T.get_customer_transaction_summary(2, 30)),
    ("get_recent_transactions(a real account, 1 day)", T.get_recent_transactions("0101000010002", 1)),
    ("get_branch_account_type_summary(99)", T.get_branch_account_type_summary(99)),
    ("get_branch_summary_by_account_type(99)", T.get_branch_summary_by_account_type(99)),
    ("get_customers_with_multiple_accounts(10)", T.get_customers_with_multiple_accounts(10)),
]:
    check(label, r["count"] == 0 and "message" in r, r)

# ==========================================
# 4. INPUT VALIDATION
# ==========================================
print("\n--- 4. Bad input is refused before any query runs ---")

check("days = 0", rejects(T.get_transaction_summary, 0))
check("days = 99999", rejects(T.get_transaction_summary, 99999))
check("days = '30' (text)", rejects(T.get_transaction_summary, "30"))
check("status = 'Open'", rejects(T.get_branch_summary, "Open"))
check("customer_id = -1", rejects(T.get_customer_accounts, -1))
check("account_no = '12; DROP TABLE x'", rejects(T.get_recent_transactions, "12; DROP TABLE x", 30))
check("name = '%'", rejects(T.find_customer_by_name, "%"))
check("name = 'a%b'", rejects(T.find_customer_by_name, "a%b"))
check("name = 'x' (too short)", rejects(T.find_customer_by_name, "x"))
check("limit = 1000", rejects(T.get_recent_transactions, "0101000010002", 30, 1000))
check("txn_type = 'Refund'", rejects(T.get_largest_transactions, 30, "Refund", 5))
check("min_accounts = 1", rejects(T.get_customers_with_multiple_accounts, 1))
check("account_no that does not exist ('001')", rejects(T.get_recent_transactions, "001", 30))

r = T.find_customer_by_name("x' OR '1'='1")
check("A quote in a name is treated as text, not SQL (no match)", r["count"] == 0, r)
check("status accepts any letter case ('active')",
      T.get_branch_summary("active")["status"] == "Active")

# ==========================================
# 5. DEFINITIONS AND JSON
# ==========================================
print("\n--- 5. Tool definitions and JSON output ---")

names = [definition["name"] for definition in T.tools]
check("13 definitions, and the same 13 names in available_functions",
      len(names) == 13 and sorted(names) == sorted(T.available_functions), names)

for definition in T.tools:
    parameters = definition["parameters"]
    function = T.available_functions[definition["name"]]
    check(f"{definition['name']}: strict, and its parameters match the function",
          definition["strict"] is True
          and parameters["additionalProperties"] is False
          and parameters["required"] == list(parameters["properties"])
          == list(inspect.signature(function).parameters))

check("Every tool was called above", sorted(called) == sorted(names),
      sorted(set(names) - set(called)))

try:
    for result in called.values():
        json.dumps(result, default=str)
    check("Every tool result can be sent to the model as JSON", True)
except TypeError as error:
    check("Every tool result can be sent to the model as JSON", False, error)

def field_names(value):
    """Every dict key anywhere inside a tool result."""
    if isinstance(value, dict):
        return set(value) | {name for item in value.values() for name in field_names(item)}
    if isinstance(value, list):
        return {name for item in value for name in field_names(item)}
    return set()


personal = [name for name in field_names(list(called.values()))
            if any(word in name.lower() for word in ("nid", "mobile", "phone", "email"))]
check("No tool result has an NID, mobile or email field", not personal, personal)

# ==========================================
# RESULT
# ==========================================
print(f"\n{results['PASS']} passed, {results['FAIL']} failed")
sys.exit(1 if results["FAIL"] else 0)
