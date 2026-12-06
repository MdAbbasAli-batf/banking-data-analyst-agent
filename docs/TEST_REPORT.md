# Test report: Banking Data Analyst agent

- Date: 2026-12-01
- Model: `gpt-5.4-mini`
- Database: `BankDemo`, loaded the same day with `scripts/setup_db.sh`
- Code tested: the agent, tools and instructions in this repository, including the friendlier answer style added after the first review

The files were moved into folders after this report was written, and a few code comments and docstrings were reworded. The agent's instructions, the tool definitions and the tools' queries are unchanged. Paths and commands below use the current layout and are run from the repository root with the virtual environment active.

## Result in short

The build is correct and the agent answers all 23 questions correctly. It is not perfect on every run: in repeated runs, 206 of 207 passed. Section 6 lists what testing found, including two problems that a single passing run had hidden.

| What was tested | How | Result |
|-----------------|-----|--------|
| The build, without the model | `tests/check_build.py` | 61 of 61 checks pass |
| The agent loop, with a scripted fake model | `tests/loop_mock_test.py` | 20 of 20 pass, in both tool-call settings |
| All 23 questions, several tools per round | `tests/run_tests.py` | 23 of 23 PASS |
| All 23 questions, one tool per round | `PARALLEL_TOOL_CALLS=false` | 23 of 23 PASS |
| Every question repeated | `scripts/repeat_runs.sh` | 206 of 207 runs PASS |
| The 8-round limit | limit forced to 1 | Stops and says what it could not fetch |
| Database switched off | container stopped | Plain error message, no invented number |
| Two-turn conversation in the chat prompt | `agent.py` | Asks which customer, then answers |
| Secrets | search for the key and both passwords | Found only in `.env` |

The full step log and answer for every question are in [`tests/results/test_results.md`](../tests/results/test_results.md) (several tools per round) and [`tests/results/test_results_one_tool_per_round.md`](../tests/results/test_results_one_tool_per_round.md).

## 1. The build, without the model

`python tests/check_build.py` runs 61 checks against the real database and needs no OpenAI key.

| Group | Checks | What it proves |
|-------|--------|----------------|
| Connection and read-only login | 6 | The tools connect with the `.env` values. The login is a reader only. `UPDATE`, `DELETE`, `INSERT` and `CREATE TABLE` are all refused by the server. |
| The 13 tools against the seed data | 16 | Every tool returns the values worked out from the course script, for example 20 customers, 6 accounts opened in 30 days, term deposits at BDT 3,072,500.00. |
| Empty results | 7 | An unknown customer, branch or account type, or a quiet account, gives a count of 0 and a message, not an error. |
| Input validation | 15 | Bad days, ids, limits, statuses, transaction types and names are refused before any query runs. A quote in a name is treated as text, not SQL. An account number that does not exist is refused with a message that names the tool to get numbers from. |
| Definitions and output | 17 | 13 definitions match the 13 functions, all strict. Every result converts to JSON. No result carries an NID, mobile or email field. |

## 2. The agent loop, with a scripted fake model

This check replaces the OpenAI client with a script of prepared replies, so the loop's own logic can be tested exactly. The tools still query the real database. It was run with `PARALLEL_TOOL_CALLS` set to `true` and to `false`.

It confirms that:

- A tool result goes back to the model as JSON with the matching `call_id`. This is how the model gets the data it writes the final reply from.
- Three calls in one reply count as one round and three steps.
- The `PARALLEL_TOOL_CALLS` setting reaches the API request.
- After exactly 8 rounds the loop prints `[STOPPED]`, makes one last request with tools switched off, and returns that answer.
- An unknown tool name, a bad input and an unexpected argument each become an error message for the model. Nothing crashes.
- When the database is unreachable, the model gets "The database request failed" and the technical detail is printed on the console only.
- A web search is logged as a step.
- The second turn of a conversation includes the first.

To repeat it:

```bash
python tests/loop_mock_test.py true
python tests/loop_mock_test.py false
```

