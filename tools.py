"""The 13 predefined banking tools.

Rules every tool follows:
- The SQL is a fixed string. Values reach it only as %s parameters.
- No tool accepts SQL, and no tool writes to the database.
- Inputs are validated first. A bad input raises ValueError with a plain message.
- The result is a dict that can be turned into JSON for the model.
"""
from db import run_query

# ==========================================
# 1. INPUT VALIDATION
# ==========================================

STATUSES = ["Active", "Dormant", "Closed", "All"]
TXN_TYPES = ["Deposit", "Withdrawal", "Profit", "Charge", "Transfer"]

MAX_DAYS = 3650
MAX_LIMIT = 50
MAX_ID = 2147483647     # largest SQL Server INT

# Stated inside the balance summaries, so the model does not read more into
# a result than it holds
BALANCES_ONLY = (
    "Accounts and balances only. This result holds no transactions and "
    "says nothing about transaction volume."
)


def _number(value, name, low, high):
    """Return value if it is a whole number from low to high."""
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name} must be a whole number between {low} and {high}")
    return value


def _choice(value, name, choices):
    """Return the allowed word that matches value, in any letter case."""
    for choice in choices:
        if isinstance(value, str) and value.strip().lower() == choice.lower():
            return choice
    raise ValueError(f"{name} must be one of: {', '.join(choices)}")


def _listing(key, rows, empty_message, **inputs):
    """Standard shape of a list result: the inputs, a count, the rows."""
    result = {**inputs, "count": len(rows), key: rows}
    if not rows:
        result["message"] = empty_message
    return result


def _transaction_totals(rows):
    """Overall totals for a per-type transaction summary."""
    return {
        "total_transactions": sum(row["number_of_transactions"] for row in rows),
        "total_net_amount": sum(row["net_amount"] for row in rows),
        "total_gross_volume": sum(row["gross_volume"] for row in rows),
    }


# ==========================================
# 2. OUR TOOLS
# ==========================================

# Tool 1: Bank overview
def get_bank_overview():
    rows = run_query("""
        SELECT (SELECT COUNT(*) FROM dbo.Customers)    AS total_customers,
               (SELECT COUNT(*) FROM dbo.Branches)     AS total_branches,
               (SELECT COUNT(*) FROM dbo.Accounts)     AS total_accounts,
               (SELECT COUNT(*) FROM dbo.AccountTypes) AS total_account_types
    """)
    return rows[0]


# Tool 2: Find a customer by full or partial name
def find_customer_by_name(name):
    if not isinstance(name, str) or not 2 <= len(name.strip()) <= 100:
        raise ValueError("name must be text of 2 to 100 characters")
    name = name.strip()
    if any(character in name for character in "%_[]"):
        raise ValueError("name must not contain the characters % _ [ ]")

    rows = run_query("""
        SELECT CustomerId AS customer_id, FullName AS customer_name,
               District AS district, CreatedDate AS registration_date
        FROM dbo.Customers
        WHERE FullName LIKE %s
        ORDER BY FullName
    """, ("%" + name + "%",))

    result = _listing("customers", rows, "No customer found with that name.")
    if len(rows) > 1:
        result["note"] = "More than one customer matches. Ask the user which one they mean."
    return result


# Tool 3: All accounts of one customer
def get_customer_accounts(customer_id):
    _number(customer_id, "customer_id", 1, MAX_ID)

    rows = run_query("""
        SELECT a.AccountNo AS account_no, t.TypeName AS account_type,
               b.BranchName AS branch_name, a.OpenedDate AS opening_date,
               a.Status AS status, a.Balance AS current_balance
        FROM dbo.Accounts a
        JOIN dbo.AccountTypes t ON t.AccountTypeId = a.AccountTypeId
        JOIN dbo.Branches b ON b.BranchId = a.BranchId
        WHERE a.CustomerId = %s
        ORDER BY a.OpenedDate
    """, (customer_id,))

    return _listing(
        "accounts", rows, "No accounts found for this customer_id.",
        customer_id=customer_id,
        total_balance=sum(row["current_balance"] for row in rows),
    )


