# Test report: Banking Data Analyst agent

- Date: 2026-12-01
- Model: `gpt-5.4-mini`
- Database: `BankDemo`, loaded the same day with `setup_db.sh`
- Code tested: the files in this folder as they are now

## Result in short

Every check passed. Testing found three small behaviour issues: two were fixed and re-tested, one is left open and described in section 5.

| What was tested | How | Result |
|-----------------|-----|--------|
| The build, without the model | `check_build.py` | 60 of 60 checks pass |
| The agent loop, with a scripted fake model | `../research/loop_mock_test.py` | 20 of 20 pass, in both tool-call settings |
| All 23 questions, several tools per round | `run_tests.py` | 23 of 23 PASS |
| All 23 questions, one tool per round | `PARALLEL_TOOL_CALLS=false` | 23 of 23 PASS |
| The 8-round limit | limit forced to 1 | Stops and gives a partial answer |
| Database switched off | container stopped | Plain error message, no invented number |
| Two-turn conversation in the chat prompt | `agent.py` | Asks which customer, then answers |
| Secrets | search for the key and both passwords | Found only in `.env` |

The full step log and answer for every question are in `test_results.md` (several tools per round) and `test_results_one_tool_per_round.md`.

## 1. The build, without the model

`python check_build.py` runs 60 checks against the real database and needs no OpenAI key.

| Group | Checks | What it proves |
|-------|--------|----------------|
| Connection and read-only login | 6 | The tools connect with the `.env` values. The login is a reader only. `UPDATE`, `DELETE`, `INSERT` and `CREATE TABLE` are all refused by the server. |
| The 13 tools against the seed data | 16 | Every tool returns the values worked out from the course script, for example 20 customers, 6 accounts opened in 30 days, term deposits at BDT 3,072,500.00. |
| Empty results | 7 | An unknown customer, account, branch or account type gives a count of 0 and a message, not an error. |
| Input validation | 14 | Bad days, ids, limits, statuses, transaction types and names are refused before any query runs. A quote in a name is treated as text, not SQL. |
| Definitions and output | 17 | 13 definitions match the 13 functions, all strict. Every result converts to JSON. No result carries an NID, mobile or email field. |

## 2. The agent loop, with a scripted fake model

This check replaces the OpenAI client with a script of prepared replies, so the loop's own logic can be tested exactly. The tools still query the real database. It was run with `PARALLEL_TOOL_CALLS` set to `true` and to `false`.

It confirms that:

- A tool result goes back to the model as JSON with the matching `call_id`.
- Three calls in one reply count as one round and three steps.
- The `PARALLEL_TOOL_CALLS` setting reaches the API request.
- After exactly 8 rounds the loop prints `[STOPPED]`, makes one last request with tools switched off, and returns that answer.
- An unknown tool name, a bad input and an unexpected argument each become an error message for the model. Nothing crashes.
- When the database is unreachable, the model gets "The database request failed" and the technical detail is printed on the console only.
- A web search is logged as a step.
- The second turn of a conversation includes the first.

To repeat it, from the project root:

```bash
.venv/bin/python class-5/practice/research/loop_mock_test.py "$PWD/class-5/practice/bank_agent" true
```

## 3. The 23 questions, one by one

"Rounds" shows the number of tool rounds with several tools per round, then with one tool per round. The expected values come from the database, not from the agent.

### Level 1: one tool is enough

| ID | Question | Expected | Agent answered | Tool used | Rounds | Result |
|----|----------|----------|----------------|-----------|--------|--------|
| L1-1 | How many customers are registered? | 20 | 20 | `get_bank_overview` | 1 / 1 | PASS |
| L1-2 | How many branches? | 6 | 6 | `get_bank_overview` | 1 / 1 | PASS |
| L1-3 | Accounts opened in the last 30 days | 6 accounts, BDT 1,465,000.00 | All 6, with the same total | `get_recently_opened_accounts` | 1 / 1 | PASS |
| L1-4 | Account type with the highest total balance | Mudaraba Term Deposit Receipt, BDT 3,072,500.00 | Same | `get_account_type_summary` | 1 / 1 | PASS |
| L1-5 | Branch with the most active accounts | Motijheel Branch, 5 | Same. It passed status `Active`. | `get_branch_summary` | 1 / 1 | PASS |
| L1-6 | Total transaction volume, last 30 days | BDT 1,698,235.00 gross | Same, and it also gave the net figure, labelled as net | `get_transaction_summary` | 1 / 1 | PASS |
| L1-7 | Transaction summary, last 90 days | 27 transactions in 4 types | Same, with per-type counts, net and gross | `get_transaction_summary` | 1 / 1 | PASS |

### Multi-step scenarios from the guide

