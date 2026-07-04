import os
import secrets
from datetime import date, datetime, timedelta

from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import check_password_hash

import db
import seed
from billing import compute_invoice_totals, next_number
from ledger import account_codes, account_balance, display_balance, post_journal_entry, reverse_journal_entries
from finance import finance_bp

if not db.DB_PATH.exists():
    seed.run()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
db.init_app(app)
app.register_blueprint(finance_bp)

CATEGORIES = ["Suitcase", "Trolley Bag", "Backpack", "School Bag", "Duffel Bag", "Carry Bag", "Other"]
PO_STATUSES = ["Draft", "Received", "Cancelled"]

PUBLIC_ENDPOINTS = {"login", "static"}


def current_user(conn):
    user_id = session.get("user_id")
    if user_id is None:
        return None
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def get_business_profile(conn):
    return db.get_business_profile(conn)


def low_stock_products(conn):
    return conn.execute(
        "SELECT * FROM products WHERE active = 1 AND stock_qty <= reorder_level ORDER BY (stock_qty - reorder_level) ASC"
    ).fetchall()


@app.before_request
def require_login():
    if request.endpoint in PUBLIC_ENDPOINTS or request.endpoint is None:
        return None
    conn = db.get_db()
    if current_user(conn) is None:
        return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    conn = db.get_db()
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        user = conn.execute("SELECT * FROM users WHERE lower(email) = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def dashboard():
    conn = db.get_db()
    today = date.today().isoformat()
    month_start = date.today().replace(day=1).isoformat()

    total_products = conn.execute("SELECT COUNT(*) AS n FROM products WHERE active = 1").fetchone()["n"]
    stock_value = conn.execute("SELECT COALESCE(SUM(stock_qty * cost_price), 0) AS v FROM products WHERE active = 1").fetchone()["v"]
    low_stock = low_stock_products(conn)

    today_orders = conn.execute(
        "SELECT COUNT(*) AS n, COALESCE(SUM(i.total_amount), 0) AS revenue FROM invoices i JOIN sales_orders so ON so.id = i.order_id WHERE i.invoice_date = ? AND so.status = 'Completed'",
        (today,),
    ).fetchone()
    month_revenue = conn.execute(
        "SELECT COALESCE(SUM(i.total_amount), 0) AS revenue FROM invoices i JOIN sales_orders so ON so.id = i.order_id WHERE i.invoice_date >= ? AND so.status = 'Completed'",
        (month_start,),
    ).fetchone()["revenue"]

    pending_pos = conn.execute("SELECT COUNT(*) AS n FROM purchase_orders WHERE status = 'Draft'").fetchone()["n"]

    recent_orders = conn.execute(
        """SELECT so.id, so.order_number, so.order_date, so.status, c.name AS customer_name, i.total_amount
           FROM sales_orders so JOIN customers c ON c.id = so.customer_id
           LEFT JOIN invoices i ON i.order_id = so.id
           ORDER BY so.id DESC LIMIT 8"""
    ).fetchall()

    recent_movements = conn.execute(
        """SELECT sm.*, p.name AS product_name, p.sku FROM stock_movements sm
           JOIN products p ON p.id = sm.product_id
           ORDER BY sm.id DESC LIMIT 8"""
    ).fetchall()

    ar_account = conn.execute("SELECT * FROM gl_accounts WHERE code = '1100'").fetchone()
    ap_account = conn.execute("SELECT * FROM gl_accounts WHERE code = '2000'").fetchone()
    total_receivables = display_balance(conn, ar_account) if ar_account else 0
    total_payables = display_balance(conn, ap_account) if ap_account else 0
    bank_rows = conn.execute("SELECT * FROM bank_accounts WHERE is_active = 1").fetchall()
    cash_and_bank = sum(account_balance(conn, b["gl_account_id"]) for b in bank_rows)

    return render_template(
        "dashboard.html",
        title="Dashboard",
        total_products=total_products,
        stock_value=stock_value,
        low_stock=low_stock,
        today_orders=today_orders,
        month_revenue=month_revenue,
        pending_pos=pending_pos,
        recent_orders=recent_orders,
        recent_movements=recent_movements,
        total_receivables=total_receivables,
        total_payables=total_payables,
        cash_and_bank=cash_and_bank,
    )


# --- Products ---

@app.route("/products")
def products():
    conn = db.get_db()
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    low_only = request.args.get("low") == "1"

    sql = "SELECT * FROM products WHERE active = 1"
    params = []
    if q:
        sql += " AND (name LIKE ? OR sku LIKE ? OR brand LIKE ?)"
        params += [f"%{q}%", f"%{q}%", f"%{q}%"]
    if category:
        sql += " AND category = ?"
        params.append(category)
    if low_only:
        sql += " AND stock_qty <= reorder_level"
    sql += " ORDER BY name"

    items = conn.execute(sql, params).fetchall()
    return render_template(
        "products.html", title="Products", products=items, categories=CATEGORIES,
        q=q, category=category, low_only=low_only,
    )


@app.route("/products/new", methods=["POST"])
def new_product():
    conn = db.get_db()
    f = request.form
    sku = f["sku"].strip()
    if conn.execute("SELECT 1 FROM products WHERE sku = ?", (sku,)).fetchone():
        flash(f"SKU '{sku}' already exists.", "error")
        return redirect(url_for("products"))
    conn.execute(
        """INSERT INTO products (sku, name, category, brand, size, color, hsn_code, gst_rate, cost_price, sale_price, reorder_level, stock_qty)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (sku, f["name"], f["category"], f.get("brand", ""), f.get("size", ""), f.get("color", ""),
         f.get("hsn_code", "4202"), float(f.get("gst_rate", 18)), float(f.get("cost_price", 0)),
         float(f.get("sale_price", 0)), int(f.get("reorder_level", 5)), int(f.get("stock_qty", 0))),
    )
    pid = conn.execute("SELECT id FROM products WHERE sku = ?", (sku,)).fetchone()["id"]
    opening_qty = int(f.get("stock_qty", 0))
    if opening_qty > 0:
        conn.execute(
            "INSERT INTO stock_movements (product_id, movement_type, quantity, reference_type, notes) VALUES (?, 'in', ?, 'manual', 'Opening stock')",
            (pid, opening_qty),
        )
    conn.commit()
    flash(f"Product '{f['name']}' added.", "success")
    return redirect(url_for("products"))


@app.route("/products/<int:id>/edit", methods=["POST"])
def edit_product(id):
    conn = db.get_db()
    f = request.form
    conn.execute(
        """UPDATE products SET name = ?, category = ?, brand = ?, size = ?, color = ?, hsn_code = ?,
           gst_rate = ?, cost_price = ?, sale_price = ?, reorder_level = ? WHERE id = ?""",
        (f["name"], f["category"], f.get("brand", ""), f.get("size", ""), f.get("color", ""),
         f.get("hsn_code", "4202"), float(f.get("gst_rate", 18)), float(f.get("cost_price", 0)),
         float(f.get("sale_price", 0)), int(f.get("reorder_level", 5)), id),
    )
    conn.commit()
    flash("Product updated.", "success")
    return redirect(url_for("products"))


@app.route("/products/<int:id>/delete", methods=["POST"])
def delete_product(id):
    conn = db.get_db()
    conn.execute("UPDATE products SET active = 0 WHERE id = ?", (id,))
    conn.commit()
    flash("Product deactivated.", "success")
    return redirect(url_for("products"))


@app.route("/products/<int:id>/adjust-stock", methods=["POST"])
def adjust_stock(id):
    conn = db.get_db()
    f = request.form
    direction = f["direction"]
    qty = int(f["quantity"])
    notes = f.get("notes", "").strip() or "Manual adjustment"
    if qty <= 0:
        flash("Quantity must be positive.", "error")
        return redirect(url_for("products"))

    if direction == "in":
        conn.execute("UPDATE products SET stock_qty = stock_qty + ? WHERE id = ?", (qty, id))
        movement_type = "in"
    else:
        product = conn.execute("SELECT stock_qty FROM products WHERE id = ?", (id,)).fetchone()
        if product["stock_qty"] < qty:
            flash("Cannot remove more stock than is currently on hand.", "error")
            return redirect(url_for("products"))
        conn.execute("UPDATE products SET stock_qty = stock_qty - ? WHERE id = ?", (qty, id))
        movement_type = "out"

    conn.execute(
        "INSERT INTO stock_movements (product_id, movement_type, quantity, reference_type, notes) VALUES (?, ?, ?, 'manual', ?)",
        (id, movement_type, qty, notes),
    )
    conn.commit()
    flash("Stock adjusted.", "success")
    return redirect(url_for("products"))


# --- Stock movements log ---

@app.route("/stock-movements")
def stock_movements():
    conn = db.get_db()
    product_id = request.args.get("product_id", type=int)
    sql = """SELECT sm.*, p.name AS product_name, p.sku FROM stock_movements sm
             JOIN products p ON p.id = sm.product_id"""
    params = []
    if product_id:
        sql += " WHERE sm.product_id = ?"
        params.append(product_id)
    sql += " ORDER BY sm.id DESC LIMIT 200"
    movements = conn.execute(sql, params).fetchall()
    all_products = conn.execute("SELECT id, name, sku FROM products WHERE active = 1 ORDER BY name").fetchall()
    return render_template("stock_movements.html", title="Stock Movements", movements=movements,
                            all_products=all_products, selected_product_id=product_id)


# --- Suppliers ---

@app.route("/suppliers")
def suppliers():
    conn = db.get_db()
    items = conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
    return render_template("suppliers.html", title="Suppliers", suppliers=items)


@app.route("/suppliers/new", methods=["POST"])
def new_supplier():
    conn = db.get_db()
    f = request.form
    conn.execute(
        "INSERT INTO suppliers (name, contact_person, phone, email, address, state, gstin) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (f["name"], f.get("contact_person", ""), f.get("phone", ""), f.get("email", ""), f.get("address", ""), f.get("state", ""), f.get("gstin", "")),
    )
    conn.commit()
    flash("Supplier added.", "success")
    return redirect(url_for("suppliers"))


@app.route("/suppliers/<int:id>/edit", methods=["POST"])
def edit_supplier(id):
    conn = db.get_db()
    f = request.form
    conn.execute(
        "UPDATE suppliers SET name = ?, contact_person = ?, phone = ?, email = ?, address = ?, state = ?, gstin = ? WHERE id = ?",
        (f["name"], f.get("contact_person", ""), f.get("phone", ""), f.get("email", ""), f.get("address", ""), f.get("state", ""), f.get("gstin", ""), id),
    )
    conn.commit()
    flash("Supplier updated.", "success")
    return redirect(url_for("suppliers"))


@app.route("/suppliers/<int:id>/delete", methods=["POST"])
def delete_supplier(id):
    conn = db.get_db()
    in_use = conn.execute("SELECT 1 FROM purchase_orders WHERE supplier_id = ?", (id,)).fetchone()
    if in_use:
        flash("Cannot delete a supplier with existing purchase orders.", "error")
        return redirect(url_for("suppliers"))
    conn.execute("DELETE FROM suppliers WHERE id = ?", (id,))
    conn.commit()
    flash("Supplier deleted.", "success")
    return redirect(url_for("suppliers"))


# --- Customers ---

@app.route("/customers")
def customers():
    conn = db.get_db()
    items = conn.execute("SELECT * FROM customers ORDER BY name").fetchall()
    return render_template("customers.html", title="Customers", customers=items)


@app.route("/customers/new", methods=["POST"])
def new_customer():
    conn = db.get_db()
    f = request.form
    conn.execute(
        "INSERT INTO customers (name, phone, email, address, state, gstin) VALUES (?, ?, ?, ?, ?, ?)",
        (f["name"], f.get("phone", ""), f.get("email", ""), f.get("address", ""), f.get("state", ""), f.get("gstin", "")),
    )
    conn.commit()
    flash("Customer added.", "success")
    return redirect(url_for("customers"))


@app.route("/customers/<int:id>/edit", methods=["POST"])
def edit_customer(id):
    conn = db.get_db()
    f = request.form
    conn.execute(
        "UPDATE customers SET name = ?, phone = ?, email = ?, address = ?, state = ?, gstin = ? WHERE id = ?",
        (f["name"], f.get("phone", ""), f.get("email", ""), f.get("address", ""), f.get("state", ""), f.get("gstin", ""), id),
    )
    conn.commit()
    flash("Customer updated.", "success")
    return redirect(url_for("customers"))


@app.route("/customers/<int:id>/delete", methods=["POST"])
def delete_customer(id):
    conn = db.get_db()
    in_use = conn.execute("SELECT 1 FROM sales_orders WHERE customer_id = ?", (id,)).fetchone()
    if in_use:
        flash("Cannot delete a customer with existing orders.", "error")
        return redirect(url_for("customers"))
    conn.execute("DELETE FROM customers WHERE id = ?", (id,))
    conn.commit()
    flash("Customer deleted.", "success")
    return redirect(url_for("customers"))


# --- Purchase Orders ---

@app.route("/purchase-orders")
def purchase_orders():
    conn = db.get_db()
    items = conn.execute(
        """SELECT po.*, s.name AS supplier_name,
                  (SELECT COALESCE(SUM(quantity * unit_cost), 0) FROM purchase_order_items WHERE po_id = po.id) AS total
           FROM purchase_orders po JOIN suppliers s ON s.id = po.supplier_id
           ORDER BY po.id DESC"""
    ).fetchall()
    return render_template("purchase_orders.html", title="Purchase Orders", purchase_orders=items)


@app.route("/purchase-orders/new", methods=["GET", "POST"])
def new_purchase_order():
    conn = db.get_db()
    if request.method == "POST":
        f = request.form
        product_ids = request.form.getlist("product_id[]")
        quantities = request.form.getlist("quantity[]")
        unit_costs = request.form.getlist("unit_cost[]")

        lines = [(pid, qty, cost) for pid, qty, cost in zip(product_ids, quantities, unit_costs) if pid and qty]
        if not lines:
            flash("Add at least one product line.", "error")
            return redirect(url_for("new_purchase_order"))

        po_number = next_number(conn, "purchase_orders", "po_number", "PO")
        conn.execute(
            "INSERT INTO purchase_orders (po_number, supplier_id, status, order_date, notes) VALUES (?, ?, 'Draft', ?, ?)",
            (po_number, int(f["supplier_id"]), f.get("order_date") or date.today().isoformat(), f.get("notes", "")),
        )
        po_id = conn.execute("SELECT id FROM purchase_orders WHERE po_number = ?", (po_number,)).fetchone()["id"]
        for pid, qty, cost in lines:
            conn.execute(
                "INSERT INTO purchase_order_items (po_id, product_id, quantity, unit_cost) VALUES (?, ?, ?, ?)",
                (po_id, int(pid), int(qty), float(cost)),
            )
        conn.commit()
        flash(f"Purchase order {po_number} created.", "success")
        return redirect(url_for("view_purchase_order", id=po_id))

    suppliers_list = conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
    all_products = conn.execute("SELECT * FROM products WHERE active = 1 ORDER BY name").fetchall()
    return render_template("po_form.html", title="New Purchase Order", suppliers=suppliers_list,
                            all_products=all_products, now_date=date.today().isoformat())


@app.route("/purchase-orders/<int:id>")
def view_purchase_order(id):
    conn = db.get_db()
    po = conn.execute(
        "SELECT po.*, s.name AS supplier_name, s.address AS supplier_address, s.gstin AS supplier_gstin FROM purchase_orders po JOIN suppliers s ON s.id = po.supplier_id WHERE po.id = ?",
        (id,),
    ).fetchone()
    if po is None:
        abort(404)
    items = conn.execute(
        "SELECT poi.*, p.name AS product_name, p.sku FROM purchase_order_items poi JOIN products p ON p.id = poi.product_id WHERE poi.po_id = ?",
        (id,),
    ).fetchall()
    total = sum(i["quantity"] * i["unit_cost"] for i in items)
    return render_template("po_detail.html", title=po["po_number"], po=po, items=items, total=total)


@app.route("/purchase-orders/<int:id>/receive", methods=["POST"])
def receive_purchase_order(id):
    conn = db.get_db()
    po = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (id,)).fetchone()
    if po is None:
        abort(404)
    if po["status"] != "Draft":
        flash("Only draft purchase orders can be received.", "error")
        return redirect(url_for("view_purchase_order", id=id))

    items = conn.execute("SELECT * FROM purchase_order_items WHERE po_id = ?", (id,)).fetchall()
    today = date.today().isoformat()
    for item in items:
        conn.execute("UPDATE products SET stock_qty = stock_qty + ? WHERE id = ?", (item["quantity"], item["product_id"]))
        conn.execute(
            "INSERT INTO stock_movements (product_id, movement_type, quantity, reference_type, reference_id, notes, created_at) VALUES (?, 'in', ?, 'purchase_order', ?, 'PO received', ?)",
            (item["product_id"], item["quantity"], id, today),
        )
    conn.execute("UPDATE purchase_orders SET status = 'Received', received_date = ? WHERE id = ?", (today, id))

    supplier = conn.execute("SELECT * FROM suppliers WHERE id = ?", (po["supplier_id"],)).fetchone()
    business = get_business_profile(conn)
    items_for_totals = [
        {"quantity": i["quantity"], "unit_price": i["unit_cost"], "discount_pct": 0, "gst_rate": i["gst_rate"]}
        for i in items
    ]
    totals = compute_invoice_totals(items_for_totals, supplier["state"], business["state"])
    tax_total = totals["cgst_amount"] + totals["sgst_amount"] + totals["igst_amount"]

    bill_number = next_number(conn, "vendor_bills", "bill_number", "BILL")
    due_date = (date.today() + timedelta(days=30)).isoformat()
    conn.execute(
        "INSERT INTO vendor_bills (bill_number, supplier_id, po_id, bill_date, due_date, amount, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (bill_number, po["supplier_id"], id, today, due_date, totals["total_amount"], f"Auto-generated on receipt of {po['po_number']}"),
    )

    accounts = account_codes(conn)
    post_journal_entry(
        conn, today, f"Purchase order {po['po_number']} received — bill {bill_number}", "purchase_order", id,
        [
            {"account_id": accounts["1200"], "debit": totals["taxable_amount"], "credit": 0, "description": "Inventory"},
            {"account_id": accounts["1300"], "debit": tax_total, "credit": 0, "description": "GST Input Credit"},
            {"account_id": accounts["2000"], "debit": 0, "credit": totals["total_amount"], "description": f"Bill {bill_number}"},
        ],
    )

    conn.commit()
    flash(f"Purchase order {po['po_number']} received — stock updated, bill {bill_number} created.", "success")
    return redirect(url_for("view_purchase_order", id=id))


@app.route("/purchase-orders/<int:id>/cancel", methods=["POST"])
def cancel_purchase_order(id):
    conn = db.get_db()
    po = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (id,)).fetchone()
    if po is None:
        abort(404)
    if po["status"] != "Draft":
        flash("Only draft purchase orders can be cancelled.", "error")
        return redirect(url_for("view_purchase_order", id=id))
    conn.execute("UPDATE purchase_orders SET status = 'Cancelled' WHERE id = ?", (id,))
    conn.commit()
    flash(f"Purchase order {po['po_number']} cancelled.", "success")
    return redirect(url_for("purchase_orders"))


# --- Sales Orders / Invoices ---

@app.route("/orders")
def orders():
    conn = db.get_db()
    items = conn.execute(
        """SELECT so.*, c.name AS customer_name, i.invoice_number, i.total_amount
           FROM sales_orders so JOIN customers c ON c.id = so.customer_id
           LEFT JOIN invoices i ON i.order_id = so.id
           ORDER BY so.id DESC"""
    ).fetchall()
    return render_template("orders.html", title="Orders", orders=items)


@app.route("/orders/new", methods=["GET", "POST"])
def new_order():
    conn = db.get_db()
    if request.method == "POST":
        f = request.form
        customer_id = int(f["customer_id"])
        product_ids = request.form.getlist("product_id[]")
        quantities = request.form.getlist("quantity[]")
        discounts = request.form.getlist("discount_pct[]")

        lines = [(pid, qty, disc) for pid, qty, disc in zip(product_ids, quantities, discounts) if pid and qty]
        if not lines:
            flash("Add at least one product line.", "error")
            return redirect(url_for("new_order"))

        customer = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
        business = get_business_profile(conn)

        resolved = []
        for pid, qty, disc in lines:
            qty = int(qty)
            disc = float(disc or 0)
            product = conn.execute("SELECT * FROM products WHERE id = ?", (int(pid),)).fetchone()
            if qty > product["stock_qty"]:
                flash(f"Not enough stock for {product['name']} (have {product['stock_qty']}, need {qty}).", "error")
                return redirect(url_for("new_order"))
            resolved.append({"product": product, "quantity": qty, "discount_pct": disc})

        order_date = f.get("order_date") or date.today().isoformat()
        order_number = next_number(conn, "sales_orders", "order_number", "SO")
        conn.execute(
            "INSERT INTO sales_orders (order_number, customer_id, status, order_date, notes) VALUES (?, ?, 'Completed', ?, ?)",
            (order_number, customer_id, order_date, f.get("notes", "")),
        )
        order_id = conn.execute("SELECT id FROM sales_orders WHERE order_number = ?", (order_number,)).fetchone()["id"]

        items_for_totals = []
        for line in resolved:
            product = line["product"]
            conn.execute(
                "INSERT INTO sales_order_items (order_id, product_id, quantity, unit_price, discount_pct, gst_rate) VALUES (?, ?, ?, ?, ?, ?)",
                (order_id, product["id"], line["quantity"], product["sale_price"], line["discount_pct"], product["gst_rate"]),
            )
            conn.execute("UPDATE products SET stock_qty = stock_qty - ? WHERE id = ?", (line["quantity"], product["id"]))
            conn.execute(
                "INSERT INTO stock_movements (product_id, movement_type, quantity, reference_type, reference_id, notes, created_at) VALUES (?, 'out', ?, 'sales_order', ?, 'Order shipped', ?)",
                (product["id"], line["quantity"], order_id, order_date),
            )
            items_for_totals.append({
                "quantity": line["quantity"], "unit_price": product["sale_price"],
                "discount_pct": line["discount_pct"], "gst_rate": product["gst_rate"],
            })

        totals = compute_invoice_totals(items_for_totals, customer["state"], business["state"])
        invoice_number = next_number(conn, "invoices", "invoice_number", "SGP-INV")
        conn.execute(
            """INSERT INTO invoices (invoice_number, order_id, invoice_date, place_of_supply, is_interstate,
                                      subtotal, discount_total, taxable_amount, cgst_amount, sgst_amount, igst_amount, total_amount)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                invoice_number, order_id, order_date, customer["state"] or business["state"], int(totals["is_interstate"]),
                totals["subtotal"], totals["discount_total"], totals["taxable_amount"],
                totals["cgst_amount"], totals["sgst_amount"], totals["igst_amount"], totals["total_amount"],
            ),
        )

        tax_total = totals["cgst_amount"] + totals["sgst_amount"] + totals["igst_amount"]
        cogs_total = sum(line["quantity"] * line["product"]["cost_price"] for line in resolved)
        accounts = account_codes(conn)
        post_journal_entry(
            conn, order_date, f"Order {order_number} — invoice {invoice_number}", "sales_order", order_id,
            [
                {"account_id": accounts["1100"], "debit": totals["total_amount"], "credit": 0, "description": "Accounts Receivable"},
                {"account_id": accounts["4000"], "debit": 0, "credit": totals["taxable_amount"], "description": "Sales Revenue"},
                {"account_id": accounts["2100"], "debit": 0, "credit": tax_total, "description": "GST Output Payable"},
            ],
        )
        post_journal_entry(
            conn, order_date, f"Order {order_number} — cost of goods sold", "sales_order", order_id,
            [
                {"account_id": accounts["5000"], "debit": cogs_total, "credit": 0, "description": "Cost of Goods Sold"},
                {"account_id": accounts["1200"], "debit": 0, "credit": cogs_total, "description": "Inventory"},
            ],
        )

        conn.commit()
        flash(f"Order {order_number} created — invoice {invoice_number} generated.", "success")
        return redirect(url_for("view_order", id=order_id))

    customers_list = conn.execute("SELECT * FROM customers ORDER BY name").fetchall()
    all_products = conn.execute("SELECT * FROM products WHERE active = 1 ORDER BY name").fetchall()
    business = get_business_profile(conn)
    return render_template("order_form.html", title="New Order", customers=customers_list,
                            all_products=all_products, business=business, now_date=date.today().isoformat())