# Tool 4: Accounts opened in the last N days
def get_recently_opened_accounts(days, status="All"):
    _number(days, "days", 1, MAX_DAYS)
    status = _choice(status, "status", STATUSES)

    rows = run_query("""
        SELECT a.AccountNo AS account_no, c.CustomerId AS customer_id,
               c.FullName AS customer_name, b.BranchName AS branch_name,
               t.TypeName AS account_type, a.OpenedDate AS opening_date,
               a.Status AS status, a.Balance AS current_balance
        FROM dbo.Accounts a
        JOIN dbo.Customers c ON c.CustomerId = a.CustomerId
        JOIN dbo.Branches b ON b.BranchId = a.BranchId
        JOIN dbo.AccountTypes t ON t.AccountTypeId = a.AccountTypeId
        WHERE a.OpenedDate >= DATEADD(DAY, %s, CAST(GETDATE() AS date))
          AND (%s = 'All' OR a.Status = %s)
        ORDER BY a.OpenedDate DESC
    """, (-days, status, status))

    return _listing(
        "accounts", rows, "No accounts were opened in this period with this status.",
        days=days, status=status,
        total_balance=sum(row["current_balance"] for row in rows),
    )


# Tool 5: Accounts and balances per account type
def get_account_type_summary(status="All"):
    status = _choice(status, "status", STATUSES)

    rows = run_query("""
        SELECT t.AccountTypeId AS account_type_id, t.TypeName AS account_type,
               COUNT(*) AS number_of_accounts, SUM(a.Balance) AS total_balance,
               CAST(AVG(a.Balance) AS DECIMAL(18,2)) AS average_balance
        FROM dbo.Accounts a
        JOIN dbo.AccountTypes t ON t.AccountTypeId = a.AccountTypeId
        WHERE (%s = 'All' OR a.Status = %s)
        GROUP BY t.AccountTypeId, t.TypeName
        ORDER BY total_balance DESC
    """, (status, status))

    return _listing(
        "account_types", rows, "No accounts found with this status.",
        status=status, scope=BALANCES_ONLY,
    )


# Tool 6: Accounts and balances per branch
def get_branch_summary(status="All"):
    status = _choice(status, "status", STATUSES)

    rows = run_query("""
        SELECT b.BranchId AS branch_id, b.BranchName AS branch_name, b.City AS city,
               COUNT(*) AS number_of_accounts, SUM(a.Balance) AS total_balance
        FROM dbo.Accounts a
        JOIN dbo.Branches b ON b.BranchId = a.BranchId
        WHERE (%s = 'All' OR a.Status = %s)
        GROUP BY b.BranchId, b.BranchName, b.City
        ORDER BY number_of_accounts DESC, total_balance DESC
    """, (status, status))

    return _listing(
        "branches", rows, "No accounts found with this status.",
        status=status, scope=BALANCES_ONLY,
    )


# Tool 7: Account types inside one branch
def get_branch_account_type_summary(branch_id, status="All"):
    _number(branch_id, "branch_id", 1, MAX_ID)
    status = _choice(status, "status", STATUSES)

    rows = run_query("""
        SELECT t.AccountTypeId AS account_type_id, t.TypeName AS account_type,
               COUNT(*) AS number_of_accounts, SUM(a.Balance) AS total_balance,
               CAST(AVG(a.Balance) AS DECIMAL(18,2)) AS average_balance
        FROM dbo.Accounts a
        JOIN dbo.AccountTypes t ON t.AccountTypeId = a.AccountTypeId
        WHERE a.BranchId = %s
          AND (%s = 'All' OR a.Status = %s)
        GROUP BY t.AccountTypeId, t.TypeName
        ORDER BY total_balance DESC
    """, (branch_id, status, status))

    return _listing(
        "account_types", rows,
        "No accounts found for this branch_id and status. Check the id with get_branch_summary.",
        branch_id=branch_id, status=status, scope=BALANCES_ONLY,
    )


