# main.py — CLI entry point for FarmerFinance Agent

import uuid
import sys

# Force UTF-8 for Windows console (fixes emoji / box-drawing UnicodeEncodeError)
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

from config import FARMER_ID, COLAB_URL, MAX_HISTORY
from db import init_db, fetch_balance_summary, get_transaction_count, fix_farmer_ids
from agent import run_agent


def _format_inr(value):
    """Format a number in Indian ₹ style with commas."""
    return f"₹{value:,.0f}"


def _print_banner():
    """Show a startup banner with current balance."""
    summary = fetch_balance_summary(FARMER_ID)
    print()
    print("╔══════════════════════════════════════════════════╗")
    print("║          🌾  FarmerFinance Agent  🌾             ║")
    print("╠══════════════════════════════════════════════════╣")
    print(f"║  Farmer   : {FARMER_ID:<36} ║")
    print(f"║  Income   : {_format_inr(summary['total_income']):<36} ║")
    print(f"║  Expense  : {_format_inr(summary['total_expense']):<36} ║")
    print(f"║  Balance  : {_format_inr(summary['net_balance']):<36} ║")
    print("╠══════════════════════════════════════════════════╣")
    print(f"║  Colab URL: {COLAB_URL[:36]:<36} ║")
    print("╚══════════════════════════════════════════════════╝")
    print()
    print("Type your message (or 'quit' / 'exit' to stop).")
    print("-" * 52)


def main():
    # Initialize the database (creates table if needed)
    init_db()

    # Data migration: normalise any rows with wrong farmer_id to FARMER_ID
    fixed = fix_farmer_ids()
    if fixed:
        print(f"DB: Normalized {fixed} rows to farmer_id={FARMER_ID}")

    # Startup DB health check — confirms rows are persisting
    txn_count = get_transaction_count(FARMER_ID)
    print(f"DB: {txn_count} transactions on record")

    # Generate a unique session ID for this CLI session
    session_id = str(uuid.uuid4())

    # In-memory conversation history
    conversation_history = []

    # Track last message to prevent accidental duplicate sends
    last_user_message = None

    _print_banner()

    while True:
        # ── Read input ONCE per iteration ──────────────────────────────────
        try:
            user_input = input("\n🧑‍🌾 You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye! 👋")
            break

        # Skip empty input
        if not user_input:
            continue

        # Exit commands
        if user_input.lower() in ("quit", "exit", "q"):
            print("Goodbye! 👋")
            break

        # ── Guard: skip if identical to the previous message ───────────────
        # This prevents the duplicate-send bug caused by terminal echo /
        # Windows console re-submission artefacts.
        if user_input == last_user_message:
            print("[skipped — same as previous message]")
            continue

        last_user_message = user_input

        # ── Run the agent ──────────────────────────────────────────────────
        reply = run_agent(user_input, conversation_history, session_id)

        # Print the assistant's reply
        print(f"\n🤖 FarmerFinance: {reply}")

        # ── Update conversation history ONCE ───────────────────────────────
        conversation_history.append({"role": "user", "content": user_input})
        conversation_history.append({"role": "assistant", "content": reply})

        # Trim to last MAX_HISTORY exchanges (each exchange = 2 messages)
        max_msgs = MAX_HISTORY * 2
        if len(conversation_history) > max_msgs:
            conversation_history = conversation_history[-max_msgs:]


if __name__ == "__main__":
    main()
