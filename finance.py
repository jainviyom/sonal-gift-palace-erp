from datetime import date, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort

import db
from billing import next_number, compute_invoice_totals
from ledger import (
    EXPENSE_CATEGORY_ACCOUNT_CODE,
    DEBIT_NORMAL_TYPES,
    account_codes,
    post_journal_entry,
    account_balance,
    display_balance,
)

finance_bp = Blueprint("finance", __name__, url_prefix="/finance")

EXPENSE_CATEGORIES = list(EXPENSE_CATEGORY_ACCOUNT_CODE.keys())
PAYMENT_MODES = ["Cash", "Bank Transfer", "Cheque", "UPI", "Card"]
ACCOUNT_TYPES = ["Asset", "Liability", "Equity", "Income", "Expense"]


def bill_status(amount, paid):
    balance = round(amount - paid, 2)
    if balance <= 0:
        return "Paid", balance
    if paid > 0:
        return "Partially Paid", balance
    return "Unpaid", balance


def bank_or_cash_account(conn, bank_account_id):
    row = conn.execute("SELECT * FROM bank_accounts WHERE id = ?", (bank_account_id,)).fetchone()
    if row is None:
        abort(404)
    return row


# --- Chart of Accounts ---

@finance_bp.route("/accounts")
def chart_of_accounts():
    conn = db.get_db()
    accounts = conn.execute("SELECT * FROM gl_accounts ORDER BY code").fetchall()
    balances = {a["id"]: display_balance(conn, a) for a in accounts}
    return render_template("finance/chart_of_accounts.html", title="Chart of Accounts",
                            accounts=accounts, balances=balances, account_types=ACCOUNT_TYPES)


@finance_bp.route("/accounts/new", methods=["POST"])
def new_account():
    conn = db.get_db()
    f = request.form
    code = f["code"].strip()
    if conn.execute("SELECT 1 FROM gl_accounts WHERE code = ?", (code,)).fetchone():
        flash(f"Account code '{code}' already exists.", "error")
        return redirect(url_for("finance.chart_of_accounts"))
    conn.execute(
        "INSERT INTO gl_accounts (code, name, account_type) VALUES (?, ?, ?)",
        (code, f["name"].strip(), f["account_type"]),
    )
    conn.commit()
    flash("Account added.", "success")
    return redirect(url_for("finance.chart_of_accounts"))


@finance_bp.route("/accounts/<int:id>/edit", methods=["POST"])
def edit_account(id):
    conn = db.get_db()
    account = conn.execute("SELECT * FROM gl_accounts WHERE id = ?", (id,)).fetchone()
    if account is None:
        abort(404)
    f = request.form
    if account["is_system"]:
        conn.execute("UPDATE gl_accounts SET name = ? WHERE id = ?", (f["name"].strip(), id))
    else:
        conn.execute(
            "UPDATE gl_accounts SET name = ?, account_type = ?, is_active = ? WHERE id = ?",
            (f["name"].strip(), f["account_type"], 1 if f.get("is_active") == "1" else 0, id),
        )
    conn.commit()
    flash("Account updated.", "success")
    return redirect(url_for("finance.chart_of_accounts"))


# --- Journal Entries ---

@finance_bp.route("/journal-entries")
def journal_entries():
    conn = db.get_db()
    entries = conn.execute(
        """SELECT e.*,
                  (SELECT COALESCE(SUM(debit), 0) FROM journal_entry_lines WHERE entry_id = e.id) AS total
           FROM journal_entries e ORDER BY e.id DESC LIMIT 200"""
    ).fetchall()
    return render_template("finance/journal_entries.html", title="Journal Entries", entries=entries)