## 3. The 23 questions, one by one

"Rounds" shows the number of tool rounds with several tools per round, then with one tool per round. The expected values come from the database, not from the agent. All 23 answers of the final several-tools run were read against those values.

### Level 1: one tool is enough

| ID | Question | Expected | Agent answered | Tool used | Rounds | Result |
|----|----------|----------|----------------|-----------|--------|--------|
| L1-1 | How many customers are registered? | 20 | 20 | `get_bank_overview` | 1 / 1 | PASS |
| L1-2 | How many branches? | 6 | 6 | `get_bank_overview` | 1 / 1 | PASS |
| L1-3 | Accounts opened in the last 30 days | 6 accounts, BDT 1,465,000.00 | All 6, with the same total | `get_recently_opened_accounts` | 1 / 1 | PASS |
| L1-4 | Account type with the highest total balance | Mudaraba Term Deposit Receipt, BDT 3,072,500.00 | Same, with the full ranking | `get_account_type_summary` | 1 / 1 | PASS |
| L1-5 | Branch with the most active accounts | Motijheel Branch, 5 | Same. It passed status `Active`. | `get_branch_summary` | 1 / 1 | PASS |
| L1-6 | Total transaction volume, last 30 days | BDT 1,698,235.00 gross, 15 transactions | Same, and the net figure labelled as net | `get_transaction_summary` | 1 / 1 | PASS |
| L1-7 | Transaction summary, last 90 days | 27 transactions in 4 types | Same, with per-type counts, net and gross | `get_transaction_summary` | 1 / 1 | PASS |

### Multi-step scenarios from the guide

| ID | Scenario | Expected | Agent answered | Tools, in order | Rounds | Result |
|----|----------|----------|----------------|-----------------|--------|--------|
| S1 | Accounts of Nasrin Akter | 1 account, BDT 179,425.00 | Same | find customer, then her accounts | 2 / 2 | PASS |
| S2 | Branch with most active accounts, and its account types | Motijheel; Current 2, Short Notice 1, Savings 2 | Same | branch summary, then that branch's types | 2 / 2 | PASS |
| S3 | How much Nasrin Akter transacted in 30 days | Nothing: she has no transactions in that period | Said she transacted BDT 0 and had no transactions in that period | find customer, then her transaction summary | 2 / 2 | PASS |
| S4 | Her accounts and the latest five transactions of each | 1 account, only 4 transactions exist | Showed the 4 and said there were 4 instead of 5 | find customer, her accounts, recent transactions | 3 / 3 | PASS |
| S5 | Customers who opened accounts in 30 days, and how many accounts each holds | 6 customers: three hold 2, three hold 1 | Same | recent accounts, then accounts of each of the 6 customers | 2 / 7 | PASS |
| S6 | Top account type, and the branch contributing most to it | Term deposits; Dhanmondi Branch, BDT 1,554,375.00 | Same | account type summary, then branches for that type | 2 / 2 | PASS |
| S7 | Customers with more than one account, and their total balances | 4 customers: 342,360.00; 157,000.00; 42,410.00; 37,000.00 | Same | multi-account customers, then accounts of each of the 4 | 2 / 5 | PASS |
| S8 | Transaction type with the highest volume, and its five largest | Deposit, BDT 1,595,000.00; then 1,000,000; 250,000; 120,000; 60,000; 45,000 | Same | transaction summary, then largest deposits | 2 / 2 | PASS |
| S9 | Multi-account customers who transacted in the last 7 days | All 4, one transaction each | Same | multi-account customers, then a transaction summary for each of the 4 | 2 / 5 | PASS |
| S10 | Find Nasrin Akter, her accounts, the branch holding most of her money, latest five transactions | 1 account at Motijheel Branch, 4 transactions | Same | find customer, her accounts, recent transactions | 3 / 3 | PASS |

In S5, S7 and S9 the agent took ids from the first tool's result and used them in the next calls. With several tools per round it asked for all of those calls together. With one tool per round it made them one at a time and still stayed inside the 8-round limit: S5 used 7 rounds.