# Tool 8: One customer's transactions per type
def get_customer_transaction_summary(customer_id, days):
    _number(customer_id, "customer_id", 1, MAX_ID)
    _number(days, "days", 1, MAX_DAYS)

    rows = run_query("""
        SELECT x.TxnType AS transaction_type, COUNT(*) AS number_of_transactions,
               SUM(x.Amount) AS net_amount, SUM(ABS(x.Amount)) AS gross_volume
        FROM dbo.Transactions x
        JOIN dbo.Accounts a ON a.AccountId = x.AccountId
        WHERE a.CustomerId = %s
          AND x.TxnDate >= DATEADD(DAY, %s, CAST(GETDATE() AS date))
        GROUP BY x.TxnType
        ORDER BY gross_volume DESC
    """, (customer_id, -days))

    return _listing(
        "transaction_types", rows, "No transactions found for this customer in this period.",
        customer_id=customer_id, days=days, **_transaction_totals(rows),
    )


# Tool 9: Latest transactions of one account
def get_recent_transactions(account_no, days, limit=5):
    if not isinstance(account_no, str) or not account_no.isdigit() or len(account_no) > 16:
        raise ValueError("account_no must be 1 to 16 digits")
    _number(days, "days", 1, MAX_DAYS)
    _number(limit, "limit", 1, MAX_LIMIT)

    rows = run_query("""
        SELECT TOP (%s) x.TxnDate AS transaction_date, x.TxnType AS transaction_type,
               x.Amount AS amount, x.Narration AS narration
        FROM dbo.Transactions x
        JOIN dbo.Accounts a ON a.AccountId = x.AccountId
        WHERE a.AccountNo = %s
          AND x.TxnDate >= DATEADD(DAY, %s, CAST(GETDATE() AS date))
        ORDER BY x.TxnDate DESC
    """, (limit, account_no, -days))

    # Nothing found: tell an unknown account apart from a quiet one
    if not rows and not run_query(
        "SELECT AccountId AS account_id FROM dbo.Accounts WHERE AccountNo = %s",
        (account_no,),
    ):
        raise ValueError(
            "No account has this account number. "
            "Get account numbers from get_customer_accounts."
        )

    return _listing(
        "transactions", rows,
        "This account has no transactions in this period.",
        account_no=account_no, days=days,
    )


# Tool 10: Bank-wide transactions per type
def get_transaction_summary(days):
    _number(days, "days", 1, MAX_DAYS)

    rows = run_query("""
        SELECT TxnType AS transaction_type, COUNT(*) AS number_of_transactions,
               SUM(Amount) AS net_amount, SUM(ABS(Amount)) AS gross_volume
        FROM dbo.Transactions
        WHERE TxnDate >= DATEADD(DAY, %s, CAST(GETDATE() AS date))
        GROUP BY TxnType
        ORDER BY gross_volume DESC
    """, (-days,))

    return _listing(
        "transaction_types", rows, "No transactions found in this period.",
        days=days,
        scope="All customers together. This result cannot show which customer "
              "transacted. For one customer, call get_customer_transaction_summary.",
        **_transaction_totals(rows),
    )


# Tool 11: Branches holding one account type
def get_branch_summary_by_account_type(account_type_id):
    _number(account_type_id, "account_type_id", 1, MAX_ID)

    rows = run_query("""
        SELECT b.BranchId AS branch_id, b.BranchName AS branch_name, b.City AS city,
               COUNT(*) AS number_of_accounts, SUM(a.Balance) AS total_balance
        FROM dbo.Accounts a
        JOIN dbo.Branches b ON b.BranchId = a.BranchId
        WHERE a.AccountTypeId = %s
        GROUP BY b.BranchId, b.BranchName, b.City
        ORDER BY total_balance DESC
    """, (account_type_id,))

    return _listing(
        "branches", rows,
        "No accounts found for this account_type_id. Check the id with get_account_type_summary.",
        account_type_id=account_type_id, scope=BALANCES_ONLY,
    )