@app.route("/orders/<int:id>")
def view_order(id):
    conn = db.get_db()
    order = conn.execute(
        "SELECT so.*, c.name AS customer_name, c.address AS customer_address, c.state AS customer_state, c.gstin AS customer_gstin, c.phone AS customer_phone FROM sales_orders so JOIN customers c ON c.id = so.customer_id WHERE so.id = ?",
        (id,),
    ).fetchone()
    if order is None:
        abort(404)
    items = conn.execute(
        "SELECT soi.*, p.name AS product_name, p.sku, p.hsn_code FROM sales_order_items soi JOIN products p ON p.id = soi.product_id WHERE soi.order_id = ?",
        (id,),
    ).fetchall()
    invoice = conn.execute("SELECT * FROM invoices WHERE order_id = ?", (id,)).fetchone()
    business = get_business_profile(conn)
    return render_template("invoice.html", title=order["order_number"], order=order, items=items,
                            invoice=invoice, business=business)


@app.route("/orders/<int:id>/cancel", methods=["POST"])
def cancel_order(id):
    conn = db.get_db()
    order = conn.execute("SELECT * FROM sales_orders WHERE id = ?", (id,)).fetchone()
    if order is None:
        abort(404)
    if order["status"] != "Completed":
        flash("This order is already cancelled.", "error")
        return redirect(url_for("view_order", id=id))

    items = conn.execute("SELECT * FROM sales_order_items WHERE order_id = ?", (id,)).fetchall()
    today = date.today().isoformat()
    for item in items:
        conn.execute("UPDATE products SET stock_qty = stock_qty + ? WHERE id = ?", (item["quantity"], item["product_id"]))
        conn.execute(
            "INSERT INTO stock_movements (product_id, movement_type, quantity, reference_type, reference_id, notes, created_at) VALUES (?, 'in', ?, 'sales_order', ?, 'Order cancelled — stock restored', ?)",
            (item["product_id"], item["quantity"], id, today),
        )
    conn.execute("UPDATE sales_orders SET status = 'Cancelled' WHERE id = ?", (id,))
    reverse_journal_entries(conn, "sales_order", id, today, f"Order {order['order_number']} cancelled — reversing entries")
    conn.commit()
    flash(f"Order {order['order_number']} cancelled and stock restored.", "success")
    return redirect(url_for("view_order", id=id))


