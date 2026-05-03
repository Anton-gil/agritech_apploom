# db.py — SQLite setup and query helpers for FarmerFinance

import sqlite3
import os
from config import FARMER_ID as _CANONICAL_FARMER_ID

DB_PATH = os.path.join(os.path.dirname(__file__), "farmer.db")


def get_connection():
    """Return a connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # access columns by name
    return conn


def init_db():
    """Create the transactions table if it doesn't exist."""
    conn = get_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            farmer_id     TEXT    NOT NULL DEFAULT 'farmer_001',
            date          TEXT    NOT NULL,
            type          TEXT    NOT NULL,
            amount        REAL    NOT NULL,
            category      TEXT    NOT NULL,
            description   TEXT,
            source_raw    TEXT,
            session_id    TEXT,
            created_at    TEXT    DEFAULT (datetime('now'))
        );
    """)
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Query helpers used by tools.py
# ---------------------------------------------------------------------------

def insert_transaction(farmer_id, date, txn_type, amount, category,
                       description, source_raw, session_id):
    """Insert a single transaction row and return its id."""
    conn = get_connection()
    try:
        cur = conn.execute(
            """INSERT INTO transactions
               (farmer_id, date, type, amount, category, description,
                source_raw, session_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (farmer_id, date, txn_type, amount, category,
             description, source_raw, session_id),
        )
        conn.commit()  # explicit commit — nothing is saved without this
        row_id = cur.lastrowid

        # Debug: confirm the row is persisted right after INSERT
        count = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE farmer_id = ?",
            (farmer_id,),
        ).fetchone()[0]
        print(f"[DB] INSERT OK — id={row_id}  total rows for {farmer_id}: {count}")
    except Exception as e:
        conn.rollback()
        conn.close()
        raise RuntimeError(f"DB insert failed: {e}") from e
    conn.close()
    return row_id


def update_transaction_field(transaction_id, field, new_value, session_id):
    """Update a single field of a transaction, only if session_id matches."""
    allowed_fields = {"date", "type", "amount", "category", "description"}
    if field not in allowed_fields:
        return {"error": f"Field '{field}' is not updatable."}

    conn = get_connection()
    row = conn.execute(
        "SELECT session_id FROM transactions WHERE id = ?",
        (transaction_id,),
    ).fetchone()

    if row is None:
        conn.close()
        return {"error": f"Transaction {transaction_id} not found."}

    if row["session_id"] != session_id:
        conn.close()
        return {"error": "Not allowed — session_id mismatch."}

    conn.execute(
        f"UPDATE transactions SET {field} = ? WHERE id = ?",
        (new_value, transaction_id),
    )
    conn.commit()
    conn.close()
    return {"success": True}


def fetch_recent_transactions(farmer_id, limit=10):
    """Return the last N transactions for a farmer as a list of dicts."""
    conn = get_connection()
    rows = conn.execute(
        """SELECT id, farmer_id, date, type, amount, category,
                  description, source_raw, session_id, created_at
           FROM transactions
           WHERE farmer_id = ?
           ORDER BY id DESC
           LIMIT ?""",
        (farmer_id, limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def fetch_balance_summary(farmer_id):
    """Return total_income, total_expense, net_balance for a farmer."""
    conn = get_connection()
    row = conn.execute(
        """SELECT
               COALESCE(SUM(CASE WHEN type='income'  THEN amount ELSE 0 END), 0) AS total_income,
               COALESCE(SUM(CASE WHEN type='expense' THEN amount ELSE 0 END), 0) AS total_expense
           FROM transactions
           WHERE farmer_id = ?""",
        (farmer_id,),
    ).fetchone()
    conn.close()
    total_income = row["total_income"]
    total_expense = row["total_expense"]
    return {
        "total_income": total_income,
        "total_expense": total_expense,
        "net_balance": total_income - total_expense,
    }


def fetch_category_total(farmer_id, category, month):
    """Return the total amount for a category in a given month (YYYY-MM)."""
    conn = get_connection()
    # Note: single % — Python is not doing %-formatting here, SQLite gets %Y-%m
    row = conn.execute(
        """SELECT COALESCE(SUM(amount), 0) AS total
           FROM transactions
           WHERE farmer_id = ?
             AND category = ?
             AND strftime('%Y-%m', date) = ?""",
        (farmer_id, category, month),
    ).fetchone()
    conn.close()
    return {
        "category": category,
        "month": month,
        "total": row["total"],
    }


def get_transaction_count(farmer_id=None):
    """Return the total number of transactions (optionally filtered by farmer)."""
    conn = get_connection()
    if farmer_id:
        count = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE farmer_id = ?",
            (farmer_id,),
        ).fetchone()[0]
    else:
        count = conn.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]
    conn.close()
    return count


def fix_farmer_ids():
    """
    One-time migration: set ALL rows to the canonical FARMER_ID from config.
    This corrects any rows that were written with a wrong farmer_id
    (e.g. 'TN001', 'FAR123456789') by a misbehaving model.
    Returns the number of rows updated.
    """
    conn = get_connection()
    cur = conn.execute(
        "UPDATE transactions SET farmer_id = ? WHERE farmer_id != ?",
        (_CANONICAL_FARMER_ID, _CANONICAL_FARMER_ID),
    )
    conn.commit()
    updated = cur.rowcount
    conn.close()
    return updated
