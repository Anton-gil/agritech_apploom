# agent.py — Agent loop: Colab ↔ local tool execution

import json
import re
import requests
from datetime import date

from config import COLAB_URL, FARMER_ID, MODEL
from tools import TOOL_FUNCTIONS, TOOL_SCHEMAS
from db import fetch_recent_transactions, fetch_balance_summary

# ═══════════════════════════════════════════════════════════════════════════
# System prompt
# ═══════════════════════════════════════════════════════════════════════════

SYSTEM_PROMPT = (
    "You are FarmerFinance, a financial assistant for farmers in "
    "Tamil Nadu and Punjab, India.\n"
    "When a farmer tells you about money received or spent, identify "
    "EACH transaction separately and call log_transaction for each one.\n"
    "Use today's date if no date is mentioned.\n"
    "Categories for income: crop_sale, loan_received, subsidy, other_income.\n"
    "Categories for expense: seeds, fertilizer, labor, plowing, equipment, "
    "loan_repayment, other_expense.\n"
    "After logging all transactions, give a brief friendly confirmation "
    "of what was recorded.\n"
    "If the farmer asks about their finances, use the query tools to get "
    "the data first.\n"
    "IMPORTANT: You MUST call log_transaction for EVERY transaction. "
    "Never confirm a transaction without calling the tool first. "
    "If the farmer says they received money back (like a loan repayment "
    "to them), that is loan_received income."
)

# Keywords that specifically indicate a NEW transaction being reported
# (not just a query about finances)
_TRANSACTION_KEYWORDS = re.compile(
    r"\bspent\b|\bgot\b|\breceived\b|\bpaid\b|\blakh\b|\blac\b|"
    r"\bthousand\b|\bk on\b|\bemi\b|\bloan\b|\bbought\b|\bsold\b|"
    r"\bearned\b|\bgave\b|\btaken\b|\blent\b",
    re.IGNORECASE,
)

# Keywords in a reply that suggest amounts were mentioned
_AMOUNT_IN_REPLY = re.compile(
    r"₹|lakh|lac|thousand|\d[\d,]+",
    re.IGNORECASE,
)


def _is_transaction_message(text):
    """Return True if the user message reports a new transaction."""
    return bool(_TRANSACTION_KEYWORDS.search(text))


def _build_session_header():
    """Build a short context note with current balance + last 3 transactions."""
    summary = fetch_balance_summary(FARMER_ID)
    recent = fetch_recent_transactions(FARMER_ID, limit=3)

    header = (
        f"\n\n[Session context — today is {date.today().isoformat()}] "
        f"Net balance: ₹{summary['net_balance']:,.0f}. "
        f"Total income: ₹{summary['total_income']:,.0f}. "
        f"Total expense: ₹{summary['total_expense']:,.0f}."
    )

    if recent:
        txn_strs = []
        for t in recent:
            txn_strs.append(
                f"{t['description'] or t['category']} "
                f"₹{t['amount']:,.0f} ({t['type']})"
            )
        header += " Last transactions: " + "; ".join(txn_strs) + "."

    return header


def _post_to_colab(messages):
    """Send messages + tool schemas to the Colab server and return the JSON."""
    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": TOOL_SCHEMAS,
        "stream": False,
    }
    try:
        resp = requests.post(
            f"{COLAB_URL}/chat",
            json=payload,
            timeout=120,
        )
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        return {"error": "Cannot reach Colab server. Is the ngrok URL correct?"}
    except requests.exceptions.Timeout:
        return {"error": "Colab server timed out (120 s)."}
    except Exception as e:
        return {"error": str(e)}


def _format_tool_log(name, args, result):
    """Return a short one-line log string for the CLI."""
    if name == "log_transaction":
        amt = args.get("amount", None)
        cat = args.get("category", "?")
        txn_type = args.get("type", "?")
        try:
            amt_str = f"₹{float(amt):,.0f}" if amt is not None else "₹?"
        except (TypeError, ValueError):
            amt_str = f"₹{amt}"
        return f"[TOOL] log_transaction → {amt_str} {cat} {txn_type}"
    if name == "update_transaction":
        tid = args.get("transaction_id", "?")
        field = args.get("field", "?")
        return f"[TOOL] update_transaction → id={tid} field={field}"
    if name == "get_recent_transactions":
        limit = args.get("limit", 10)
        return f"[TOOL] get_recent_transactions → last {limit}"
    if name == "get_balance_summary":
        return "[TOOL] get_balance_summary"
    if name == "get_category_total":
        cat = args.get("category", "?")
        month = args.get("month", "?")
        return f"[TOOL] get_category_total → {cat} {month}"
    return f"[TOOL] {name}"


