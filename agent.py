
import os
import json

from openai import OpenAI
from dotenv import load_dotenv

from tools import tools, available_functions

# ==========================================
# 1. INITIALIZATION
# ==========================================

load_dotenv()

if not os.getenv("OPENAI_API_KEY"):
    raise SystemExit("OPENAI_API_KEY is not set. Export it in your shell or put it in .env.")

client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY")
)

MODEL = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")

# The agent stops asking for tools after this many rounds.
# One round = one model response that requests tools.
MAX_TOOL_ROUNDS = 8

# true  = the model may request several tools in one round
# false = one tool call per round, as in class 4
PARALLEL_TOOL_CALLS = os.getenv("PARALLEL_TOOL_CALLS", "true").strip().lower() == "true"

# The 13 database tools, plus OpenAI's built-in web search.
# Web search runs at OpenAI, so there is no Python function for it here.
all_tools = tools + [{"type": "web_search"}]

# ==========================================
# 2. SYSTEM INSTRUCTIONS
# ==========================================

INSTRUCTIONS = """
You are an intelligent banking data analyst for the bank's management team.
You have a set of predefined banking database tools. These tools are your
only source of bank data. You also have a web search tool for questions
that are not about the bank's own data.

Using the database tools:
1. For any question about the bank's customers, accounts, branches, account
   types or transactions, you MUST get the facts from the tools. Never answer
   from memory.
2. Choose tools from what the question needs. Do not call a tool you do not need.
3. You may call several tools. Use values returned by earlier calls
   (customer_id, branch_id, account_type_id, account_no) as arguments for
   later calls.
4. If you need the same tool for several customers or accounts, request those
   calls together in one step when you can.
5. Use the totals, counts and averages that the tools return. Do not
   recalculate them.
6. If the user gives no account status, use "All".
7. If the user asks for the latest or last N transactions without a period,
   use days=3650.

Staying truthful:
8. Never invent customers, accounts, balances, transactions or any other record.
9. If a tool returns no records, say that clearly.
10. If a tool returns an error, explain the problem in simple words. Do not
    guess a result.
11. If find_customer_by_name returns more than one customer, list the matches
    (ID, name, district) and ask the user which one they mean. Do not choose
    for them.
12. If the question is about the bank's own data and none of your database
    tools can provide it, say that you cannot answer it with the available
    tools. Do not guess, and do not use web search for it.

Using web search:
13. Use web search only when the question is not about the bank's own data,
    for example public exchange rates, regulations, news or general knowledge.
14. Never use web search for anything the database tools can answer.
15. Never put customer names, account numbers, balances or any other data
    from the database tools into a web search.
16. When an answer uses web search, say so and name the sources.

Final answer:
17. Answer in clear, natural language for a manager. Start with the direct answer.
18. Show lists of accounts or transactions as a simple table.
19. Show money in BDT with thousands separators.
20. Do not mention tool names, SQL or internal steps in the final answer.
21. End with the answer. Do not add offers of further analysis.
"""

LIMIT_NOTE = """
The tool-call limit has been reached, so no more tools can be called.
Answer from the results you already have and say clearly what is missing.
"""

# ==========================================
# 3. TOOL EXECUTION HANDLER
# ==========================================

def execute_tool(tool_name, arguments):

    if tool_name not in available_functions:
        return {
            "error": f"Unknown tool: {tool_name}"
        }

    try:
        return available_functions[tool_name](**arguments)

    except (ValueError, TypeError) as error:
        # Bad input: tell the model what was wrong so it can correct itself
        return {
            "error": str(error)
        }

    except Exception as error:
        # Database problem: the details stay on the console, the model gets a plain message
        print(f"         [DATABASE ERROR] {type(error).__name__}: {str(error)[:200]}")
        return {
            "error": "The database request failed. No data was retrieved."
        }


# ==========================================
# 4. STEP LOG HELPERS
# ==========================================

def describe_call(tool_name, arguments):
    """Example: get_recently_opened_accounts(days=30, status='All')"""
    pairs = ", ".join(f"{key}={value!r}" for key, value in arguments.items())
    return f"{tool_name}({pairs})"


def describe_result(result):
    """One short line about what a tool returned."""
    if "error" in result:
        return f"error: {result['error']}"
    for key, value in result.items():
        if isinstance(value, list):
            return f"{len(value)} {key}"
    return json.dumps(result, default=str)[:200]


def describe_web_search(item):
    """The query of a web search that OpenAI ran inside the response."""
    action = getattr(item, "action", None)
    for field in ("query", "queries", "url"):
        value = getattr(action, field, None)
        if value:
            return repr(value)
    return "details not reported"


# ==========================================
# 5. AGENT LOOP
# ==========================================

def run_agent(user_request, input_items=None):
    """Answer one request. Returns the answer and the conversation so far.

    Pass the returned conversation back in as input_items to continue it.
    """
    print("\nUSER:", user_request)

    input_items = input_items or []
    input_items.append({
        "role": "user",
        "content": user_request
    })

    step = 0

    # The actual agent loop
    for round_number in range(1, MAX_TOOL_ROUNDS + 1):

        # Ask the LLM what to do next
        response = client.responses.create(
            model=MODEL,
            instructions=INSTRUCTIONS,
            input=input_items,
            tools=all_tools,
            tool_choice="auto",
            parallel_tool_calls=PARALLEL_TOOL_CALLS
        )

        # Preserve the model response in the conversation
        input_items += response.output

        # Web searches already ran at OpenAI. Nothing to execute, only log them.
        for item in response.output:
            if item.type == "web_search_call":
                step += 1
                print(f"[Step {step}] web_search({describe_web_search(item)})")

        # Identify function calls
        function_calls = [
            item for item in response.output
            if item.type == "function_call"
        ]

        # No function call means the model has finished
        if not function_calls:
            step += 1
            print(f"[Step {step}] Final answer\n")
            print(response.output_text)
            return response.output_text, input_items

        # Execute requested tools
        print(f"--- Round {round_number} ---")

        for function_call in function_calls:
            tool_name = function_call.name
            arguments = json.loads(
                function_call.arguments
            )

            step += 1
            print(f"[Step {step}] {describe_call(tool_name, arguments)}")

            result = execute_tool(
                tool_name,
                arguments
            )

            print(f"         -> {describe_result(result)}")

            # Send the tool result back to the model
            input_items.append({
                "type": "function_call_output",
                "call_id": function_call.call_id,
                "output": json.dumps(result, default=str)
            })

    # Every round is used and the model still wants tools.
    # Ask once more with tools switched off, so the user still gets an answer.
    print(f"[STOPPED] Reached the limit of {MAX_TOOL_ROUNDS} tool-call rounds.")

    response = client.responses.create(
        model=MODEL,
        instructions=INSTRUCTIONS + LIMIT_NOTE,
        input=input_items,
        tools=all_tools,
        tool_choice="none"
    )
    input_items += response.output

    print(f"[Step {step + 1}] Final answer (limit reached)\n")
    print(response.output_text)
    return response.output_text, input_items


# ==========================================
# 6. RUN THE AGENT
# ==========================================

if __name__ == "__main__":

    print(f"Banking data analyst | model: {MODEL} | "
          f"several tools per round: {PARALLEL_TOOL_CALLS}")

    # The conversation is kept between questions, so a reply such as
    # "I mean Sadia Islam" continues the earlier request.
    history = []

    while True:
        question = input("\nAsk the bank analyst (or type exit): ").strip()

        if question.lower() in ("", "exit", "quit"):
            break

        _, history = run_agent(question, history)