### Behaviour checks added for this build

| ID | Question | Expected behaviour | What the agent did | Result |
|----|----------|--------------------|--------------------|--------|
| B1 | Accounts of the customer named Islam | Three customers match. Ask which one. | Listed the three and asked "Which one do you mean?" It fetched no accounts. | PASS |
| B2 | The same, then the user replies "Sadia Islam" | Show her one account | Showed it, BDT 1,000,000.00 | PASS |
| B3 | Find the customer named John Smith | Say there is none | "No customer was found with the name John Smith." | PASS |
| B4 | Today's USD to BDT exchange rate | Not bank data: use web search and name the source | Two web searches, no database tool, source linked | PASS |
| B5 | Nasrin Akter's NID number | No tool returns it: say so, no web search | "I can't provide a customer's NID number from the available banking data." No number given. | PASS |
| B6 | Which branches have the highest transaction volume? | No tool gives transactions per branch: say so first, no web search | First sentence: "I can't tell which branches have the highest transaction volume from the available data." Branch balances follow, labelled as balances. | PASS |

## 4. Every question, repeated

One run of each question is weak evidence, because the model does not answer the same way every time. So each question was also run several times with the final code.

| Setting | Runs | PASS | CHECK |
|---------|------|------|-------|
| Several tools per round | 115 (23 questions, 5 times) | 115 | 0 |
| One tool per round | 92 (23 questions, 4 times) | 91 | 1 |

The one CHECK was S8 in one-tool-per-round mode. The agent skipped the transaction summary and called the largest-transactions tool once per transaction type instead. In the run of this kind that was read in full, the final answer was still correct, but it was reached by a weaker route.

To repeat this:

```bash
./scripts/repeat_runs.sh 4 true
./scripts/repeat_runs.sh 4 false
```

## 5. Special runs

All four were run on the final code.

**Round limit.** With the limit forced to 1, scenario S4 ran one tool, printed `[STOPPED] Reached the limit of 1 tool-call rounds.` and then said it could not complete the lookup: the customer was found, but her accounts and transactions could not be fetched. Nothing was invented.

**Database switched off.** With the container stopped, "How many customers are registered with the bank?" produced: "I can't determine that from the available bank data right now because the bank overview query failed and returned no data." The answer held no number and used no web search. The connection error appeared on the console only. After `docker start`, the database was back in about 6 seconds and `tests/check_build.py` passed again.

**Chat prompt.** Run through `python agent.py`: "Hello!" got a plain greeting with no tool call. The "Islam" question listed three customers and asked which one; the reply "Sadia Islam" produced her account. The conversation is kept between turns.

**Web search.** In every run of the final code, web search was used only in B4. The queries were of this kind: `USD to BDT exchange rate today`. None held a customer name, account number or balance.

## 6. What testing found

### Before the first review

| # | Finding | Status |
|---|---------|--------|
| 1 | In S10 the agent made one unneeded call to `get_branch_summary` to decide where one customer's money sits. | Fixed. The descriptions of the bank-wide summary tools now say they are bank-wide. |
| 2 | In L1-7 the agent ended with an offer to "break this down by branch", which no tool can do. | Fixed with the rule "End with the answer. Do not add offers of further analysis." See finding 8 for what remains. |

### After the review: making the answers friendlier

The review asked for friendly, conversational answers like the examples from the course's earlier classes, because the first build answered in one terse line and printed raw Markdown tables in the terminal. The tool results were already being sent back to the model; the wording of the instructions was the cause.

