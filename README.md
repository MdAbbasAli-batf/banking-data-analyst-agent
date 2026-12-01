# Banking Data Analyst agent

Class 5 practice: one agent that answers a bank manager's questions in plain language. The agent decides which of 13 predefined database tools to call, in what order, and stops when it has the answer. It follows the agent loop from `class-4/agent_looping.py`.

- The **model** runs at OpenAI and is called over the internet through the API.
- The **database** (SQL Server, `BankDemo`) runs on this machine in Docker.
- For questions that are not about the bank's data, the agent can use OpenAI's web search.

## What you need

- Docker Desktop, running (`open -a Docker`).
- The project's Python environment: `<project root>/.venv`.
- An OpenAI API key.

All commands below are run from this folder (`class-5/practice/bank_agent`). `python` means the project's interpreter, `../../../.venv/bin/python`, or activate it once with `source ../../../.venv/bin/activate`.

## Setup

1. **Create `.env`.**
   ```bash
   cp .env.example .env
   ```
   Set `MSSQL_SA_PASSWORD` and `DB_PASSWORD` to two different passwords: at least 12 characters, letters and digits only, with an upper-case letter, a lower-case letter and a digit.

2. **Give it the OpenAI key.** Either export it in the terminal you run the agent from:
   ```bash
   export OPENAI_API_KEY=sk-...
   ```
   or put it on the `OPENAI_API_KEY=` line of `.env`. A key exported in the terminal wins over the one in `.env`.

3. **Install the packages.**
   ```bash
   python -m pip install -r requirements.txt
   ```

4. **Start the database and load the data.**
   ```bash
   ./setup_db.sh
   ```
   It starts the container, runs `../BankDemo_Setup.sql` unchanged, and creates the read-only login. It ends with: `Accounts opened in the last 30 days: 6 (expected 6)`.

5. **Check the build** (no OpenAI key needed).
   ```bash
   python check_build.py
   ```
   Expect `61 passed, 0 failed`.

## Ask questions

```bash
python agent.py
```

Type a question, read the answer, ask another. Type `exit` to stop. The conversation is kept, so you can answer a clarification question from the agent.