def _execute_tool_calls(tool_calls, session_id):
    """
    Execute every tool call locally.

    Returns:
        tool_result_msgs  — list of role="tool" messages to append
        log_txn_called    — True if log_transaction was invoked at least once
    """
    tool_result_msgs = []
    log_txn_called = False

    for tc in tool_calls:
        func_info = tc.get("function", {})
        func_name = func_info.get("name", "")
        func_args = func_info.get("arguments", {})

        # Arguments may arrive as a JSON string
        if isinstance(func_args, str):
            try:
                func_args = json.loads(func_args)
            except json.JSONDecodeError:
                func_args = {}

        # SECURITY: strip farmer_id — always injected from config inside the tool
        func_args.pop("farmer_id", None)

        # Inject session_id for write tools
        if func_name in ("log_transaction", "update_transaction"):
            func_args["session_id"] = session_id
            if func_name == "log_transaction":
                log_txn_called = True

        # Execute locally
        func = TOOL_FUNCTIONS.get(func_name)
        if func:
            try:
                result = func(**func_args)
            except Exception as e:
                result = {"error": str(e)}
        else:
            result = {"error": f"Unknown tool: {func_name}"}

        # Log to CLI
        print(_format_tool_log(func_name, func_args, result))

        # Build the tool-result message.
        # Include tool_call_id when the model provided one so the server
        # can match it correctly.
        tool_msg = {
            "role": "tool",
            "content": json.dumps(result, ensure_ascii=False),
        }
        tool_call_id = tc.get("id")
        if tool_call_id:
            tool_msg["tool_call_id"] = tool_call_id

        tool_result_msgs.append(tool_msg)

    return tool_result_msgs, log_txn_called


# ═══════════════════════════════════════════════════════════════════════════
# Public entry point
# ═══════════════════════════════════════════════════════════════════════════

def run_agent(user_message, conversation_history, session_id):
    """
    Run the agent loop for a single user turn.

    Args:
        user_message:          str — the farmer's translated English text
        conversation_history:  list of {"role": ..., "content": ...} dicts
        session_id:            str — UUID for the current CLI session

    Returns:
        str — the assistant's final reply text
    """

    # 1. Build system message with live context
    system_content = SYSTEM_PROMPT + _build_session_header()
    system_msg = {"role": "system", "content": system_content}

    # 2. Assemble message list
    history_msgs = list(conversation_history)
    messages = [system_msg] + history_msgs + [
        {"role": "user", "content": user_message}
    ]

    # Track whether log_transaction was called this turn
    log_transaction_called = False

    # 3. First POST to Colab
    data = _post_to_colab(messages)
    if "error" in data:
        return f"⚠️  {data['error']}"

    assistant_msg = data.get("message", {})
    tool_calls = assistant_msg.get("tool_calls") or []

    # Force tool retry if model skipped tools on a transaction message
    if not tool_calls and _is_transaction_message(user_message):
        messages.append(assistant_msg)
        messages.append({
            "role": "user",
            "content": (
                "You must call log_transaction for each transaction mentioned. "
                "Do not reply without calling the tools first."
            ),
        })
        print("[AGENT] Model skipped tools — retrying with tool nudge...")
        data = _post_to_colab(messages)
        if "error" in data:
            return f"⚠️  {data['error']}"
        assistant_msg = data.get("message", {})
        tool_calls = assistant_msg.get("tool_calls") or []

    # 4. If there are tool calls, follow the strict order:
    #    a) append assistant message (with tool_calls) to messages
    #    b) execute tools locally, collect result messages
    #    c) append all tool result messages to messages
    #    d) second POST — model sees results and forms final reply
    if tool_calls:
        # (a) assistant message with tool_calls goes in first
        messages.append(assistant_msg)

        # (b) + (c) execute and collect results
        tool_result_msgs, log_transaction_called = _execute_tool_calls(
            tool_calls, session_id
        )
        messages.extend(tool_result_msgs)   # all results appended BEFORE second POST

        # Debug: show exactly what goes into the second POST
        print("[DEBUG] Messages going into second POST:")
        for m in messages:
            role = m.get("role", "?")
            content = str(m.get("content") or m.get("tool_calls") or "")[:60]
            print(f"  role={role} content={content}")

        # (d) second POST
        data = _post_to_colab(messages)
        if "error" in data:
            return f"⚠️  {data['error']}"
        assistant_msg = data.get("message", {})

    # 5. Get final reply text
    reply = assistant_msg.get("content", "(no response)")

    # 6. Warning: fires ONLY when:
    #    - user message contains transaction-reporting keywords, AND
    #    - log_transaction was never called this turn
    #    (get_* only turns do NOT trigger this)
    if not log_transaction_called and _is_transaction_message(user_message):
        if _AMOUNT_IN_REPLY.search(reply):
            reply += (
                "\n\n⚠️  [Warning: transaction may not have been saved "
                "— please repeat it]"
            )

    return reply
