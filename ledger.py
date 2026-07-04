from billing import next_number

# Fixed system Chart of Accounts, seeded once and referenced everywhere by code
# rather than hardcoded id. (code, name, account_type)
SYSTEM_ACCOUNTS = [
    ("1100", "Accounts Receivable", "Asset"),
    ("1200", "Inventory", "Asset"),
    ("1300", "GST Input Credit", "Asset"),
    ("2000", "Accounts Payable", "Liability"),
    ("2100", "GST Output Payable", "Liability"),
    ("3000", "Opening Balance Equity", "Equity"),
    ("4000", "Sales Revenue", "Income"),
    ("5000", "Cost of Goods Sold", "Expense"),
    ("5100", "Rent", "Expense"),
    ("5110", "Salaries & Wages", "Expense"),
    ("5120", "Utilities", "Expense"),
    ("5130", "Transport & Logistics", "Expense"),
    ("5140", "Office Supplies", "Expense"),
    ("5150", "Marketing", "Expense"),
    ("5160", "Professional Fees", "Expense"),
    ("5190", "Other", "Expense"),
]

# Expense category -> gl_accounts.code
EXPENSE_CATEGORY_ACCOUNT_CODE = {
    "Rent": "5100",
    "Salaries & Wages": "5110",
    "Utilities": "5120",
    "Transport & Logistics": "5130",
    "Office Supplies": "5140",
    "Marketing": "5150",
    "Professional Fees": "5160",
    "Other": "5190",
}

# Normal balance side per account type: "debit" increases the balance, "credit" decreases it.
DEBIT_NORMAL_TYPES = {"Asset", "Expense"}


def ensure_system_accounts(conn):
    """Idempotently create the fixed system Chart of Accounts. Returns {code: account_id}."""
    for code, name, account_type in SYSTEM_ACCOUNTS:
        existing = conn.execute("SELECT id FROM gl_accounts WHERE code = ?", (code,)).fetchone()
        if existing is None:
            conn.execute(
                "INSERT INTO gl_accounts (code, name, account_type, is_system) VALUES (?, ?, ?, 1)",
                (code, name, account_type),
            )
    return account_codes(conn)


def account_codes(conn):
    rows = conn.execute("SELECT code, id FROM gl_accounts").fetchall()
    return {row["code"]: row["id"] for row in rows}


def post_journal_entry(conn, entry_date, memo, reference_type, reference_id, lines):
    """lines: iterable of {account_id, debit, credit, description}. Inserts a balanced
    journal entry (journal_entries + journal_entry_lines) and returns the new entry id.
    Raises ValueError if the lines don't balance."""
    total_debit = round(sum(line.get("debit", 0) or 0 for line in lines), 2)
    total_credit = round(sum(line.get("credit", 0) or 0 for line in lines), 2)
    if total_debit != total_credit:
        raise ValueError(f"Journal entry is not balanced: debit {total_debit} != credit {total_credit}")

    entry_number = next_number(conn, "journal_entries", "entry_number", "JV")
    conn.execute(
        "INSERT INTO journal_entries (entry_number, entry_date, memo, reference_type, reference_id) VALUES (?, ?, ?, ?, ?)",
        (entry_number, entry_date, memo, reference_type, reference_id),
    )
    entry_id = conn.execute("SELECT id FROM journal_entries WHERE entry_number = ?", (entry_number,)).fetchone()["id"]
    for line in lines:
        debit = round(line.get("debit", 0) or 0, 2)
        credit = round(line.get("credit", 0) or 0, 2)
        if debit == 0 and credit == 0:
            continue
        conn.execute(
            "INSERT INTO journal_entry_lines (entry_id, account_id, debit, credit, description) VALUES (?, ?, ?, ?, ?)",
            (entry_id, line["account_id"], debit, credit, line.get("description", "")),
        )
    return entry_id


def reverse_journal_entries(conn, reference_type, reference_id, entry_date, memo):
    """Reverses every journal entry previously posted for a given reference (debit/credit
    swapped on each line), e.g. when a sales order is cancelled."""
    entries = conn.execute(
        "SELECT id FROM journal_entries WHERE reference_type = ? AND reference_id = ?",
        (reference_type, reference_id),
    ).fetchall()
    for entry in entries:
        lines = conn.execute(
            "SELECT account_id, debit, credit, description FROM journal_entry_lines WHERE entry_id = ?",
            (entry["id"],),
        ).fetchall()
        reversed_lines = [
            {"account_id": l["account_id"], "debit": l["credit"], "credit": l["debit"], "description": l["description"]}
            for l in lines
        ]
        post_journal_entry(conn, entry_date, memo, reference_type, reference_id, reversed_lines)


def account_balance(conn, account_id, as_of=None):
    """Raw SUM(debit) - SUM(credit) for an account, optionally as of a date (inclusive).
    Caller applies the account's normal-balance sign when displaying."""
    sql = "SELECT COALESCE(SUM(l.debit), 0) - COALESCE(SUM(l.credit), 0) AS bal FROM journal_entry_lines l JOIN journal_entries e ON e.id = l.entry_id WHERE l.account_id = ?"
    params = [account_id]
    if as_of:
        sql += " AND e.entry_date <= ?"
        params.append(as_of)
    return conn.execute(sql, params).fetchone()["bal"]


def display_balance(conn, account, as_of=None):
    """Balance in the account's normal-balance sign (positive = normal)."""
    raw = account_balance(conn, account["id"], as_of)
    return raw if account["account_type"] in DEBIT_NORMAL_TYPES else -raw
