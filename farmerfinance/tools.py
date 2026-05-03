# tools.py — Tool functions + JSON schemas for the LLM function-calling API
#
# SECURITY: farmer_id is NEVER accepted from the model.
# It is always injected from config.py inside each function.

from config import FARMER_ID
from db import (
    insert_transaction,
    update_transaction_field,
    fetch_recent_transactions,
    fetch_balance_summary,
    fetch_category_total,
)


# ═══════════════════════════════════════════════════════════════════════════
# 1. log_transaction
#    farmer_id is hardcoded — the model cannot supply it
# ═══════════════════════════════════════════════════════════════════════════

def log_transaction(date, type, amount, category,
                    description="", source_raw="", session_id=""):
    """Insert a single financial transaction for the configured farmer."""
    row_id = insert_transaction(
        farmer_id=FARMER_ID,          # always from config — never from model
        date=date,
        txn_type=type,
        amount=float(amount),
        category=category,
        description=description,
        source_raw=source_raw,
        session_id=session_id,
    )
    return {"success": True, "id": row_id}


# ═══════════════════════════════════════════════════════════════════════════
# 2. update_transaction
# ═══════════════════════════════════════════════════════════════════════════

def update_transaction(transaction_id, field, new_value, session_id=""):
    """Update one field of an existing transaction (same-session only)."""
    return update_transaction_field(
        transaction_id=int(transaction_id),
        field=field,
        new_value=new_value,
        session_id=session_id,
    )


# ═══════════════════════════════════════════════════════════════════════════
# 3. get_recent_transactions
#    farmer_id is hardcoded — the model cannot supply it
# ═══════════════════════════════════════════════════════════════════════════

def get_recent_transactions(limit=10):
    """Return the last N transactions for the configured farmer."""
    return fetch_recent_transactions(FARMER_ID, int(limit))


# ═══════════════════════════════════════════════════════════════════════════
# 4. get_balance_summary
#    farmer_id is hardcoded — the model cannot supply it
# ═══════════════════════════════════════════════════════════════════════════

def get_balance_summary():
    """Return total income, total expense, and net balance."""
    return fetch_balance_summary(FARMER_ID)


# ═══════════════════════════════════════════════════════════════════════════
# 5. get_category_total
#    farmer_id is hardcoded — the model cannot supply it
# ═══════════════════════════════════════════════════════════════════════════

def get_category_total(category, month):
    """Return the total spent/earned in a category for a given month."""
    return fetch_category_total(FARMER_ID, category, month)


# ═══════════════════════════════════════════════════════════════════════════
# Tool registry — maps function names to callables
# ═══════════════════════════════════════════════════════════════════════════

TOOL_FUNCTIONS = {
    "log_transaction": log_transaction,
    "update_transaction": update_transaction,
    "get_recent_transactions": get_recent_transactions,
    "get_balance_summary": get_balance_summary,
    "get_category_total": get_category_total,
}


# ═══════════════════════════════════════════════════════════════════════════
# JSON schemas for Ollama / function-calling
# farmer_id is removed from ALL schemas — the model never sees it
# ═══════════════════════════════════════════════════════════════════════════

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "log_transaction",
            "description": (
                "Log a single financial transaction (income or expense). "
                "Call this once per transaction mentioned by the farmer."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "Transaction date in YYYY-MM-DD format.",
                    },
                    "type": {
                        "type": "string",
                        "enum": ["income", "expense"],
                        "description": "Whether this is income or expense.",
                    },
                    "amount": {
                        "type": "number",
                        "description": "Amount in INR (₹).",
                    },
                    "category": {
                        "type": "string",
                        "description": (
                            "Category. Income: crop_sale, loan_received, "
                            "subsidy, other_income. Expense: seeds, "
                            "fertilizer, labor, plowing, equipment, "
                            "loan_repayment, other_expense."
                        ),
                    },
                    "description": {
                        "type": "string",
                        "description": "Short human-readable description.",
                    },
                    "source_raw": {
                        "type": "string",
                        "description": "Original raw text from the farmer.",
                    },
                },
                "required": ["date", "type", "amount", "category"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_transaction",
            "description": (
                "Update a single field of an existing transaction. "
                "Only allowed if the session_id matches the original."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "transaction_id": {
                        "type": "integer",
                        "description": "ID of the transaction to update.",
                    },
                    "field": {
                        "type": "string",
                        "enum": [
                            "date", "type", "amount", "category",
                            "description",
                        ],
                        "description": "The field to update.",
                    },
                    "new_value": {
                        "type": "string",
                        "description": "The new value for the field.",
                    },
                },
                "required": ["transaction_id", "field", "new_value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_recent_transactions",
            "description": "Get the most recent transactions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Number of transactions to return (default 10).",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_balance_summary",
            "description": "Get total income, total expense, and net balance.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_category_total",
            "description": (
                "Get the total amount for a specific category in a given month."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "description": "Transaction category to filter.",
                    },
                    "month": {
                        "type": "string",
                        "description": "Month in YYYY-MM format.",
                    },
                },
                "required": ["category", "month"],
            },
        },
    },
]