# Tool 12: Customers holding several accounts
def get_customers_with_multiple_accounts(min_accounts=2):
    _number(min_accounts, "min_accounts", 2, 50)

    rows = run_query("""
        SELECT c.CustomerId AS customer_id, c.FullName AS customer_name,
               COUNT(*) AS number_of_accounts
        FROM dbo.Customers c
        JOIN dbo.Accounts a ON a.CustomerId = c.CustomerId
        GROUP BY c.CustomerId, c.FullName
        HAVING COUNT(*) >= %s
        ORDER BY number_of_accounts DESC, c.FullName
    """, (min_accounts,))

    return _listing(
        "customers", rows, "No customer holds that many accounts.",
        min_accounts=min_accounts,
    )


# Tool 13: Largest transactions of one type
def get_largest_transactions(days, txn_type, limit=5):
    _number(days, "days", 1, MAX_DAYS)
    txn_type = _choice(txn_type, "txn_type", TXN_TYPES)
    _number(limit, "limit", 1, MAX_LIMIT)

    rows = run_query("""
        SELECT TOP (%s) x.TxnDate AS transaction_date, x.TxnType AS transaction_type,
               x.Amount AS amount, x.Narration AS narration,
               a.AccountNo AS account_no, c.FullName AS customer_name
        FROM dbo.Transactions x
        JOIN dbo.Accounts a ON a.AccountId = x.AccountId
        JOIN dbo.Customers c ON c.CustomerId = a.CustomerId
        WHERE x.TxnType = %s
          AND x.TxnDate >= DATEADD(DAY, %s, CAST(GETDATE() AS date))
        ORDER BY ABS(x.Amount) DESC
    """, (limit, txn_type, -days))

    return _listing(
        "transactions", rows, "No transactions of this type found in this period.",
        days=days, txn_type=txn_type,
    )


# ==========================================
# 3. TOOL DEFINITIONS FOR THE LLM
# ==========================================

def _definition(name, description, properties):
    """One function definition in the OpenAI Responses API format, with strict mode on.

    Strict mode needs every parameter listed in "required", so each
    description says which value to pass when the user gives none.
    """
    return {
        "type": "function",
        "name": name,
        "description": description,
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
        "strict": True,
    }


# Parameters shared by several tools
DAYS = {
    "type": "integer",
    "description": "How many days back to look, 1 to 3650.",
}
STATUS = {
    "type": "string",
    "enum": STATUSES,
    "description": "Account status filter. Use 'All' unless the user names a status.",
}
LIMIT = {
    "type": "integer",
    "description": "Maximum rows to return, 1 to 50. Use 5 unless the user gives a number.",
}
CUSTOMER_ID = {
    "type": "integer",
    "description": "Customer id, as returned by find_customer_by_name or another tool.",
}

AMOUNTS_NOTE = (
    "gross_volume is the total value transacted (every amount counted as positive). "
    "net_amount is money in minus money out."
)

