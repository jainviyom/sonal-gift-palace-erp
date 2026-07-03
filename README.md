# Sonal Gift Palace — Inventory & Order Management

The first module of a small-business ERP for Sonal Gift Palace (a distributor of suitcases,
trolley bags, backpacks, school bags and carry bags): product/inventory tracking, purchase
orders from suppliers, sales orders to retail customers, and GST invoicing.

## Stack

Flask + SQLite + Tailwind (CDN) + vanilla JS. No Node/build step required.

## Setup

```bash
pip3 install -r requirements.txt
python3 seed.py      # (re)creates erp.db with demo data — wipes existing data
python3 app.py        # http://127.0.0.1:8060
```

Demo login: `admin@sonalgiftpalace.in` / `sonal1234`

## Structure

- `app.py` — routes / business logic
- `db.py` — SQLite connection helper
- `billing.py` — invoice number generation + GST total calculation (shared by app.py and seed.py)
- `schema.sql` / `seed.py` — schema + demo data
- `templates/` — Jinja pages, one per screen (dashboard, products, stock movements, purchase
  orders, orders/invoice, suppliers, customers, settings)
- `static/js/app.js` — modal handling + dynamic line-item builder for purchase/sales order forms

## How it works

- **Products** carry category, brand, size, color, HSN code, GST rate, cost/sale price, reorder
  level, and current stock. Every stock change is logged to `stock_movements`.
- **Purchase Orders** are created as `Draft`; marking one **Received** adds stock for each line
  item and logs the movement. Only draft POs can be received or cancelled.
- **Orders** double as sales + billing: creating one immediately deducts stock and generates a
  GST invoice (blocked if requested quantity exceeds stock on hand). Cancelling an order restores
  the stock it had taken.
- **GST**: if the customer's state matches the business's state (Settings page), the invoice
  splits tax into CGST + SGST; otherwise it applies IGST. HSN code and rate are set per product.
- **Dashboard** surfaces active product count, stock value at cost, today's orders/revenue, this
  month's revenue, low-stock alerts, and the most recent orders and stock movements.

## Notes / next steps

- Business profile (name, address, GSTIN, state) lives under **Settings** — update it before
  billing real customers; the seeded values (Kanpur, UP) are placeholders.
- Single shared login for now; add per-user roles/permissions if more than one person needs
  access with different rights.
- Natural next modules for the broader ERP: expense tracking, supplier payments/ledger, and
  a proper sales/reports view beyond the dashboard tiles.
