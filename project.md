# FarmerFinance — Local Agent (Phase 2 + 3)

Financial assistant agent for farmers in Tamil Nadu and Punjab.  
Parses natural-language transaction descriptions (in translated English),
logs them via LLM function-calling tools, and answers finance queries — all
backed by a local SQLite database.

---

## Architecture

```
Farmer (CLI)
    │
    ▼
main.py  ──►  agent.py  ──►  Colab server  (Qwen2.5:7b via Ollama + Flask + ngrok)
                  │                │
                  │◄── tool calls ◄┘
                  │
              tools.py  ──►  db.py  ──►  farmer.db  (SQLite)
```

**Two-pass agent loop:**
1. First POST → model may return `tool_calls`
2. Execute tools locally → append `role=tool` results with `tool_call_id`
3. Second POST → model sees results and forms final reply

---

## File Structure

```
farmerfinance/
  config.py     ← ngrok URL, model name, farmer ID, history limit
  db.py         ← SQLite schema + query helpers + fix_farmer_ids migration
  tools.py      ← 5 tool functions (farmer_id hardcoded) + JSON schemas
  agent.py      ← agent loop with forced-tool retry + warning logic
  main.py       ← CLI entry point with banner, history trimming, dupe guard
  farmer.db     ← auto-created on first run (gitignored)

response_log/
  initialV1.txt ← Session 1 log (pre-fix, duplicate bugs visible)
  initialV2.txt ← Session 2 log (farmer_id bug visible)
  initialV3.txt ← Session 3 log (fix_farmer_ids normalisation confirmed)
  initialV4.txt ← Session 4 log ✅ clean run, correct totals, 5 real txns
```

---

## How to Run

1. Start the Colab notebook (Ollama + Flask + ngrok)
2. Copy the ngrok URL
3. Open `farmerfinance/config.py` and paste it into `COLAB_URL`
4. Run:

```bash
cd farmerfinance
python main.py
```

---

## Dependencies

- Python 3.10+
- `requests` — `pip install requests`
- `sqlite3`, `uuid`, `datetime`, `json`, `re` — stdlib, no install needed

---

## The 5 Tools

| # | Tool | Params (model-visible) | Notes |
|---|------|------------------------|-------|
| 1 | `log_transaction` | date, type, amount, category, description, source_raw | `farmer_id` injected from config — never from model |
| 2 | `update_transaction` | transaction_id, field, new_value | Same-session only |
| 3 | `get_recent_transactions` | limit | `farmer_id` injected |
| 4 | `get_balance_summary` | *(none)* | `farmer_id` injected |
| 5 | `get_category_total` | category, month | `farmer_id` injected |

**Security:** `farmer_id` is stripped from any model-provided args before calling
the tool function, and always re-injected from `config.FARMER_ID`.

---

## Key Bug Fixes Applied (development log)

| Fix | File | Description |
|-----|------|-------------|
| UTF-8 encoding | main.py | `sys.stdout.reconfigure(encoding='utf-8')` for Windows |
| Duplicate send guard | main.py | Skip if user_input == last_user_message |
| Forced tool retry | agent.py | Nudge model if it skips tools on a transaction message |
| Strengthened system prompt | agent.py | IMPORTANT: must call log_transaction for every txn |
| strftime `%%` bug | db.py | Fixed `%%Y-%%m` → `%Y-%m` in category total query |
| INSERT debug print | db.py | Prints row count after every INSERT for verification |
| farmer_id hardcoded | tools.py | Removed from all function params and TOOL_SCHEMAS |
| farmer_id strip guard | agent.py | `func_args.pop("farmer_id", None)` before every tool call |
| fix_farmer_ids migration | db.py | Normalises all rows on startup if model used wrong ID |
| Tool result order | agent.py | assistant_msg → tool results → second POST (strict order) |
| tool_call_id in results | agent.py | Included in role=tool messages for correct model matching |
| False warning fixed | agent.py | Warning only fires for transaction verbs, not query turns |
| _format_tool_log crash | agent.py | Safe float() cast — handles missing/malformed amount |

---

## Income Categories
`crop_sale` · `loan_received` · `subsidy` · `other_income`

## Expense Categories
`seeds` · `fertilizer` · `labor` · `plowing` · `equipment` · `loan_repayment` · `other_expense`