@finance_bp.route("/journal-entries/new", methods=["GET", "POST"])
def new_journal_entry():
    conn = db.get_db()
    if request.method == "POST":
        f = request.form
        account_ids = request.form.getlist("account_id[]")
        debits = request.form.getlist("debit[]")
        credits = request.form.getlist("credit[]")
        descriptions = request.form.getlist("description[]")

        lines = []
        for acc_id, debit, credit, desc in zip(account_ids, debits, credits, descriptions):
            if not acc_id:
                continue
            lines.append({
                "account_id": int(acc_id),
                "debit": float(debit or 0),
                "credit": float(credit or 0),
                "description": desc,
            })
        if len(lines) < 2:
            flash("Add at least two account lines.", "error")
            return redirect(url_for("finance.new_journal_entry"))

        try:
            post_journal_entry(
                conn, f.get("entry_date") or date.today().isoformat(), f.get("memo", ""),
                "manual", None, lines,
            )
        except ValueError as e:
            flash(str(e), "error")
            return redirect(url_for("finance.new_journal_entry"))

        conn.commit()
        flash("Journal entry posted.", "success")
        return redirect(url_for("finance.journal_entries"))

    accounts = conn.execute("SELECT * FROM gl_accounts WHERE is_active = 1 ORDER BY code").fetchall()
    return render_template("finance/journal_entry_form.html", title="New Journal Entry",
                            accounts=accounts, now_date=date.today().isoformat())


@finance_bp.route("/journal-entries/<int:id>")
def view_journal_entry(id):
    conn = db.get_db()
    entry = conn.execute("SELECT * FROM journal_entries WHERE id = ?", (id,)).fetchone()
    if entry is None:
        abort(404)
    lines = conn.execute(
        """SELECT l.*, a.code, a.name AS account_name FROM journal_entry_lines l
           JOIN gl_accounts a ON a.id = l.account_id WHERE l.entry_id = ? ORDER BY l.id""",
        (id,),
    ).fetchall()
    return render_template("finance/journal_entry_detail.html", title=entry["entry_number"],
                            entry=entry, lines=lines)


# --- Accounts Payable ---

@finance_bp.route("/payables")
def payables():
    conn = db.get_db()
    bills = conn.execute(
        """SELECT vb.*, s.name AS supplier_name, po.po_number,
                  COALESCE((SELECT SUM(amount) FROM payments_made pm WHERE pm.bill_id = vb.id), 0) AS paid
           FROM vendor_bills vb JOIN suppliers s ON s.id = vb.supplier_id
           LEFT JOIN purchase_orders po ON po.id = vb.po_id
           ORDER BY vb.bill_date DESC, vb.id DESC"""
    ).fetchall()
    today = date.today().isoformat()
    bill_rows = []
    total_outstanding = 0.0
    for b in bills:
        status, balance = bill_status(b["amount"], b["paid"])
        overdue = bool(b["due_date"]) and b["due_date"] < today and balance > 0
        total_outstanding += balance
        bill_rows.append({"bill": b, "status": status, "balance": balance, "overdue": overdue})

    payments = conn.execute(
        """SELECT pm.*, s.name AS supplier_name, vb.bill_number, ba.name AS bank_account_name
           FROM payments_made pm JOIN suppliers s ON s.id = pm.supplier_id
           LEFT JOIN vendor_bills vb ON vb.id = pm.bill_id
           JOIN bank_accounts ba ON ba.id = pm.bank_account_id
           ORDER BY pm.id DESC LIMIT 100"""
    ).fetchall()

    suppliers = conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
    bank_accounts = conn.execute("SELECT * FROM bank_accounts WHERE is_active = 1 ORDER BY name").fetchall()
    return render_template("finance/payables.html", title="Accounts Payable", bill_rows=bill_rows,
                            payments=payments, suppliers=suppliers, bank_accounts=bank_accounts,
                            payment_modes=PAYMENT_MODES, total_outstanding=total_outstanding,
                            now_date=date.today().isoformat())


