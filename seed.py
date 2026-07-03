import sqlite3
from datetime import date, timedelta
from pathlib import Path

from werkzeug.security import generate_password_hash

from billing import compute_invoice_totals, next_number

DB_PATH = Path(__file__).parent / "erp.db"
SCHEMA_PATH = Path(__file__).parent / "schema.sql"

DEMO_PASSWORD = "sonal1234"

# Fixed anchor so "today"-relative demo data (recent orders, stock) stays
# meaningful no matter when this seed is actually run.
ANCHOR_DATE = date(2026, 7, 3)

BUSINESS_STATE = "Uttar Pradesh"


def run():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_PATH.read_text())
    cur = conn.cursor()

    # --- Business profile ---
    cur.execute(
        """INSERT INTO business_profile (id, name, address, city, state, pincode, gstin, phone, email)
           VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            "Sonal Gift Palace",
            "14 Mall Road, Nayaganj",
            "Kanpur",
            BUSINESS_STATE,
            "208001",
            "09ABCPS1234F1Z5",
            "9198765xxxxx",
            "sonalgiftpalace@example.com",
        ),
    )

    # --- Users ---
    pw_hash = generate_password_hash(DEMO_PASSWORD, method="pbkdf2:sha256")
    cur.execute(
        "INSERT INTO users (name, role, email, password_hash) VALUES ('Store Admin', 'Admin', 'admin@sonalgiftpalace.in', ?)",
        (pw_hash,),
    )

    # --- Suppliers ---
    suppliers = [
        ("VIP Industries - Regional C&F", "Rakesh Malhotra", "9811100001", "vip.cf@example.com", "Sector 5, Noida, UP", "09VIPIN1000A1Z1"),
        ("Safari Industries Agency", "Meena Kapoor", "9811100002", "safari.agency@example.com", "Industrial Area, Kanpur, UP", "09SAFAR2000B1Z2"),
        ("Skybags Wholesale Hub", "Arvind Singh", "9811100003", "skybags.hub@example.com", "Civil Lines, Kanpur, UP", "09SKYBG3000C1Z3"),
        ("Shakti School Bag Manufacturers", "Deepak Verma", "9811100004", "shakti.bags@example.com", "Panki Industrial Estate, Kanpur, UP", "09SHKTI4000D1Z4"),
    ]
    supplier_ids = {}
    for name, contact, phone, email, address, gstin in suppliers:
        cur.execute(
            "INSERT INTO suppliers (name, contact_person, phone, email, address, gstin) VALUES (?, ?, ?, ?, ?, ?)",
            (name, contact, phone, email, address, gstin),
        )
        supplier_ids[name] = cur.lastrowid

    # --- Customers (retail shops that buy from the distributor) ---
    customers = [
        ("Krishna Bag Store", "9822200001", "krishnabags@example.com", "Mall Road, Kanpur", "Uttar Pradesh", "09KRSHN5000E1Z5"),
        ("New Model Bag House", "9822200002", "newmodelbags@example.com", "Naveen Market, Kanpur", "Uttar Pradesh", ""),
        ("Agarwal Traders", "9822200003", "agarwaltraders@example.com", "Chowk Bazaar, Kanpur", "Uttar Pradesh", "09AGRWL6000F1Z6"),
        ("Lucky Bag Corner", "9822200004", "luckybagcorner@example.com", "Station Road, Kanpur", "Uttar Pradesh", ""),
        ("Shree Ganesh Bag Emporium", "9822200005", "shreeganesh@example.com", "Sadar Bazaar, Kanpur", "Uttar Pradesh", ""),
        ("Delhi Handbag Traders", "9822200006", "delhihandbag@example.com", "Sadar Bazaar, Delhi", "Delhi", "07DELHT7000G1Z7"),
    ]
    customer_ids = {}
    for name, phone, email, address, state, gstin in customers:
        cur.execute(
            "INSERT INTO customers (name, phone, email, address, state, gstin) VALUES (?, ?, ?, ?, ?, ?)",
            (name, phone, email, address, state, gstin),
        )
        customer_ids[name] = cur.lastrowid

    # --- Products --- (category, name, brand, size, color, hsn, gst_rate, cost, sale, reorder, stock)
    products = [
        ("Suitcase", "Hardside Trolley 24-inch", "VIP", "24 inch", "Black", "4202", 18, 1650, 2250, 8, 22),
        ("Suitcase", "Hardside Trolley 28-inch", "VIP", "28 inch", "Navy Blue", "4202", 18, 2100, 2850, 6, 14),
        ("Suitcase", "Softside Cabin Bag 20-inch", "Safari", "20 inch", "Grey", "4202", 18, 1200, 1650, 10, 30),
        ("Trolley Bag", "4-Wheel Spinner 26-inch", "Safari", "26 inch", "Maroon", "4202", 18, 1800, 2450, 6, 9),
        ("Trolley Bag", "Kids Trolley Bag 18-inch", "American Tourister", "18 inch", "Blue Print", "4202", 18, 950, 1350, 8, 4),
        ("Backpack", "Laptop Backpack 32L", "Skybags", "32 L", "Black", "4202", 18, 750, 1100, 15, 40),
        ("Backpack", "Casual Daypack 20L", "Wildcraft", "20 L", "Olive", "4202", 18, 480, 720, 15, 25),
        ("School Bag", "Junior School Bag 15-inch", "Shakti", "15 inch", "Red", "4202", 12, 260, 420, 20, 55),
        ("School Bag", "Senior School Bag 18-inch", "Shakti", "18 inch", "Black", "4202", 12, 310, 490, 20, 48),
        ("School Bag", "Wheeled School Bag 16-inch", "Genie", "16 inch", "Pink", "4202", 12, 520, 780, 12, 6),
        ("Duffel Bag", "Travel Duffel 55L", "Wildcraft", "55 L", "Grey", "4202", 18, 620, 950, 10, 18),
        ("Duffel Bag", "Gym Duffel 35L", "Skybags", "35 L", "Black", "4202", 18, 420, 650, 10, 3),
        ("Carry Bag", "Non-Woven Carry Bag (Pack of 100)", "House Brand", "Medium", "Assorted", "3923", 18, 380, 550, 25, 60),
        ("Carry Bag", "Jute Shopping Bag", "House Brand", "Standard", "Natural", "4202", 12, 55, 90, 40, 5),
        ("Suitcase", "Polycarbonate Hardside 22-inch", "American Tourister", "22 inch", "Red", "4202", 18, 1900, 2600, 8, 11),
        ("Backpack", "Office Backpack 25L", "VIP", "25 L", "Charcoal", "4202", 18, 700, 1050, 12, 20),
        ("Trolley Bag", "Duffel Trolley 22-inch", "Safari", "22 inch", "Green", "4202", 18, 1400, 1950, 8, 7),
        ("School Bag", "Nursery Bag with Pouch", "Genie", "12 inch", "Multicolor", "4202", 12, 180, 300, 20, 33),
    ]
    product_ids = {}
    for category, name, brand, size, color, hsn, gst, cost, sale, reorder, stock in products:
        cur.execute(
            """INSERT INTO products (sku, name, category, brand, size, color, hsn_code, gst_rate, cost_price, sale_price, reorder_level, stock_qty)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("TEMP", name, category, brand, size, color, hsn, gst, cost, sale, reorder, stock),
        )
        pid = cur.lastrowid
        sku = f"SGP-{pid:04d}"
        cur.execute("UPDATE products SET sku = ? WHERE id = ?", (sku, pid))
        product_ids[name] = pid
        if stock > 0:
            cur.execute(
                "INSERT INTO stock_movements (product_id, movement_type, quantity, reference_type, notes, created_at) VALUES (?, 'in', ?, 'manual', 'Opening stock', ?)",
                (pid, stock, (ANCHOR_DATE - timedelta(days=60)).isoformat()),
            )

    # --- A received purchase order (adds stock on top of opening balances) ---
    po_items = [
        ("Laptop Backpack 32L", 20, 750),
        ("Casual Daypack 20L", 15, 480),
    ]
    cur.execute(
        "INSERT INTO purchase_orders (po_number, supplier_id, status, order_date, received_date, notes) VALUES (?, ?, 'Received', ?, ?, '')",
        (
            next_number(conn, "purchase_orders", "po_number", "PO"),
            supplier_ids["Skybags Wholesale Hub"],
            (ANCHOR_DATE - timedelta(days=10)).isoformat(),
            (ANCHOR_DATE - timedelta(days=8)).isoformat(),
        ),
    )
    po_id = cur.lastrowid
    for name, qty, cost in po_items:
        pid = product_ids[name]
        cur.execute(
            "INSERT INTO purchase_order_items (po_id, product_id, quantity, unit_cost) VALUES (?, ?, ?, ?)",
            (po_id, pid, qty, cost),
        )
        cur.execute("UPDATE products SET stock_qty = stock_qty + ? WHERE id = ?", (qty, pid))
        cur.execute(
            "INSERT INTO stock_movements (product_id, movement_type, quantity, reference_type, reference_id, notes, created_at) VALUES (?, 'in', ?, 'purchase_order', ?, 'PO received', ?)",
            (pid, qty, po_id, (ANCHOR_DATE - timedelta(days=8)).isoformat()),
        )

    # --- A draft purchase order awaiting receipt ---
    cur.execute(
        "INSERT INTO purchase_orders (po_number, supplier_id, status, order_date, received_date, notes) VALUES (?, ?, 'Draft', ?, NULL, 'Follow up on kids trolley restock')",
        (
            next_number(conn, "purchase_orders", "po_number", "PO"),
            supplier_ids["VIP Industries - Regional C&F"],
            (ANCHOR_DATE - timedelta(days=2)).isoformat(),
        ),
    )
    draft_po_id = cur.lastrowid
    for name, qty, cost in [("Kids Trolley Bag 18-inch", 15, 950), ("Gym Duffel 35L", 20, 420)]:
        cur.execute(
            "INSERT INTO purchase_order_items (po_id, product_id, quantity, unit_cost) VALUES (?, ?, ?, ?)",
            (draft_po_id, product_ids[name], qty, cost),
        )

    # --- Sales orders + invoices over the last few weeks ---
    sales = [
        ("Krishna Bag Store", 25, [("Hardside Trolley 24-inch", 2, 0), ("Laptop Backpack 32L", 3, 0)]),
        ("New Model Bag House", 20, [("Junior School Bag 15-inch", 10, 5), ("Senior School Bag 18-inch", 10, 5)]),
        ("Agarwal Traders", 14, [("Casual Daypack 20L", 6, 0), ("Travel Duffel 55L", 4, 0)]),
        ("Lucky Bag Corner", 9, [("Softside Cabin Bag 20-inch", 4, 0), ("4-Wheel Spinner 26-inch", 2, 0)]),
        ("Delhi Handbag Traders", 6, [("Polycarbonate Hardside 22-inch", 3, 10), ("Office Backpack 25L", 5, 0)]),
        ("Shree Ganesh Bag Emporium", 3, [("Non-Woven Carry Bag (Pack of 100)", 8, 0), ("Nursery Bag with Pouch", 12, 0)]),
        ("Krishna Bag Store", 1, [("Wheeled School Bag 16-inch", 2, 0), ("Gym Duffel 35L", 3, 0)]),
        ("Agarwal Traders", 0, [("Hardside Trolley 28-inch", 1, 0), ("Duffel Trolley 22-inch", 2, 0)]),
    ]

    for customer_name, days_ago, lines in sales:
        order_date = (ANCHOR_DATE - timedelta(days=days_ago)).isoformat()
        customer_id = customer_ids[customer_name]
        customer_state = dict((n, s) for n, _, _, _, s, _ in customers)[customer_name]

        cur.execute(
            "INSERT INTO sales_orders (order_number, customer_id, status, order_date, notes) VALUES (?, ?, 'Completed', ?, '')",
            (next_number(conn, "sales_orders", "order_number", "SO"), customer_id, order_date),
        )
        order_id = cur.lastrowid

        items_for_totals = []
        for name, qty, discount_pct in lines:
            pid = product_ids[name]
            price_row = cur.execute("SELECT sale_price, gst_rate FROM products WHERE id = ?", (pid,)).fetchone()
            unit_price, gst_rate = price_row
            cur.execute(
                "INSERT INTO sales_order_items (order_id, product_id, quantity, unit_price, discount_pct, gst_rate) VALUES (?, ?, ?, ?, ?, ?)",
                (order_id, pid, qty, unit_price, discount_pct, gst_rate),
            )
            cur.execute("UPDATE products SET stock_qty = stock_qty - ? WHERE id = ?", (qty, pid))
            cur.execute(
                "INSERT INTO stock_movements (product_id, movement_type, quantity, reference_type, reference_id, notes, created_at) VALUES (?, 'out', ?, 'sales_order', ?, 'Order shipped', ?)",
                (pid, qty, order_id, order_date),
            )
            items_for_totals.append({"quantity": qty, "unit_price": unit_price, "discount_pct": discount_pct, "gst_rate": gst_rate})

        totals = compute_invoice_totals(items_for_totals, customer_state, BUSINESS_STATE)
        cur.execute(
            """INSERT INTO invoices (invoice_number, order_id, invoice_date, place_of_supply, is_interstate,
                                      subtotal, discount_total, taxable_amount, cgst_amount, sgst_amount, igst_amount, total_amount)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                next_number(conn, "invoices", "invoice_number", "SGP-INV"),
                order_id,
                order_date,
                customer_state or BUSINESS_STATE,
                int(totals["is_interstate"]),
                totals["subtotal"],
                totals["discount_total"],
                totals["taxable_amount"],
                totals["cgst_amount"],
                totals["sgst_amount"],
                totals["igst_amount"],
                totals["total_amount"],
            ),
        )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    run()
    print(f"Seeded {DB_PATH} with demo data. Login: admin@sonalgiftpalace.in / {DEMO_PASSWORD}")
