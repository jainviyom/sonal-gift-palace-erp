def next_number(conn, table, number_column, prefix):
    row = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()
    seq = row["n"] + 1
    return f"{prefix}-{seq:04d}"


def compute_invoice_totals(items, customer_state, business_state):
    """items: iterable of dicts with quantity, unit_price, discount_pct, gst_rate."""
    subtotal = 0.0
    discount_total = 0.0
    taxable_amount = 0.0
    gst_total = 0.0

    for item in items:
        line_gross = item["quantity"] * item["unit_price"]
        line_discount = line_gross * (item["discount_pct"] / 100)
        line_taxable = line_gross - line_discount
        line_gst = line_taxable * (item["gst_rate"] / 100)

        subtotal += line_gross
        discount_total += line_discount
        taxable_amount += line_taxable
        gst_total += line_gst

    is_interstate = bool(customer_state) and customer_state.strip().lower() != business_state.strip().lower()

    if is_interstate:
        cgst = 0.0
        sgst = 0.0
        igst = gst_total
    else:
        cgst = gst_total / 2
        sgst = gst_total / 2
        igst = 0.0

    total_amount = taxable_amount + gst_total

    return {
        "subtotal": round(subtotal, 2),
        "discount_total": round(discount_total, 2),
        "taxable_amount": round(taxable_amount, 2),
        "cgst_amount": round(cgst, 2),
        "sgst_amount": round(sgst, 2),
        "igst_amount": round(igst, 2),
        "total_amount": round(total_amount, 2),
        "is_interstate": is_interstate,
    }