A real session (the customer is from the course's demo data):

```text
Banking data analyst | model: gpt-5.4-mini | several tools per round: True

Ask the bank analyst (or type exit): Show me all accounts belonging to Nasrin Akter.

USER: Show me all accounts belonging to Nasrin Akter.
--- Round 1 ---
[Step 1] find_customer_by_name(name='Nasrin Akter')
         -> 1 customers
--- Round 2 ---
[Step 2] get_customer_accounts(customer_id=2)
         -> 1 accounts
[Step 3] Final answer

ASSISTANT: Nasrin Akter has 1 account.

Account number: 0101000010002
Account type: Al-Wadiah Current Account
Branch: Motijheel Branch
Opening date: 2024-06-14
Status: Active
Current balance: BDT 179,425.00

Total across all her accounts: BDT 179,425.00
```

The agent chose both tools itself: the first to turn the name into a customer id, the second to list that customer's accounts. Then the model wrote the reply from those results.

How to read the log:

- **`->`**: what the tool returned. That result is sent back to the model.
- **`ASSISTANT:`**: the model's reply, written from the tool results. The tools return data; the model writes the sentences.
- **Step**: one tool call, or the final answer.
- **Round**: one model reply that asks for tools. A round can hold several steps.
- The agent stops asking for tools after **8 rounds**. It then gives the best answer it can from what it has and says what is missing.

## Settings (`.env`)

| Key | Meaning |
|-----|---------|
| `OPENAI_API_KEY` | Your key. Leave empty if it is exported in the terminal. |
| `OPENAI_MODEL` | Model name. Default `gpt-5.4-mini`. |
| `PARALLEL_TOOL_CALLS` | `true`: the model may ask for several tools in one round. `false`: one tool per round, as in class 4. |
| `MSSQL_SA_PASSWORD` | Database admin password. Used only by Docker and `setup_db.sh`. |
| `DB_HOST`, `DB_PORT`, `DB_NAME` | Where the tools connect. Default `127.0.0.1`, `1433`, `BankDemo`. |
| `DB_USER`, `DB_PASSWORD` | The read-only login the tools use. Default user `bank_reader`. |

`PARALLEL_TOOL_CALLS` changes speed, not answers. With `true`, "accounts of these six customers" is one round of six calls. With `false`, it is six rounds of one call each, which is slower and closer to the 8-round limit.

## Check and test

| Command | What it does | Needs OpenAI |
|---------|--------------|--------------|
| `python check_build.py` | Checks the connection, that the login cannot write, all 13 tools against the seed data, empty results, input validation and the tool definitions. | No |
| `python run_tests.py` | Asks the agent all 23 test questions, one by one, and writes `test_results.md`. | Yes |
| `python run_tests.py S5 B4` | Runs only the named questions and prints them. | Yes |
| `python run_tests.py S5 --out part.md` | Runs the named questions and writes them to a file. | Yes |
| `bash ../research/repeat_runs.sh 4` | Runs every question 4 times and counts the passes. Use it after changing the instructions or a tool description. | Yes |

In `test_results.md`, **PASS** means the right tools were used, web search was used only where it should be, the round limit was not reached, the expected facts are in the answer, and where the right answer is "none" or "I cannot", the answer says so. **CHECK** means a person should look at that answer.

To test the other tool-call setting without editing `.env`, set it for one command:

```bash
PARALLEL_TOOL_CALLS=false python run_tests.py --out test_results_one_tool_per_round.md
```

Saved results from 2026-12-01:

| File | What it holds |
|------|---------------|
| `TEST_REPORT.md` | The written report: what was tested, the result of each scenario, and what was found. |
| `test_results.md` | Step log and answer for all 23 questions, several tools per round. |
| `test_results_one_tool_per_round.md` | The same 23 questions with one tool per round. |

## How it works

### The loop

`agent.py` does this for every question:

1. Send the conversation and the list of tools to the model.
2. If the model asks for tools, run each one, add the results to the conversation, and go to step 1. This is how every tool result reaches the model.
3. If the model answers without asking for a tool, that is the final reply: a friendly, conversational answer written from the tool results. Print it and stop.
4. After 8 rounds of tools, ask once more with tools switched off and print that answer.

Nothing in the code or the instructions says which tools to use for which question. The model works that out from the tool descriptions.

### The files

| File | Job |
|------|-----|
| `agent.py` | System instructions, the agent loop, the step log, the chat prompt. |
| `tools.py` | The 13 tools, their definitions for the model, and the lookup dict. |
| `db.py` | Connects with the values from `.env` and runs one query. |
| `run_tests.py` | The 23 test questions and the results writer. |
| `check_build.py` | The build check that needs no model. |
| `setup_db.sh` | Starts the database container and loads the data. |
| `docker-compose.yml` | The SQL Server container. |
| `create_readonly_user.sql` | Creates the read-only login. |
| `.env.example` | The settings, with placeholder values. |

### The 13 tools

| # | Tool | Inputs | Answers |
|---|------|--------|---------|
| 1 | `get_bank_overview` | none | How many customers, branches, accounts, account types |
| 2 | `find_customer_by_name` | name | Which customers match a name, with their ids |
| 3 | `get_customer_accounts` | customer_id | One customer's accounts and total balance |
| 4 | `get_recently_opened_accounts` | days, status | Accounts opened in the last N days |
| 5 | `get_account_type_summary` | status | Accounts and balances per account type |
| 6 | `get_branch_summary` | status | Accounts and balances per branch |
| 7 | `get_branch_account_type_summary` | branch_id, status | Account types inside one branch |
| 8 | `get_customer_transaction_summary` | customer_id, days | One customer's transactions per type |
| 9 | `get_recent_transactions` | account_no, days, limit | Latest transactions of one account |
| 10 | `get_transaction_summary` | days | The bank's transactions per type |
| 11 | `get_branch_summary_by_account_type` | account_type_id | Which branches hold one account type |
| 12 | `get_customers_with_multiple_accounts` | min_accounts | Customers holding several accounts |
| 13 | `get_largest_transactions` | days, txn_type, limit | Largest transactions of one type |

Two amounts appear in the transaction tools. `gross_volume` counts every amount as positive: it is the total value transacted. `net_amount` is money in minus money out.

"Last N days" counts whole calendar days back from today, the same way the course script's own check does.

### The answer style

The "Final answer" rules in `agent.py` ask for the direct answer first, then a short explanation in warm, plain language. The reply is plain text, because a terminal shows Markdown tables as raw `|---|` lines.

One lesson from testing: the stronger wording of the class examples ("friendly, helpful and conversational") made this model stop early on one multi-step scenario in about a third of its runs. The lighter wording used here did not. `TEST_REPORT.md`, section 6, has the measurements.

### Where an answer comes from

| The question is about | The agent |
|-----------------------|-----------|
| The bank's data, and a tool covers it | Uses the database tools only. |
| The bank's data, and no tool covers it | Says it cannot answer with its tools. It does not guess and does not search the web. |
| Something outside the bank's data (exchange rates, regulations, news) | Uses web search and names its sources. |

One sample question in the practice guide, "Which branches have the highest transaction volume?", is the second case: none of the 13 tools gives transactions per branch.

## Safety choices

- **Read-only login.** The tools connect as `bank_reader`, which can only read. The server refuses any write.
- **Predefined SQL only.** Each tool holds one fixed query. Values reach it as parameters, never as text joined into the SQL. No tool accepts SQL.
- **Inputs are checked first.** Days, ids, limits, statuses and names are validated before a query runs.
- **Secrets stay in `.env`.** No password or key is in the code, the compose file, the logs or the test results. `.env` is git-ignored.
- **The database listens on this machine only** (`127.0.0.1`), not on the network.
- **No personal identifiers.** No tool returns NID, mobile number or email.
- **No bank data in web searches.** The instructions forbid it, and every search query is shown in the step log.
- **Database errors stay local.** The model gets a plain "the database request failed"; the technical detail is printed on your console only.

## Troubleshooting

| Problem | What to do |
|---------|------------|
| `Docker is not running` | Start Docker Desktop: `open -a Docker`, wait for it, run `./setup_db.sh` again. |
| `OPENAI_API_KEY is not set` | Export the key in this terminal, or put it in `.env`. An `export` only works in the terminal where you typed it. |
| The agent says the database request failed | The container is stopped. Run `docker start bankdemo-sql` or `./setup_db.sh`. |
| "Last 30 days" answers look out of date | The seed dates are counted back from the moment the data was loaded. Run `./setup_db.sh` again to reload. |
| `check_build.py` fails on the 30-day checks | Same cause. Run `./setup_db.sh` again. |
| Port 1433 is already in use | Set `DB_PORT=14330` in `.env`, then `docker compose down` and `./setup_db.sh`. |
| SQL Server does not accept logins after you changed `MSSQL_SA_PASSWORD` | The old password is stored in the data volume. Run `docker compose down -v` (this deletes the local database) and `./setup_db.sh`. |
| The API rejects the model name | Set `OPENAI_MODEL` in `.env` to a model your key can use. |

## Stop and clean up

```bash
docker compose stop        # stop the database, keep the data
docker compose start       # start it again
docker compose down -v     # remove the container and delete the data
```

After `down -v`, run `./setup_db.sh` to build the database again.
