# Banking Data Analyst Agent

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![OpenAI Responses API](https://img.shields.io/badge/OpenAI-Responses%20API-412991)
![SQL Server 2022](https://img.shields.io/badge/SQL%20Server-2022-CC2927)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

One AI agent that answers a bank manager's questions in plain language. You ask a question, the agent decides which of 13 predefined database tools to call and in what order, and it stops when it has the answer.

It is a solution to the Class 5 practice of an AI agents course: [the assignment](docs/Practice-guide.pdf). The agent loop is written by hand with the plain `openai` client. No agent framework is used.

```text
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

The agent chose both tools itself: the first to turn the name into a customer id, the second to list that customer's accounts. Then the model wrote the reply from those results. Your dates will differ, because the sample data is dated back from the day you load it.

## Contents

- [How the pieces fit](#how-the-pieces-fit)
- [What you need](#what-you-need): [MacBook](#on-a-macbook), [Windows laptop](#on-a-windows-laptop)
- [Setup](#setup)
- [Ask questions](#ask-questions)
- [Settings](#settings-env)
- [Check and test](#check-and-test)
- [How it works](#how-it-works)
- [Project layout](#project-layout)
- [Safety choices](#safety-choices)
- [Troubleshooting](#troubleshooting)
- [Stop and clean up](#stop-and-clean-up)
- [Using your own SQL Server instead of Docker](#using-your-own-sql-server-instead-of-docker)
- [Credits](#credits)

## How the pieces fit

```mermaid
flowchart LR
    Q([Your question]) --> M[Model at OpenAI]
    M -->|asks for tools| T[agent.py runs the tools]
    T -->|fixed read-only SQL| DB[(BankDemo in SQL Server)]
    DB -->|rows| T
    T -->|results| M
    M -->|has enough| A([Answer in plain language])
```

- The **model** runs at OpenAI and is called over the internet through the API.
- The **database** (SQL Server, `BankDemo`) runs on your machine in Docker. It holds sample data: 20 customers, 6 branches, 24 accounts.
- For questions that are not about the bank's data, the agent can use OpenAI's web search.

## What you need

| You need | Notes |
|----------|-------|
| Git | To clone the repository. |
| Python 3.10 or newer | Built on 3.15. A fresh install was also tested on 3.13. |
| Docker Desktop | Runs SQL Server. Give Docker at least 2 GB of memory. The image takes about 2.2 GB of disk. |
| An OpenAI API key | The model's answers and web searches are billed to your OpenAI account. The default model is `gpt-5.4-mini`. |

How you install these depends on your laptop. Follow the part for yours, then go to [Setup](#setup).

### On a MacBook

1. **Git.** Run `git --version` in Terminal. If Git is missing, macOS offers to install the Command Line Tools. Accept, wait for it to finish, and run the command again.
2. **Python.** Run `python3 --version`. The `python3` that comes with the Command Line Tools is 3.9, which is too old for this project's packages. If yours is below 3.10, install a newer one from [python.org](https://www.python.org/downloads/macos/) or with Homebrew (`brew install python@3.13`). Then use that interpreter by its full name in step 2 of Setup, for example `python3.13 -m venv .venv`.
3. **Docker Desktop.** Download it from [docker.com](https://www.docker.com/products/docker-desktop/). Pick "Apple Silicon" or "Intel chip" to match your Mac: Apple menu, About This Mac, shows which you have. Open Docker Desktop once and wait until it says it is running. From Terminal, `open -a Docker` starts it.
4. **Apple Silicon only (M1 and later): Rosetta.** SQL Server has no ARM build, so Docker runs it under Rosetta emulation. Install Rosetta once:
   ```bash
   softwareupdate --install-rosetta --agree-to-license
   ```
   In Docker Desktop's settings, "Use Rosetta for x86_64/amd64 emulation on Apple Silicon" must be on. It was on by default in the version tested here (4.99). Intel Macs need none of this.

### On a Windows laptop

It needs 64-bit Windows 10 or 11 on an Intel or AMD processor. SQL Server has no ARM build, so a Windows-on-ARM laptop (Snapdragon) is not expected to work.

1. **Install Git, Python and Docker Desktop.** In PowerShell:
   ```powershell
   winget install --id Git.Git -e
   winget install --id Python.Python.3.13 -e
   winget install --id Docker.DockerDesktop -e
   ```
   Or use the installers from [git-scm.com](https://git-scm.com/download/win), [python.org](https://www.python.org/downloads/windows/) and [docker.com](https://www.docker.com/products/docker-desktop/). In the Python installer, tick "Add python.exe to PATH". Docker Desktop uses WSL 2 and may ask you to restart Windows.
2. **Close PowerShell and open a new window**, so it finds the new programs. Check them:
   ```powershell
   git --version
   py --version
   docker --version
   ```
3. **Allow PowerShell to run local scripts.** Windows blocks them by default, and both the Python environment and the database setup are started by scripts. This is a one-time setting for your user:
   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
   ```
4. **Start Docker Desktop** from the Start menu and wait until it says the engine is running.

Use PowerShell for every command in this guide. Where a command differs from the Mac's, both are shown.

If SQL Server is already installed on the laptop, for example with SSMS for another class, it may hold port 1433. If step 4 of Setup says the port is in use, see [Troubleshooting](#troubleshooting).

### On Linux

Follow the Mac commands. Install Python 3.10 or newer and Git from your package manager, and Docker Engine with the Compose plugin. Rosetta does not apply.

### What was tested

Everything was built and run on a MacBook with Apple Silicon (macOS 27, Docker Desktop 4.99), including a setup from a fresh copy with a new Python 3.13 environment and a new database.

The Windows steps were not run on a Windows laptop. What was checked instead: `scripts\setup_db.ps1` was run with PowerShell 7 against Docker on the Mac, with a `.env` saved with Windows line endings, and it passed a compatibility check for Windows PowerShell 5.1. It calls the same database script as the Mac version. If a step fails on your machine, please open an issue.

## Setup

Six steps. Most of the time goes to the first download of the SQL Server image. Run every command in one terminal window: Terminal on a Mac, PowerShell on Windows.

**1. Get the code.**

```bash
git clone https://github.com/MdAbbasAli-batf/banking-data-analyst-agent.git
cd banking-data-analyst-agent
```

All later commands are run from this folder.

**2. Create a Python environment and install the packages.**

Mac:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Windows:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Your prompt now starts with `(.venv)`. Run the activate line again whenever you open a new terminal. On Windows, if `py` is not found, type `python` in its place.

**3. Create your `.env` file.**

```bash
cp .env.example .env
```

Open `.env` in an editor (`nano .env` on a Mac, `notepad .env` on Windows) and set three values.

The two database passwords do not come from anywhere: nobody sends them to you and no script prints them. You invent them now, before the database exists. In step 4 the setup script reads them from `.env` and creates the database with them. The agent later reads the same file, so the two always match and there is nothing to copy afterwards.

- `MSSQL_SA_PASSWORD` and `DB_PASSWORD`: two different passwords that you make up. Each needs at least 12 characters, letters and digits only, with an upper-case letter, a lower-case letter and a digit. This command prints one that fits; run it twice:
  ```bash
  python -c "import secrets; print('Aa1' + secrets.token_hex(12))"
  ```
- `OPENAI_API_KEY`: your key. You can leave it empty and set it in the terminal instead: `export OPENAI_API_KEY=sk-...` on a Mac, `$env:OPENAI_API_KEY = "sk-..."` on Windows. A key set in the terminal wins over the one in `.env`.

`.env` is git-ignored. Never commit it or share it.

**4. Start the database and load the data.** Docker Desktop must be running.

Mac:

```bash
./scripts/setup_db.sh
```

Windows:

```powershell
.\scripts\setup_db.ps1
```

It starts the container with the admin password from your `.env`, runs [database/BankDemo_Setup.sql](database/BankDemo_Setup.sql) unchanged, and creates the read-only login the agent uses, with the `DB_PASSWORD` from your `.env`. The last lines are:

```text
[4/5] Loading BankDemo from the course script
[5/5] Creating the read-only login
Done. BankDemo is loaded. Accounts opened in the last 30 days: 6 (expected 6).
```

**5. Check the build.** This needs no OpenAI key.

```bash
python tests/check_build.py
```

Expect `61 passed, 0 failed`.

**6. Start the agent.**

```bash
python agent.py
```

### Coming back another day

Start Docker Desktop, open a terminal in the project folder, then:

Mac:

```bash
source .venv/bin/activate
./scripts/setup_db.sh
python agent.py
```

Windows:

```powershell
.venv\Scripts\Activate.ps1
.\scripts\setup_db.ps1
python agent.py
```

The sample data's dates are counted back from the moment the data is loaded. Running the setup script again reloads it, so "the last 30 days" means the last 30 days from today.

## Ask questions

Type a question, read the answer, ask another. Type `exit` to stop. The conversation is kept, so you can answer a clarification question from the agent.

Questions to try, from one tool to several:

- How many customers are registered with the bank?
- Which account type has the highest total balance?
- Which branch has the highest number of active accounts? Also, show me the account type distribution of that branch.
- Show me the customers who opened accounts during the last 30 days. Also, tell me how many total accounts each of those customers holds.
- Show me the accounts of the customer named Islam. (Three customers match, so the agent asks which one.)
- What is today's USD to BDT exchange rate? (Not bank data, so the agent uses web search.)

The assignment lists all its scenarios in [section 6 of the guide](docs/Practice-guide.pdf).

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
| `PARALLEL_TOOL_CALLS` | `true`: the model may ask for several tools in one round. `false`: one tool per round, the basic agent loop. |
| `MSSQL_SA_PASSWORD` | Database admin password. Used only by Docker and the setup script, never by the agent. |
| `DB_HOST`, `DB_PORT`, `DB_NAME` | Where the tools connect. Default `127.0.0.1`, `1433`, `BankDemo`. |
| `DB_USER`, `DB_PASSWORD` | The read-only login the tools use. Default user `bank_reader`. |

`PARALLEL_TOOL_CALLS` changes speed, not answers. With `true`, "accounts of these six customers" is one round of six calls. With `false`, it is six rounds of one call each, which is slower and closer to the 8-round limit.

## Check and test

| Command | What it does | Needs OpenAI |
|---------|--------------|--------------|
| `python tests/check_build.py` | Checks the connection, that the login cannot write, all 13 tools against the sample data, empty results, input validation and the tool definitions. 61 checks. | No |
| `python tests/loop_mock_test.py` | Tests the agent loop itself with a scripted fake model. 20 checks. Add `false` to test one tool per round. | No |
| `python tests/run_tests.py` | Asks the agent all 23 test questions, one by one, and rewrites `tests/results/test_results.md`. | Yes |
| `python tests/run_tests.py S5 B4` | Runs only the named questions and prints them. | Yes |
| `python tests/run_tests.py S5 --out part.md` | Runs the named questions and writes them to a file. | Yes |
| `./scripts/repeat_runs.sh 4` | Runs every question 4 times and counts the passes. Use it after changing the instructions or a tool description. A bash script: on Windows, run it in Git Bash. | Yes |

In the results file, **PASS** means the right tools were used, web search was used only where it should be, the round limit was not reached, the expected facts are in the answer, and where the right answer is "none" or "I cannot", the answer says so. **CHECK** means a person should look at that answer.

To test the other tool-call setting without editing `.env`, set it for one command.

Mac:

```bash
PARALLEL_TOOL_CALLS=false python tests/run_tests.py --out tests/results/test_results_one_tool_per_round.md
```

Windows:

```powershell
$env:PARALLEL_TOOL_CALLS = "false"
python tests/run_tests.py --out tests/results/test_results_one_tool_per_round.md
Remove-Item Env:PARALLEL_TOOL_CALLS
```

Saved results from 2026-12-01:

| File | What it holds |
|------|---------------|
| [docs/TEST_REPORT.md](docs/TEST_REPORT.md) | The written report: what was tested, the result of each scenario, and what was found. |
| [tests/results/test_results.md](tests/results/test_results.md) | Step log and answer for all 23 questions, several tools per round. |
| [tests/results/test_results_one_tool_per_round.md](tests/results/test_results_one_tool_per_round.md) | The same 23 questions with one tool per round. |

## How it works

### The loop

`agent.py` does this for every question:

1. Send the conversation and the list of tools to the model.
2. If the model asks for tools, run each one, add the results to the conversation, and go to step 1. This is how every tool result reaches the model.
3. If the model answers without asking for a tool, that is the final reply: a friendly, conversational answer written from the tool results. Print it and stop.
4. After 8 rounds of tools, ask once more with tools switched off and print that answer.

Nothing in the code or the instructions says which tools to use for which question. The model works that out from the tool descriptions.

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

One lesson from testing: a stronger wording ("friendly, helpful and conversational") made this model stop early on one multi-step scenario in about a third of its runs. The lighter wording used here did not. [docs/TEST_REPORT.md](docs/TEST_REPORT.md), section 6, has the measurements.

### Where an answer comes from

| The question is about | The agent |
|-----------------------|-----------|
| The bank's data, and a tool covers it | Uses the database tools only. |
| The bank's data, and no tool covers it | Says it cannot answer with its tools. It does not guess and does not search the web. |
| Something outside the bank's data (exchange rates, regulations, news) | Uses web search and names its sources. |

One sample question in the practice guide, "Which branches have the highest transaction volume?", is the second case: none of the 13 tools gives transactions per branch.

## Project layout

```text
.
├── agent.py                  System instructions, the agent loop, the step log, the chat prompt
├── tools.py                  The 13 tools, their definitions for the model, and the lookup dict
├── db.py                     Connects with the values from .env and runs one query
├── requirements.txt          The three Python packages
├── docker-compose.yml        The SQL Server container
├── .env.example              The settings, with placeholder values
├── database/
│   ├── BankDemo_Setup.sql        The course's script: tables and sample data
│   ├── create_readonly_user.sql  Creates the read-only login
│   └── load_in_container.sh      The loading steps, run inside the container
├── scripts/
│   ├── setup_db.sh           Mac and Linux: starts the container and loads the data
│   ├── setup_db.ps1          Windows: the same, for PowerShell
│   └── repeat_runs.sh        Runs every test question several times
├── tests/
│   ├── check_build.py        The build check that needs no model
│   ├── loop_mock_test.py     The agent loop against a scripted fake model
│   ├── run_tests.py          The 23 test questions and the results writer
│   ├── run_one_test.py       One question, one result line (used by repeat_runs.sh)
│   └── results/              Saved step logs and answers
└── docs/
    ├── Practice-guide.pdf    The assignment
    └── TEST_REPORT.md        The written test report
```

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

"The setup script" below means `./scripts/setup_db.sh` on a Mac and `.\scripts\setup_db.ps1` on Windows.

### On any laptop

| Problem | What to do |
|---------|------------|
| `ModuleNotFoundError` when you run a Python file | The environment is not active in this terminal. Run the activate line from step 2 of Setup. |
| `Docker is not running` | Start Docker Desktop, wait until it is ready, and run the setup script again. |
| `MSSQL_SA_PASSWORD and DB_PASSWORD in .env still hold the placeholder` | Set both passwords in `.env`. See Setup, step 3. |
| `SQL Server rejected MSSQL_SA_PASSWORD` | The password breaks the rules in step 3 of Setup. Set a new one in `.env` and run the setup script again. |
| `Creating the read-only login failed` | `DB_PASSWORD` breaks the same rules. Set a new one in `.env` and run the setup script again. |
| `The database setup did not finish` with another reason | `docker logs bankdemo-sql` shows what SQL Server reported. |
| Port 1433 is already in use | Another SQL Server is using it. Set `DB_PORT=14330` in `.env` and run the setup script again. |
| `OPENAI_API_KEY is not set` | Put the key in `.env`, or set it in this terminal as in step 3. A key set in a terminal only works in that terminal window. |
| The API rejects the model name | Set `OPENAI_MODEL` in `.env` to a model your key can use. |
| The agent says the database request failed | The container is stopped. Run `docker compose start` or the setup script. |
| "Last 30 days" answers look out of date, or `check_build.py` fails on the 30-day checks | The sample dates are counted back from the moment the data was loaded. Run the setup script again to reload. |
| SQL Server does not accept logins after you changed `MSSQL_SA_PASSWORD` | The old password is stored in the data volume. Run `docker compose down -v` (this deletes the local database) and the setup script. |

### On a MacBook

| Problem | What to do |
|---------|------------|
| `pip` says `No matching distribution found for openai>=3.57` | The environment was made with the old Python 3.9. Remove it with `rm -rf .venv` and make it again with a newer interpreter, for example `python3.13 -m venv .venv`. |
| `permission denied: ./scripts/setup_db.sh` | Run it as `bash scripts/setup_db.sh`. |
| The container stops right after starting on an Apple Silicon Mac | The image is built for Intel processors and needs Rosetta. See step 4 of [On a MacBook](#on-a-macbook). |

### On a Windows laptop

| Problem | What to do |
|---------|------------|
| `running scripts is disabled on this system` | Run `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` once, then repeat the command. |
| Typing `python` opens the Microsoft Store, or `py` is not recognized | Python is not installed, or this window was opened before it was. Install it as in [On a Windows laptop](#on-a-windows-laptop) and open a new PowerShell window. |
| `docker` is not recognized | Open a new PowerShell window after installing Docker Desktop, and make sure Docker Desktop is started. |
| Docker Desktop reports a WSL error when it starts | Run `wsl --update` in PowerShell, restart Docker Desktop, and try again. |
| `ports are not available` or `bind` errors that name 1433 | A SQL Server installed on the laptop holds the port. Set `DB_PORT=14330` in `.env` and run the setup script again. |
| You prefer bash | The Mac commands also work in Git Bash and in WSL 2. In Git Bash the activate line is `source .venv/Scripts/activate`. |

## Stop and clean up

```bash
docker compose stop        # stop the database, keep the data
docker compose start       # start it again
docker compose down -v     # remove the container and delete the data
```

These are the same on Mac and Windows. After `down -v`, run the setup script to build the database again.

## Using your own SQL Server instead of Docker

This route was not tested. It follows from what the setup script does, for anyone who already has SQL Server 2019 or newer and prefers it to Docker.

1. Run [database/BankDemo_Setup.sql](database/BankDemo_Setup.sql) in SSMS or Azure Data Studio.
2. Create the read-only login, with your own password in place of the placeholder:
   ```sql
   USE master;
   CREATE LOGIN bank_reader WITH PASSWORD = N'your-DB_PASSWORD-here';
   GO
   USE BankDemo;
   CREATE USER bank_reader FOR LOGIN bank_reader;
   ALTER ROLE db_datareader ADD MEMBER bank_reader;
   GO
   ```
3. The server must allow SQL Server logins (mixed mode authentication) and TCP/IP connections.
4. In `.env`, set `DB_HOST`, `DB_PORT`, `DB_USER` and `DB_PASSWORD` to match. `MSSQL_SA_PASSWORD` is not used on this route.
5. Skip step 4 of Setup and continue with `python tests/check_build.py`. Docker is not needed on this route.

## Credits

The assignment ([docs/Practice-guide.pdf](docs/Practice-guide.pdf)) and the database script ([database/BankDemo_Setup.sql](database/BankDemo_Setup.sql)) are the course's materials, written by the course instructor and included here unchanged. The customers, accounts and transactions in the database are sample data.