# --- Settings ---

@app.route("/settings", methods=["GET", "POST"])
def settings():
    conn = db.get_db()
    if request.method == "POST":
        f = request.form
        conn.execute(
            "UPDATE business_profile SET name = ?, address = ?, city = ?, state = ?, pincode = ?, gstin = ?, phone = ?, email = ? WHERE id = 1",
            (f["name"], f["address"], f["city"], f["state"], f["pincode"], f["gstin"], f["phone"], f["email"]),
        )
        conn.commit()
        flash("Business profile updated.", "success")
        return redirect(url_for("settings"))
    business = get_business_profile(conn)
    return render_template("settings.html", title="Settings", business=business)


@app.context_processor
def inject_globals():
    conn = db.get_db()
    user = current_user(conn)
    low_stock_count = 0
    overdue_payables_count = 0
    overdue_receivables_count = 0
    if user:
        low_stock_count = conn.execute(
            "SELECT COUNT(*) AS n FROM products WHERE active = 1 AND stock_qty <= reorder_level"
        ).fetchone()["n"]
        today = date.today().isoformat()
        overdue_payables_count = conn.execute(
            """SELECT COUNT(*) AS n FROM vendor_bills vb
               WHERE vb.due_date IS NOT NULL AND vb.due_date < ?
               AND vb.amount > COALESCE((SELECT SUM(amount) FROM payments_made pm WHERE pm.bill_id = vb.id), 0)""",
            (today,),
        ).fetchone()["n"]
        overdue_cutoff = (date.today() - timedelta(days=30)).isoformat()
        overdue_receivables_count = conn.execute(
            """SELECT COUNT(*) AS n FROM invoices i JOIN sales_orders so ON so.id = i.order_id
               WHERE so.status = 'Completed' AND i.invoice_date < ?
               AND i.total_amount > COALESCE((SELECT SUM(amount) FROM payments_received pr WHERE pr.invoice_id = i.id), 0)""",
            (overdue_cutoff,),
        ).fetchone()["n"]
    return {
        "current_user": user,
        "low_stock_count": low_stock_count,
        "overdue_payables_count": overdue_payables_count,
        "overdue_receivables_count": overdue_receivables_count,
    }


if __name__ == "__main__":
    app.run(debug=True, port=8060)