@finance_bp.route("/payables/pay", methods=["POST"])
def pay_bill():
    conn = db.get_db()
    f = request.form
    amount = float(f.get("amount") or 0)
    if amount <= 0:
        flash("Payment amount must be positive.", "error")
        return redirect(url_for("finance.payables"))

    bill_id = f.get("bill_id") or None
    supplier_id = int(f["supplier_id"])
    bank_account = bank_or_cash_account(conn, int(f["bank_account_id"]))
    payment_date = f.get("payment_date") or date.today().isoformat()

    payment_number = next_number(conn, "payments_made", "payment_number", "PMT")
    conn.execute(
        """INSERT INTO payments_made (payment_number, supplier_id, bill_id, bank_account_id, amount,
                                       payment_date, payment_mode, reference_no, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (payment_number, supplier_id, bill_id, bank_account["id"], amount, payment_date,
         f.get("payment_mode", "Cash"), f.get("reference_no", ""), f.get("notes", "")),
    )
    payment_id = conn.execute("SELECT id FROM payments_made WHERE payment_number = ?", (payment_number,)).fetchone()["id"]

    accounts = account_codes(conn)
    post_journal_entry(
        conn, payment_date, f"Payment {payment_number} to supplier", "payment_made", payment_id,
        [
            {"account_id": accounts["2000"], "debit": amount, "credit": 0, "description": "Accounts Payable"},
            {"account_id": bank_account["gl_account_id"], "debit": 0, "credit": amount, "description": bank_account["name"]},
        ],
    )
    conn.commit()
    flash(f"Payment {payment_number} recorded.", "success")
    return redirect(url_for("finance.payables"))


# --- Accounts Receivable ---

@finance_bp.route("/receivables")
def receivables():
    conn = db.get_db()
    invoices = conn.execute(
        """SELECT i.*, so.order_number, so.customer_id, c.name AS customer_name,
                  COALESCE((SELECT SUM(amount) FROM payments_received pr WHERE pr.invoice_id = i.id), 0) AS paid
           FROM invoices i JOIN sales_orders so ON so.id = i.order_id JOIN customers c ON c.id = so.customer_id
           WHERE so.status = 'Completed'
           ORDER BY i.invoice_date DESC, i.id DESC"""
    ).fetchall()
    overdue_cutoff = (date.today() - timedelta(days=30)).isoformat()
    invoice_rows = []
    total_outstanding = 0.0
    for i in invoices:
        status, balance = bill_status(i["total_amount"], i["paid"])
        overdue = i["invoice_date"] < overdue_cutoff and balance > 0
        total_outstanding += balance
        invoice_rows.append({"invoice": i, "status": status, "balance": balance, "overdue": overdue})

    payments = conn.execute(
        """SELECT pr.*, c.name AS customer_name, i.invoice_number, ba.name AS bank_account_name
           FROM payments_received pr JOIN customers c ON c.id = pr.customer_id
           LEFT JOIN invoices i ON i.id = pr.invoice_id
           JOIN bank_accounts ba ON ba.id = pr.bank_account_id
           ORDER BY pr.id DESC LIMIT 100"""
    ).fetchall()

    customers = conn.execute("SELECT * FROM customers ORDER BY name").fetchall()
    bank_accounts = conn.execute("SELECT * FROM bank_accounts WHERE is_active = 1 ORDER BY name").fetchall()
    return render_template("finance/receivables.html", title="Accounts Receivable", invoice_rows=invoice_rows,
                            payments=payments, customers=customers, bank_accounts=bank_accounts,
                            payment_modes=PAYMENT_MODES, total_outstanding=total_outstanding,
                            now_date=date.today().isoformat())


@finance_bp.route("/receivables/pay", methods=["POST"])
def receive_payment():
    conn = db.get_db()
    f = request.form
    amount = float(f.get("amount") or 0)
    if amount <= 0:
        flash("Payment amount must be positive.", "error")
        return redirect(url_for("finance.receivables"))

    invoice_id = f.get("invoice_id") or None
    customer_id = int(f["customer_id"])
    bank_account = bank_or_cash_account(conn, int(f["bank_account_id"]))
    payment_date = f.get("payment_date") or date.today().isoformat()

    payment_number = next_number(conn, "payments_received", "payment_number", "RCPT")
    conn.execute(
        """INSERT INTO payments_received (payment_number, customer_id, invoice_id, bank_account_id, amount,
                                           payment_date, payment_mode, reference_no, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (payment_number, customer_id, invoice_id, bank_account["id"], amount, payment_date,
         f.get("payment_mode", "Cash"), f.get("reference_no", ""), f.get("notes", "")),
    )
    payment_id = conn.execute("SELECT id FROM payments_received WHERE payment_number = ?", (payment_number,)).fetchone()["id"]

    accounts = account_codes(conn)
    post_journal_entry(
        conn, payment_date, f"Payment {payment_number} from customer", "payment_received", payment_id,
        [
            {"account_id": bank_account["gl_account_id"], "debit": amount, "credit": 0, "description": bank_account["name"]},
            {"account_id": accounts["1100"], "debit": 0, "credit": amount, "description": "Accounts Receivable"},
        ],
    )
    conn.commit()
    flash(f"Payment {payment_number} recorded.", "success")
    return redirect(url_for("finance.receivables"))


# --- Statements ---

@finance_bp.route("/suppliers/<int:id>/statement")
def supplier_statement(id):
    conn = db.get_db()
    supplier = conn.execute("SELECT * FROM suppliers WHERE id = ?", (id,)).fetchone()
    if supplier is None:
        abort(404)
    bills = conn.execute("SELECT * FROM vendor_bills WHERE supplier_id = ? ORDER BY bill_date", (id,)).fetchall()
    payments = conn.execute("SELECT * FROM payments_made WHERE supplier_id = ? ORDER BY payment_date", (id,)).fetchall()

    lines = [{"date": b["bill_date"], "type": "Bill", "ref": b["bill_number"], "amount": b["amount"]} for b in bills]
    lines += [{"date": p["payment_date"], "type": "Payment", "ref": p["payment_number"], "amount": -p["amount"]} for p in payments]
    lines.sort(key=lambda l: l["date"])
    running = 0.0
    for l in lines:
        running += l["amount"]
        l["balance"] = round(running, 2)

    return render_template("finance/supplier_statement.html", title=f"Statement — {supplier['name']}",
                            supplier=supplier, lines=lines, closing_balance=round(running, 2))


@finance_bp.route("/customers/<int:id>/statement")
def customer_statement(id):
    conn = db.get_db()
    customer = conn.execute("SELECT * FROM customers WHERE id = ?", (id,)).fetchone()
    if customer is None:
        abort(404)
    invoices = conn.execute(
        """SELECT i.* FROM invoices i JOIN sales_orders so ON so.id = i.order_id
           WHERE so.customer_id = ? AND so.status = 'Completed' ORDER BY i.invoice_date""",
        (id,),
    ).fetchall()
    payments = conn.execute("SELECT * FROM payments_received WHERE customer_id = ? ORDER BY payment_date", (id,)).fetchall()

    lines = [{"date": i["invoice_date"], "type": "Invoice", "ref": i["invoice_number"], "amount": i["total_amount"]} for i in invoices]
    lines += [{"date": p["payment_date"], "type": "Payment", "ref": p["payment_number"], "amount": -p["amount"]} for p in payments]
    lines.sort(key=lambda l: l["date"])
    running = 0.0
    for l in lines:
        running += l["amount"]
        l["balance"] = round(running, 2)

    return render_template("finance/customer_statement.html", title=f"Statement — {customer['name']}",
                            customer=customer, lines=lines, closing_balance=round(running, 2))


# --- Expenses ---

@finance_bp.route("/expenses")
def expenses():
    conn = db.get_db()
    items = conn.execute(
        """SELECT ex.*, ba.name AS bank_account_name FROM expenses ex
           JOIN bank_accounts ba ON ba.id = ex.bank_account_id ORDER BY ex.expense_date DESC, ex.id DESC"""
    ).fetchall()
    return render_template("finance/expenses.html", title="Expenses", expenses=items)


@finance_bp.route("/expenses/new", methods=["GET", "POST"])
def new_expense():
    conn = db.get_db()
    if request.method == "POST":
        f = request.form
        amount = float(f.get("amount") or 0)
        if amount <= 0:
            flash("Expense amount must be positive.", "error")
            return redirect(url_for("finance.new_expense"))

        category = f["category"]
        bank_account = bank_or_cash_account(conn, int(f["bank_account_id"]))
        expense_date = f.get("expense_date") or date.today().isoformat()

        expense_number = next_number(conn, "expenses", "expense_number", "EXP")
        conn.execute(
            """INSERT INTO expenses (expense_number, category, payee, expense_date, amount, bank_account_id, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (expense_number, category, f.get("payee", ""), expense_date, amount, bank_account["id"], f.get("notes", "")),
        )
        expense_id = conn.execute("SELECT id FROM expenses WHERE expense_number = ?", (expense_number,)).fetchone()["id"]

        accounts = account_codes(conn)
        expense_account_id = accounts[EXPENSE_CATEGORY_ACCOUNT_CODE[category]]
        post_journal_entry(
            conn, expense_date, f"Expense {expense_number} — {category}", "expense", expense_id,
            [
                {"account_id": expense_account_id, "debit": amount, "credit": 0, "description": f.get("payee", "")},
                {"account_id": bank_account["gl_account_id"], "debit": 0, "credit": amount, "description": bank_account["name"]},
            ],
        )
        conn.commit()
        flash(f"Expense {expense_number} recorded.", "success")
        return redirect(url_for("finance.expenses"))

    bank_accounts = conn.execute("SELECT * FROM bank_accounts WHERE is_active = 1 ORDER BY name").fetchall()
    return render_template("finance/expense_form.html", title="New Expense", categories=EXPENSE_CATEGORIES,
                            bank_accounts=bank_accounts, now_date=date.today().isoformat())


# --- Bank & Cash ---

@finance_bp.route("/bank-accounts")
def bank_accounts():
    conn = db.get_db()
    items = conn.execute("SELECT * FROM bank_accounts ORDER BY name").fetchall()
    balances = {b["id"]: account_balance(conn, b["gl_account_id"]) for b in items}
    total_cash_and_bank = sum(balances.values())
    return render_template("finance/bank_accounts.html", title="Bank & Cash", bank_accounts=items,
                            balances=balances, total_cash_and_bank=total_cash_and_bank,
                            now_date=date.today().isoformat())


@finance_bp.route("/bank-accounts/new", methods=["POST"])
def new_bank_account():
    conn = db.get_db()
    f = request.form
    opening_balance = float(f.get("opening_balance") or 0)
    opening_date = f.get("opening_date") or date.today().isoformat()

    seq = conn.execute("SELECT COUNT(*) AS n FROM bank_accounts").fetchone()["n"] + 1
    code = f"10{seq:02d}"
    conn.execute(
        "INSERT INTO gl_accounts (code, name, account_type, is_system) VALUES (?, ?, 'Asset', 1)",
        (code, f["name"].strip()),
    )
    gl_account_id = conn.execute("SELECT id FROM gl_accounts WHERE code = ?", (code,)).fetchone()["id"]

    conn.execute(
        """INSERT INTO bank_accounts (name, account_type, bank_name, account_number, ifsc, gl_account_id,
                                       opening_balance, opening_date)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (f["name"].strip(), f["account_type"], f.get("bank_name", ""), f.get("account_number", ""),
         f.get("ifsc", ""), gl_account_id, opening_balance, opening_date),
    )

    if opening_balance != 0:
        accounts = account_codes(conn)
        post_journal_entry(
            conn, opening_date, f"Opening balance — {f['name'].strip()}", "opening_balance", gl_account_id,
            [
                {"account_id": gl_account_id, "debit": opening_balance, "credit": 0, "description": "Opening balance"},
                {"account_id": accounts["3000"], "debit": 0, "credit": opening_balance, "description": "Opening Balance Equity"},
            ],
        )
    conn.commit()
    flash(f"Bank/Cash account '{f['name']}' added.", "success")
    return redirect(url_for("finance.bank_accounts"))


@finance_bp.route("/bank-accounts/<int:id>")
def view_bank_account(id):
    conn = db.get_db()
    account = conn.execute("SELECT * FROM bank_accounts WHERE id = ?", (id,)).fetchone()
    if account is None:
        abort(404)
    lines = conn.execute(
        """SELECT l.*, e.entry_date, e.memo, e.entry_number, e.reference_type
           FROM journal_entry_lines l JOIN journal_entries e ON e.id = l.entry_id
           WHERE l.account_id = ? ORDER BY e.entry_date, l.id""",
        (account["gl_account_id"],),
    ).fetchall()
    running = 0.0
    rows = []
    for l in lines:
        running += l["debit"] - l["credit"]
        rows.append({"line": l, "balance": round(running, 2)})
    return render_template("finance/bank_account_detail.html", title=account["name"],
                            account=account, rows=rows, closing_balance=round(running, 2))


# --- Reports ---

@finance_bp.route("/reports")
def reports_hub():
    return render_template("finance/reports.html", title="Reports")


@finance_bp.route("/reports/trial-balance")
def trial_balance():
    conn = db.get_db()
    as_of = request.args.get("as_of") or date.today().isoformat()
    accounts = conn.execute("SELECT * FROM gl_accounts WHERE is_active = 1 ORDER BY code").fetchall()
    rows = []
    total_debit = 0.0
    total_credit = 0.0
    for a in accounts:
        raw = account_balance(conn, a["id"], as_of)
        if a["account_type"] in DEBIT_NORMAL_TYPES:
            debit, credit = (raw, 0) if raw >= 0 else (0, -raw)
        else:
            debit, credit = (0, -raw) if raw <= 0 else (raw, 0)
        if debit == 0 and credit == 0:
            continue
        total_debit += debit
        total_credit += credit
        rows.append({"account": a, "debit": round(debit, 2), "credit": round(credit, 2)})
    return render_template("finance/trial_balance.html", title="Trial Balance", rows=rows,
                            total_debit=round(total_debit, 2), total_credit=round(total_credit, 2), as_of=as_of)


@finance_bp.route("/reports/profit-loss")
def profit_loss():
    conn = db.get_db()
    today = date.today()
    date_from = request.args.get("from") or today.replace(day=1).isoformat()
    date_to = request.args.get("to") or today.isoformat()

    def period_balance(account_id):
        end = account_balance(conn, account_id, date_to)
        before_start = account_balance(conn, account_id, (date.fromisoformat(date_from) - timedelta(days=1)).isoformat())
        return end - before_start

    income_accounts = conn.execute("SELECT * FROM gl_accounts WHERE account_type = 'Income' AND is_active = 1 ORDER BY code").fetchall()
    expense_accounts = conn.execute("SELECT * FROM gl_accounts WHERE account_type = 'Expense' AND is_active = 1 ORDER BY code").fetchall()

    income_rows = [{"account": a, "amount": round(-period_balance(a["id"]), 2)} for a in income_accounts]
    expense_rows = [{"account": a, "amount": round(period_balance(a["id"]), 2)} for a in expense_accounts]
    total_income = round(sum(r["amount"] for r in income_rows), 2)
    total_expense = round(sum(r["amount"] for r in expense_rows), 2)

    return render_template("finance/profit_loss.html", title="Profit & Loss", income_rows=income_rows,
                            expense_rows=expense_rows, total_income=total_income, total_expense=total_expense,
                            net_profit=round(total_income - total_expense, 2), date_from=date_from, date_to=date_to)


@finance_bp.route("/reports/balance-sheet")
def balance_sheet():
    conn = db.get_db()
    as_of = request.args.get("as_of") or date.today().isoformat()

    asset_accounts = conn.execute("SELECT * FROM gl_accounts WHERE account_type = 'Asset' AND is_active = 1 ORDER BY code").fetchall()
    liability_accounts = conn.execute("SELECT * FROM gl_accounts WHERE account_type = 'Liability' AND is_active = 1 ORDER BY code").fetchall()
    equity_accounts = conn.execute("SELECT * FROM gl_accounts WHERE account_type = 'Equity' AND is_active = 1 ORDER BY code").fetchall()
    income_accounts = conn.execute("SELECT * FROM gl_accounts WHERE account_type = 'Income' AND is_active = 1").fetchall()
    expense_accounts = conn.execute("SELECT * FROM gl_accounts WHERE account_type = 'Expense' AND is_active = 1").fetchall()

    asset_rows = [{"account": a, "amount": round(account_balance(conn, a["id"], as_of), 2)} for a in asset_accounts]
    liability_rows = [{"account": a, "amount": round(-account_balance(conn, a["id"], as_of), 2)} for a in liability_accounts]
    equity_rows = [{"account": a, "amount": round(-account_balance(conn, a["id"], as_of), 2)} for a in equity_accounts]

    total_income = sum(-account_balance(conn, a["id"], as_of) for a in income_accounts)
    total_expense = sum(account_balance(conn, a["id"], as_of) for a in expense_accounts)
    retained_earnings = round(total_income - total_expense, 2)

    total_assets = round(sum(r["amount"] for r in asset_rows), 2)
    total_liabilities = round(sum(r["amount"] for r in liability_rows), 2)
    total_equity = round(sum(r["amount"] for r in equity_rows) + retained_earnings, 2)

    return render_template("finance/balance_sheet.html", title="Balance Sheet", asset_rows=asset_rows,
                            liability_rows=liability_rows, equity_rows=equity_rows,
                            retained_earnings=retained_earnings, total_assets=total_assets,
                            total_liabilities=total_liabilities, total_equity=total_equity, as_of=as_of)


@finance_bp.route("/reports/gst-summary")
def gst_summary():
    conn = db.get_db()
    today = date.today()
    date_from = request.args.get("from") or today.replace(day=1).isoformat()
    date_to = request.args.get("to") or today.isoformat()

    output = conn.execute(
        """SELECT COALESCE(SUM(i.cgst_amount), 0) AS cgst, COALESCE(SUM(i.sgst_amount), 0) AS sgst,
                  COALESCE(SUM(i.igst_amount), 0) AS igst
           FROM invoices i JOIN sales_orders so ON so.id = i.order_id
           WHERE so.status = 'Completed' AND i.invoice_date BETWEEN ? AND ?""",
        (date_from, date_to),
    ).fetchone()

    business = db.get_business_profile(conn)
    pos = conn.execute(
        """SELECT po.id, s.state AS supplier_state FROM purchase_orders po
           JOIN suppliers s ON s.id = po.supplier_id
           WHERE po.status = 'Received' AND po.received_date BETWEEN ? AND ?""",
        (date_from, date_to),
    ).fetchall()
    input_cgst = input_sgst = input_igst = 0.0
    for po in pos:
        items = conn.execute("SELECT quantity, unit_cost, gst_rate FROM purchase_order_items WHERE po_id = ?", (po["id"],)).fetchall()
        items_for_totals = [{"quantity": i["quantity"], "unit_price": i["unit_cost"], "discount_pct": 0, "gst_rate": i["gst_rate"]} for i in items]
        totals = compute_invoice_totals(items_for_totals, po["supplier_state"], business["state"])
        input_cgst += totals["cgst_amount"]
        input_sgst += totals["sgst_amount"]
        input_igst += totals["igst_amount"]

    net_cgst = round(output["cgst"] - input_cgst, 2)
    net_sgst = round(output["sgst"] - input_sgst, 2)
    net_igst = round(output["igst"] - input_igst, 2)

    return render_template(
        "finance/gst_summary.html", title="GST Filing Summary", date_from=date_from, date_to=date_to,
        output_cgst=round(output["cgst"], 2), output_sgst=round(output["sgst"], 2), output_igst=round(output["igst"], 2),
        input_cgst=round(input_cgst, 2), input_sgst=round(input_sgst, 2), input_igst=round(input_igst, 2),
        net_cgst=net_cgst, net_sgst=net_sgst, net_igst=net_igst,
        net_total=round(net_cgst + net_sgst + net_igst, 2),
    )