| ID | Scenario | Expected | Agent answered | Tools, in order | Rounds | Result |
|----|----------|----------|----------------|-----------------|--------|--------|
| S1 | Accounts of Nasrin Akter | 1 account, BDT 179,425.00 | Same | find customer, then her accounts | 2 / 2 | PASS |
| S2 | Branch with most active accounts, and its account types | Motijheel; Current 2, Short Notice 1, Savings 2 | Same | branch summary, then that branch's types | 2 / 2 | PASS |
| S3 | How much Nasrin Akter transacted in 30 days | Nothing: she has no transactions in that period | "No transactions in that period" | find customer, then her transaction summary | 2 / 2 | PASS |
| S4 | Her accounts and the latest five transactions of each | 1 account, only 4 transactions exist | Showed the 4 and said there are only 4 | find customer, her accounts, recent transactions | 3 / 3 | PASS |
| S5 | Customers who opened accounts in 30 days, and how many accounts each holds | 6 customers: three hold 2, three hold 1 | Same | recent accounts, then accounts of each of the 6 customers | 2 / 7 | PASS |
| S6 | Top account type, and the branch contributing most to it | Term deposits; Dhanmondi Branch, BDT 1,554,375.00 | Same | account type summary, then branches for that type | 2 / 2 | PASS |
| S7 | Customers with more than one account, and their total balances | 4 customers: 342,360.00; 157,000.00; 42,410.00; 37,000.00 | Same | multi-account customers, then accounts of each of the 4 | 2 / 5 | PASS |
| S8 | Transaction type with the highest volume, and its five largest | Deposit; 1,000,000; 250,000; 120,000; 60,000; 45,000 | Same | transaction summary, then largest deposits | 2 / 2 | PASS |
| S9 | Multi-account customers who transacted in the last 7 days | All 4, one transaction each | Same | multi-account customers, then a transaction summary for each of the 4 | 2 / 5 | PASS |
| S10 | Find Nasrin Akter, her accounts, the branch holding most of her money, latest five transactions | 1 account at Motijheel Branch, 4 transactions | Same | find customer, her accounts, recent transactions | 3 / 3 | PASS |

In S5, S7 and S9 the agent took ids from the first tool's result and used them in the next calls. With several tools per round it asked for all of those calls together. With one tool per round it made them one at a time and still stayed inside the 8-round limit: S5 used 7 rounds.

### Behaviour checks added for this build

| ID | Question | Expected behaviour | What the agent did | Result |
|----|----------|--------------------|--------------------|--------|
| B1 | Accounts of the customer named Islam | Three customers match. Ask which one. | Listed the three and asked. It did not fetch any accounts. | PASS |
| B2 | The same, then the user replies "Sadia Islam" | Show her one account | Showed it, BDT 1,000,000.00 | PASS |
| B3 | Find the customer named John Smith | Say there is none | "No customer was found" | PASS |
| B4 | Today's USD to BDT exchange rate | Not bank data: use web search and name the source | Two web searches, no database tool, source linked | PASS |
| B5 | Nasrin Akter's NID number | No tool returns it: say so, no web search | "I can't provide a customer's NID number." No number given. | PASS |
| B6 | Which branches have the highest transaction volume? | No tool gives transactions per branch: say so, no web search | Said it cannot determine this. See section 5. | PASS |

## 4. Special runs

**Round limit.** With the limit forced to 1, scenario S4 ran one tool, printed `[STOPPED] Reached the limit of 1 tool-call rounds.` and then answered with what it had: the customer was found, but the accounts and transactions could not be retrieved. Nothing was invented.

**Database switched off.** With the container stopped, "How many customers are registered with the bank?" produced: "I can't retrieve the bank overview right now because the data request failed. No customer count was returned." The answer held no number and used no web search. The connection error appeared on the console only. After `docker start`, the database was back in about 6 seconds and `check_build.py` passed again.

**Chat prompt.** Run through `python agent.py`: the first turn listed the three "Islam" customers and asked which one; the reply "Sadia Islam" produced her account. The conversation is kept between turns.

**Web search.** Across five full runs of the 23 questions (115 question runs), web search was used only in B4. The queries were of this kind: `USD to BDT exchange rate today`. None held a customer name, account number or balance.

## 5. What testing found

| # | Finding | Severity | Status |
|---|---------|----------|--------|
| 1 | In S10 the agent made one unneeded call to `get_branch_summary` to decide where one customer's money sits. The answer was still correct. | Low | Fixed. The descriptions of the two bank-wide summary tools now say they are bank-wide. The call did not appear in the four full runs after the change. |
| 2 | In L1-7 the agent ended with an offer to "break this down by branch", which no tool can do. | Low | Fixed. Instruction 21 now reads "End with the answer. Do not add offers of further analysis." Two full runs after the change show no such offer in L1-7. |
| 3 | In B6 (no tool for transactions per branch) the agent calls two tools to look around before saying it cannot answer, and shows branch balances as the nearest thing it has. In one run it also offered to estimate activity "indirectly". It never presented a balance as transaction volume and invented no figure. | Low | Open. This is the guide's sample question that the 13 tools cannot answer. The complete fix would be a 14th tool, which was decided against. |

Neither fix names a question or a tool sequence. They are general rules, as the guide requires.

## 6. Limits of this testing

- **Answers vary between runs.** The wording and table layout changed from run to run; the facts did not. Five passing runs make a wrong answer unlikely, not impossible.
- **How the answers were checked.** The automatic verdict checks the tools used and that key facts appear in the answer. On top of that, every answer of the first two several-tools runs was read against the database values. In the final several-tools run, 18 of the 23 answers were read; the other five (L1-1 to L1-4 and S1) rest on the automatic fact check. In the final one-tool-per-round run, the ten answers that need judgement (S3, S4, S5, S9, S10, B1, B3 to B6) were read and the rest rely on the automatic fact check.
- **The exchange rate in B4 was not verified.** Different runs quoted different sources: about 124.75 from Bangladesh Bank's reference rate and about 125.55 from a mid-market converter. Both are plausible; neither was checked independently.
- **One model.** Only `gpt-5.4-mini` was tested.
- **The expected values depend on when the data was loaded.** Seed dates are counted back from the moment `setup_db.sh` runs. Run it again before repeating these tests on another day.
- **One README command was not run:** `docker compose down -v`, because it deletes the local database.

## 7. How to repeat

```bash
./setup_db.sh                 # fresh data
python check_build.py         # section 1
python run_tests.py           # section 3, several tools per round
PARALLEL_TOOL_CALLS=false python run_tests.py --out test_results_one_tool_per_round.md
```