tools = [

    _definition(
        "get_bank_overview",
        "Get the bank's headline counts: total customers, branches, accounts "
        "and account types.",
        {},
    ),

    _definition(
        "find_customer_by_name",
        "Find customers by full or partial name. Returns customer_id, name, "
        "district and registration date for every match. Use this first when "
        "the user names a customer, to get the customer_id.",
        {
            "name": {
                "type": "string",
                "description": "Full or partial customer name, for example 'Nasrin'.",
            },
        },
    ),

    _definition(
        "get_customer_accounts",
        "List every account of one customer: account number, account type, "
        "branch, opening date, status and current balance, plus the number of "
        "accounts and their total balance.",
        {"customer_id": CUSTOMER_ID},
    ),

    _definition(
        "get_recently_opened_accounts",
        "List accounts opened within the last N days, newest first, with the "
        "customer_id and name, branch, account type, status and balance. "
        "Use for questions about new or recently opened accounts.",
        {"days": DAYS, "status": STATUS},
    ),

    _definition(
        "get_account_type_summary",
        "Bank-wide summary of all customers' accounts by account type: "
        "account_type_id, number of accounts, total balance and average "
        "balance, highest total balance first.",
        {"status": STATUS},
    ),

    _definition(
        "get_branch_summary",
        "Bank-wide summary of all customers' accounts by branch: branch_id, "
        "branch name, city, number of accounts and total balance, most "
        "accounts first. It says nothing about one customer.",
        {"status": STATUS},
    ),

    _definition(
        "get_branch_account_type_summary",
        "Show the account type distribution inside one branch: number of "
        "accounts, total balance and average balance per account type.",
        {
            "branch_id": {
                "type": "integer",
                "description": "Branch id, as returned by get_branch_summary.",
            },
            "status": STATUS,
        },
    ),

    _definition(
        "get_customer_transaction_summary",
        "Summarize one customer's transactions over the last N days, per "
        "transaction type, with overall totals. " + AMOUNTS_NOTE + " Use it "
        "to see how much a customer transacted or whether they were active.",
        {"customer_id": CUSTOMER_ID, "days": DAYS},
    ),

    _definition(
        "get_recent_transactions",
        "List the latest transactions of one account, newest first: date, "
        "type, amount and narration.",
        {
            "account_no": {
                "type": "string",
                "description": "Account number, as returned by get_customer_accounts.",
            },
            "days": {
                "type": "integer",
                "description": (
                    "How many days back to look, 1 to 3650. If the user asks for "
                    "the latest transactions without a period, use 3650."
                ),
            },
            "limit": LIMIT,
        },
    ),

    _definition(
        "get_transaction_summary",
        "Get the bank's overall transaction totals for the last N days, per "
        "transaction type: number of transactions, net amount and gross "
        "volume. Use it for the bank's total transaction volume and to "
        "compare transaction types. For one customer's transactions, use "
        "get_customer_transaction_summary instead. " + AMOUNTS_NOTE,
        {"days": DAYS},
    ),

    _definition(
        "get_branch_summary_by_account_type",
        "For one account type, show how its accounts and balance are spread "
        "across branches, highest balance first.",
        {
            "account_type_id": {
                "type": "integer",
                "description": "Account type id, as returned by get_account_type_summary.",
            },
        },
    ),

    _definition(
        "get_customers_with_multiple_accounts",
        "List customers who hold at least a given number of accounts: "
        "customer_id, name and number of accounts. It does not return "
        "balances; use get_customer_accounts for those.",
        {
            "min_accounts": {
                "type": "integer",
                "description": (
                    "Smallest number of accounts a customer must hold, 2 to 50. "
                    "Use 2 for 'more than one account'."
                ),
            },
        },
    ),

    _definition(
        "get_largest_transactions",
        "List the largest transactions of one transaction type over the last "
        "N days, largest first, with the account number and customer name.",
        {
            "days": DAYS,
            "txn_type": {
                "type": "string",
                "enum": TXN_TYPES,
                "description": "Transaction type to rank.",
            },
            "limit": LIMIT,
        },
    ),
]


# ==========================================
# 4. TOOL LOOKUP
# ==========================================

available_functions = {
    "get_bank_overview": get_bank_overview,
    "find_customer_by_name": find_customer_by_name,
    "get_customer_accounts": get_customer_accounts,
    "get_recently_opened_accounts": get_recently_opened_accounts,
    "get_account_type_summary": get_account_type_summary,
    "get_branch_summary": get_branch_summary,
    "get_branch_account_type_summary": get_branch_account_type_summary,
    "get_customer_transaction_summary": get_customer_transaction_summary,
    "get_recent_transactions": get_recent_transactions,
    "get_transaction_summary": get_transaction_summary,
    "get_branch_summary_by_account_type": get_branch_summary_by_account_type,
    "get_customers_with_multiple_accounts": get_customers_with_multiple_accounts,
    "get_largest_transactions": get_largest_transactions,
}