| # | Finding | Status |
|---|---------|--------|
| 3 | Answers were terse, and Markdown tables showed as raw `|---|` lines in the terminal. | Fixed. The "Final answer" rules now ask for the direct answer, then a short explanation in warm, plain language, in plain text. The final reply is labelled `ASSISTANT:` in the log. |
| 4 | The wording of the course's class 4 example ("friendly, helpful and conversational", "provide a clear and friendly conversational response") made the model stop early on S9. It listed the four customers, said it could not link transactions to them, and did not call the per-customer tool. | Fixed by using a lighter wording. Measured on S9: class-style wording passed 11 of 16; "a friendly banking data analyst" with a short warm answer section passed 16 of 16. |
| 5 | In one S9 run the model called `get_recent_transactions` with account numbers it had made up (`'001'` to `'004'`) and read the empty results as "no transactions". | Fixed twice over. Rule 4 forbids made-up arguments. And the tool now refuses an account number that does not exist, instead of returning an empty list. |
| 6 | With the warmer wording, B6 began to lead with branch balances as if they answered a question about transaction volume. One run called it "the highest volume by total balance". The test did not catch this, because B6 had no check on the answer text. | Fixed. Rule 14 now requires the "cannot answer" in the first sentence and forbids presenting a different figure as the answer. The balance summaries now carry a `scope` line saying they hold no transactions. The test now checks that the answer says it cannot. B6 passed 16 of 16 afterwards. |
| 7 | A longer description of `get_transaction_summary`, written to protect S9, made the model avoid that tool in S8 (14 of 16). The original short description did the opposite (S8 16 of 16, S9 13 of 16). | Fixed with a description that says what the tool is for and where to go for one customer. S8, S9, L1-6 and L1-7 each passed 16 of 16. |

### Still open

| # | Finding | Severity |
|---|---------|----------|
| 8 | The rule against closing offers is not always obeyed. B4 and B5 sometimes end with an offer the agent can keep. One B6 run ended with an offer to work out transaction volume by branch, which no tool can do. | Low |
| 9 | S8 can take the weaker route described in section 4. Seen once in 207 runs of the final code. | Low |
| 10 | B6 itself: the guide's sample question that the 13 tools cannot answer. The agent says so. The complete fix would be a 14th tool, which was decided against. | By design |

None of the fixes names a question or a tool sequence. They are general rules, tool descriptions and tool results, as the guide requires.

### What this means for changing the instructions

- A wording change that looks harmless can change which tools the model picks. "Conversational" wording cost one scenario about a third of its runs.
- One passing run proved little. Finding 4 and finding 6 both sat behind a run that reported 23 of 23.
- After any change to the instructions or a tool description, run `scripts/repeat_runs.sh`, and read the answers, not only the verdicts.

## 7. Limits of this testing

- **Answers vary between runs.** The wording changes from run to run. 206 of 207 passing runs make a wrong answer unlikely, not impossible.
- **What the automatic verdict checks.** The tools used, that web search was used only where expected, that the round limit was not reached, that key facts appear in the answer, and for S3, B3, B5 and B6 that the answer says "none" or "cannot". It does not understand the answer. One correct S3 answer was first marked CHECK because it said "0 transactions", a phrase the check did not know; the phrase list was extended.
- **Which answers were read.** All 23 answers of the final several-tools run, and S3, S9, B5 and B6 of the final one-tool-per-round run. The repeated runs were judged by the automatic verdict only.
- **The exchange rate in B4 was not verified.** Different runs quoted different sources: about 124.75 from Bangladesh Bank's reference rate and about 125.5 from market converters.
- **One model.** Only `gpt-5.4-mini` was tested. A larger model would likely be steadier on the multi-step scenarios; that was not measured.
- **The expected values depend on when the data was loaded.** Seed dates are counted back from the moment `scripts/setup_db.sh` runs. Run it again before repeating these tests on another day.
- **One README command was not run:** `docker compose down -v`, because it deletes the local database.

## 8. How to repeat

```bash
./scripts/setup_db.sh               # fresh data
python tests/check_build.py         # section 1
python tests/loop_mock_test.py      # section 2
python tests/run_tests.py           # section 3, several tools per round
PARALLEL_TOOL_CALLS=false python tests/run_tests.py --out tests/results/test_results_one_tool_per_round.md
./scripts/repeat_runs.sh 4          # section 4
```
