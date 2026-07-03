# Sonal Gift Palace ERP — Inventory & Order Management

Version 1.0 · Prepared for internal use · Repository: github.com/jainviyom/sonal-gift-palace-erp

---

## 1. Executive Summary

Sonal Gift Palace ERP is the first module of a planned small-business ERP system built for Sonal
Gift Palace, a distributor of suitcases, trolley bags, backpacks, school bags, and carry bags. This
module covers **inventory management** (products, stock levels, stock movement history) and
**order management** (purchase orders from suppliers, sales orders to retail customers, and GST
tax invoicing).

Every stock change — whether from receiving a purchase order, billing a sales order, cancelling
either, or a manual correction — is written to a single stock-movement ledger, so stock-on-hand is
always a computed, auditable fact rather than a number someone edits directly. Sales orders double
as invoices: creating one immediately deducts stock and produces a GST-compliant tax invoice
(CGST+SGST for in-state customers, IGST for out-of-state), computed from the business's own
profile and each customer's state.

The application deliberately uses the same minimal, dependency-light stack as the author's
previous project (`smb-crm`): Python/Flask, SQLite, server-rendered HTML, vanilla JS — no Node.js
build step, so it runs and deploys the same way locally and in production.

---

## 2. Business Requirements Document (BRD)

### 2.1 Purpose & Background

Sonal Gift Palace currently runs on manual/ad-hoc record keeping for stock and billing. As a
distributor buying stock from manufacturers (VIP, Safari, Skybags, local school-bag makers) and
reselling to retail shops, the business needs to know what it has on hand, what it's owed by whom,
and what it owes suppliers — and it needs GST-correct invoices for every sale. This module
replaces manual stock tracking and ad-hoc billing with a single system of record, as the first
step toward a full ERP (inventory today; expenses, supplier ledgers, and richer reporting planned
next).

### 2.2 Business Objectives

| # | Objective |
|---|---|
| 1 | Always know current stock on hand per product, without a manual stock count. |
| 2 | Get a proactive low-stock alert before a product actually runs out. |
| 3 | Turn a supplier delivery into a stock increase with one action, with a record of what was ordered vs. received. |
| 4 | Turn a customer sale into a stock decrease and a GST-correct invoice in one step, blocking sales that would oversell stock. |
| 5 | Produce invoices that are correct under Indian GST rules (CGST+SGST vs. IGST) without the operator having to calculate tax by hand. |
| 6 | Keep a full audit trail of every stock change (what moved, how much, why, and when). |
| 7 | Keep the system cheap to run and simple enough for a small business to operate without dedicated IT support. |

### 2.3 Target Users / Personas

| Persona | Description | Primary needs |
|---|---|---|
| Store Owner / Operator (e.g. the father-in-law running Sonal Gift Palace) | Manages day-to-day stock, billing, and supplier orders | Fast order entry, clear stock visibility, correct GST invoices, low-stock warnings |
| Counter Staff | Bills walk-in/phone orders for retail-shop customers | Simple order form, fast product lookup, printable invoice |
| Prospective user / evaluator | Someone trying the app via a shared link | Demo login, realistic seeded data (real product/brand names), obvious navigation |

### 2.4 Scope — In Scope (delivered)

- **Session-based login** guarding every page except the login screen
- **Product catalog**: category, brand, size, color, HSN code, GST rate, cost price, sale price,
  reorder level, and live stock quantity; create, edit, and deactivate (soft-delete) products
- **Manual stock adjustment** (stock in / stock out) with a required reason, for corrections,
  damage write-offs, etc.
- **Stock movement ledger**: every stock change (purchase receipt, order shipment, order
  cancellation, manual adjustment) is logged with type, quantity, reference, and timestamp;
  filterable by product
- **Suppliers**: CRUD, with delete blocked if the supplier has existing purchase orders
- **Purchase Orders**: create as Draft with multiple line items; **Mark Received** adds stock for
  every line item and logs the movement; Cancel available while still Draft
- **Customers**: CRUD (including the state used for GST calculation), with delete blocked if the
  customer has existing orders
- **Orders (sales + billing combined)**: creating an order immediately deducts stock, blocks the
  submission if requested quantity exceeds stock on hand, and generates a GST tax invoice in the
  same transaction
- **GST invoicing**: HSN code and GST rate per product; CGST+SGST split when the customer's state
  matches the business's state, IGST otherwise; sequential invoice numbering
- **Order cancellation**: restores the stock the order had taken and marks the order Cancelled
  (invoice record is retained for audit)
- **Business Profile / Settings**: business name, address, GSTIN, state, phone, email — drives the
  invoice header and the intrastate/interstate GST decision
- **Dashboard**: active product count, stock value at cost, today's order count & revenue, this
  month's revenue, low-stock alert list, recent orders, recent stock movements, pending (Draft)
  purchase order count
- Printable invoice view (browser print, no PDF dependency)
- Public deployment support via a Render Blueprint (`render.yaml`)

### 2.5 Scope — Out of Scope (current version) / Roadmap

| Item | Status |
|---|---|
| Persistent data storage across redeploys | Not guaranteed on a free hosting tier with an ephemeral disk — see §8.3 |
| Multi-user roles / permissions | Not started — every logged-in user has full access to every module |
| Supplier payment / accounts-payable ledger | Not started — planned as a future ERP module |
| Expense tracking | Not started — planned as a future ERP module |
| Reporting beyond the dashboard tiles | Not started — no dedicated reports page yet (e.g. sales-by-category, GST filing summary) |
| Partial purchase-order receipt (multiple deliveries per PO) | Not started — a PO is received in full, in one action |
| Barcode scanning / label printing | Not started |
| Password reset / self-service account creation | Not started — a single admin account is seeded |

### 2.6 Functional Requirements

| Module | Requirement |
|---|---|
| Authentication | Require a valid login (email + password) before any page loads; provide logout |
| Dashboard | Show active product count and stock value (quantity × cost price), computed live |
| Dashboard | Show today's completed-order count and revenue, and this month's completed revenue |
| Dashboard | List products at or below their reorder level, most urgent first |
| Dashboard | List the 8 most recent orders and 8 most recent stock movements |
| Products | List all active products with search (name/SKU/brand) and category/low-stock filters |
| Products | Support create, edit, and deactivate (soft-delete, not a hard delete) of a product |
| Products | Support a manual stock adjustment (in/out) with a quantity and a reason, logged to the ledger |
| Products | Block a stock-out adjustment that would take stock below zero |
| Stock Movements | List all stock movements (newest first), optionally filtered to one product |
| Suppliers | Support create, edit, and delete of a supplier; block delete if the supplier has purchase orders |
| Customers | Support create, edit, and delete of a customer; block delete if the customer has orders |
| Purchase Orders | Create a Draft PO for one supplier with one or more product/quantity/unit-cost line items |
| Purchase Orders | "Mark Received" must add stock for every line item, log a stock-in movement per item, and set status to Received with a received date; only allowed from Draft |
| Purchase Orders | Allow cancelling a Draft PO (no stock effect since none was ever added) |
| Orders | Create an order for one customer with one or more product/quantity/discount line items |
| Orders | Reject the order (with a clear message) if any line's quantity exceeds that product's current stock |
| Orders | On success: deduct stock per line, log a stock-out movement per line, and generate a GST invoice in the same request |
| Orders | GST calculation: CGST+SGST split (half the rate each) if the customer's state matches the business's state; otherwise the full rate as IGST |
| Orders | Support cancelling a Completed order: restores stock for every line (logged as stock-in) and marks the order Cancelled |
| Invoice | Render a print-ready tax invoice showing business and customer details, HSN/qty/rate/discount/GST per line, and the subtotal/discount/taxable/tax/total breakdown |
| Settings | Support editing the business profile (name, address, city, state, pincode, GSTIN, phone, email) |

### 2.7 Non-Functional Requirements

| Category | Requirement |
|---|---|
| Cost | Must run on a free-tier hosting plan with no recurring cost for demo/evaluation use |
| Portability | Must not require a Node.js/npm toolchain to build or run |
| Data integrity | Stock-on-hand must always be derivable from (and kept consistent with) the stock movement ledger; dashboard figures must be computed live from the database, not hardcoded |
| Correctness | GST totals (CGST/SGST/IGST, discounts, taxable amount) must be calculated consistently wherever they're computed (order creation, seed data) — implemented as one shared function, not duplicated logic |
| Security | Passwords must be hashed at rest (never stored in plaintext); every page except the login screen must require an active session |
| Usability | Demo login credentials are visible on the login screen so evaluators aren't blocked |
| Auditability | Every stock-affecting action must leave a stock-movement record with enough context (type, reference, notes, timestamp) to explain a given stock level after the fact |

### 2.8 Assumptions & Constraints

- Single shared login for now — there is no per-user data scoping or role-based permission model;
  anyone who signs in has full read/write access to every module.
- SQLite is acceptable as the system of record at this business's data volume; it is not designed
  for high-concurrency, multi-tenant use.
- A sales order and its invoice are created together, in one transaction, by one form submission —
  there is intentionally no separate "draft order, bill later" workflow in this version, since for
  this business a sale and its bill happen at the same moment.
  A purchase order, by contrast, is deliberately a two-step Draft → Received flow, since goods
  ordered from a supplier don't arrive instantly.
- GST intrastate/interstate determination is a simple string comparison between the customer's
  state and the business's state (set in Settings) — it does not validate GSTIN formats or look up
  state codes from a master list.
- Session cookies are signed with a Flask `SECRET_KEY` that falls back to a randomly generated
  value at process start if the environment variable isn't set — on a hosted deployment this means
  every restart invalidates active sessions unless `SECRET_KEY` is fixed via an environment
  variable (see §8.3, and the equivalent caveat in the `smb-crm` docs this project's conventions
  were carried over from).
- The seeded demo data uses a fixed anchor date (2026-07-03) for "today"-relative figures (recent
  orders, today's revenue) so the dashboard stays meaningful regardless of when the app is actually
  run — the app's own live dashboard queries still use the real system clock (`date.today()`), only
  the seed data's dates are anchored.

### 2.9 Success Criteria

- A new visitor can sign in with the published demo credentials, see current stock and low-stock
  alerts, receive a purchase order, bill a sales order, and view/print the resulting invoice — all
  without instruction.
- Stock-on-hand shown on the Products page always matches the sum of that product's stock
  movements.
- Attempting to sell more of a product than is currently in stock is blocked with a clear message,
  never silently oversold.
- GST totals on a generated invoice are internally consistent (subtotal − discount = taxable
  amount; taxable amount × rate = tax; CGST = SGST = half the tax for intrastate, IGST = full tax
  for interstate).

---

## 3. System Architecture

### 3.1 High-Level Architecture

```
┌────────────────────────────────────────────────────────────────────┐
│                              Browser                                │
│   Jinja-rendered HTML + Tailwind (CDN) + vanilla JS (app.js)        │
│   - page navigation (full reload)                                   │
│   - modal open/close + edit-form population (products, suppliers,   │
│     customers, stock adjustment)                                    │
│   - dynamic line-item builder + live GST/total calc (PO & Order     │
│     forms) — client-side preview only, server recomputes on submit   │
└───────────────────────────────┬──────────────────────────────────--┘
                                 │ HTTP (session cookie)
┌────────────────────────────────▼───────────────────────────────────┐
│                        Flask application (app.py)                  │
│  ┌───────────────┐  ┌────────────────┐  ┌─────────────────────┐    │
│  │ before_request │→ │  Route layer   │→ │ Jinja2 templates    │    │
│  │ (login guard)  │  │ (GET/POST,     │  │ (base + list/detail │    │
│  │                │  │  stock/GST     │  │  pages + form pages │    │
│  │                │  │  business      │  │  + shared partials) │    │
│  │                │  │  logic)        │  │                     │    │
│  └───────┬───────┘  └────────┬───────┘  └─────────────────────┘    │
│          │                   │  uses billing.py for invoice          │
│          │                   │  numbering + GST total calculation    │
│          └─────────┬─────────┘                                     │
│                     ▼                                              │
│           db.py — sqlite3 connection per request (Flask `g`)        │
└─────────────────────┬────────────────────────────────────────────--┘
                       │
              ┌────────▼─────────┐
              │  erp.db (SQLite)  │   auto-seeded on first boot if missing
              │ 10 tables, no ORM │   (schema.sql + seed.py)
              └───────────────────┘
```

### 3.2 Component Responsibilities

| Component | File(s) | Responsibility |
|---|---|---|
| Auth guard | `app.py` (`require_login`) | Redirects any request without a session `user_id` to `/login`, except the login page and static assets |
| Route layer | `app.py` | Maps URLs to handlers; parses form input; runs stock/GST business logic; returns rendered templates or redirects |
| Billing helpers | `billing.py` | `next_number()` — sequential, zero-padded document numbers (PO/SO/invoice) by counting existing rows; `compute_invoice_totals()` — the one shared implementation of subtotal/discount/taxable/CGST/SGST/IGST/total math, used by both `app.py` (live orders) and `seed.py` (demo data), so the two can never drift apart |
| Data access | `db.py` | Opens one SQLite connection per request via Flask's `g` object; closes it on teardown |
| Schema & seed data | `schema.sql`, `seed.py` | Defines all 10 tables; populates a business profile, 4 suppliers, 6 customers, 18 products (real suitcase/bag brands and categories), a received PO, a draft PO, and 8 invoiced sales orders spanning several weeks |
| Presentation | `templates/*.html` | Server-rendered Jinja2 pages sharing `base.html` (sidebar nav, flash messages, print-safe layout); standalone `login.html`; `templates/partials/*` hold shared product/supplier/customer form fields reused between "new" and "edit" modals |
| Client interactivity | `static/js/app.js` | Generic modal open/close + edit-form population from `data-edit-*` attributes; stock-adjust modal population; dynamic add/remove line-item rows for the PO and Order forms; live client-side subtotal/discount/GST/total preview (server is still the source of truth on submit) |
| Styling | Tailwind CSS (CDN) | No build step; utility classes only, plus a small print media-query block in `base.html` (`.no-print`) for the invoice/PO print views |

### 3.3 Request Lifecycle Examples

**A. Standard page view (e.g. `GET /products`)**
1. `require_login` checks the session for `user_id`; if absent, redirects to `/login`.
2. The route builds a `SELECT` against `products` with optional search/category/low-stock filters
   from query args.
3. Data is passed into `products.html`, which extends `base.html`.
4. Server returns fully-rendered HTML; the "new product" and "edit product" modals are rendered
   inline in the same response (initially hidden) and toggled client-side.

**B. Login**
1. User submits email + password on `/login`.
2. The handler looks up the user by (lower-cased) email and verifies the password with
   `werkzeug.security.check_password_hash` against the stored `pbkdf2:sha256` hash.
3. On success, `session["user_id"]` is set and the user is redirected to the dashboard.

**C. Receiving a Purchase Order**
1. User opens a Draft PO's detail page and clicks **Mark Received** (a `confirm()` dialog gates the
   submit).
2. `POST /purchase-orders/<id>/receive` loads every `purchase_order_items` row for that PO.
3. For each line: `products.stock_qty` is incremented by the ordered quantity, and a `stock_movements`
   row (`movement_type='in'`, `reference_type='purchase_order'`) is inserted.
4. The PO's `status` is set to `Received` and `received_date` to today; only Draft POs can reach
   this route (Received/Cancelled POs are rejected with a flash message).

**D. Creating an Order (sale + invoice in one step)**
1. User fills the New Order form: customer, one or more product/quantity/discount lines.
2. `POST /orders/new` re-fetches each product's current `stock_qty` and rejects the whole
   submission (with a flash message naming the offending product) if any line's quantity exceeds
   stock on hand — this check happens server-side regardless of what the client-side form showed.
3. On success: a `sales_orders` row is created (`status='Completed'`); for each line, a
   `sales_order_items` row is inserted, `products.stock_qty` is decremented, and a `stock_movements`
   row (`movement_type='out'`, `reference_type='sales_order'`) is logged.
4. `billing.compute_invoice_totals()` is called once with all resolved lines, the customer's state,
   and the business's state; the resulting subtotal/discount/taxable/CGST/SGST/IGST/total values
   are written to a new `invoices` row with a fresh sequential invoice number.
5. The user is redirected to `/orders/<id>`, which renders the printable invoice.

**E. Cancelling an Order**
1. User clicks **Cancel Order** on the invoice view (gated by `confirm()`).
2. `POST /orders/<id>/cancel` is rejected if the order isn't currently `Completed`.
3. For each `sales_order_items` row: `products.stock_qty` is incremented back and a `stock_movements`
   row (`movement_type='in'`, notes `"Order cancelled — stock restored"`) is logged.
4. The order's `status` becomes `Cancelled`; the `invoices` row is left untouched for audit — the
   invoice is still viewable, but the order it belonged to no longer counts toward dashboard revenue
   (dashboard queries filter `sales_orders.status = 'Completed'`).

**F. Manual stock adjustment**
1. User clicks **Adjust** on a product row; a JS handler reads that row's `data-stock-product-*`
   attributes, fills the modal's product name, and points the form at
   `/products/<id>/adjust-stock`.
2. `POST /products/<id>/adjust-stock` takes a direction (`in`/`out`), quantity, and required reason;
   a stock-out that would exceed current stock is rejected.
3. `products.stock_qty` is updated and a `stock_movements` row (`reference_type='manual'`) is
   logged with the given reason as `notes`.

**G. Editing a product/supplier/customer**
1. User clicks **Edit** on a row. A JS handler reads that row's `data-edit-*` attributes, fills the
   shared edit-modal's form fields, points the form's `action` at `/<entity>/<id>/edit`, and opens
   the modal. (For products specifically, the SKU and opening-stock-quantity inputs are hidden in
   edit mode, since those aren't editable via that route.)
2. On submit, the Flask handler updates the row directly by ID and redirects back to the list page.

### 3.4 Deployment Architecture

```
 Local machine                       GitHub                              Render.com
┌──────────────────┐    git push    ┌─────────────────────────────┐  webhook  ┌────────────────────────┐
│ sonal-gift-       │ ─────────────▶│ jainviyom/                  │──────────▶│  Web Service (free)     │
│ palace-erp/       │                │ sonal-gift-palace-erp        │           │  build: pip install -r  │
│ (source)          │                │   branch: main               │           │  requirements.txt       │
└──────────────────┘                └─────────────────────────────┘           │  start: gunicorn        │
                                                                                │  app:app --bind        │
                                                                                │  0.0.0.0:$PORT         │
                                                                                └───────────┬────────────┘
                                                                                            │
                                                                              ephemeral disk│ (resets on
                                                                                            ▼  redeploy/restart)
                                                                                  erp.db auto-seeded
                                                                                  on boot if absent
```

`render.yaml` in the repo root lets Render auto-detect the build/start commands as a Blueprint, so
connecting the GitHub repo is a one-click setup with no manual dashboard configuration. As noted in
§2.8/§8.3, the free tier's ephemeral disk means real data entered after deploy won't survive a
restart — fine for evaluation, not for production use until upgraded to a persistent disk or an
external database (see §9).

### 3.5 Data Flow — Order Creation → Invoice (detailed)

```
 sales_orders row          sales_order_items rows        products rows          stock_movements rows       invoices row
┌───────────────┐  create ┌──────────────────────┐  update ┌───────────────┐  insert  ┌──────────────────┐  insert ┌────────────────────┐
│ order_number   │───────▶│ order_id              │  stock  │ stock_qty      │ (per   │ product_id         │        │ invoice_number      │
│ customer_id    │        │ product_id            │  qty──▶│  -= quantity   │  line) │ movement_type: out │        │ order_id            │
│ status:        │        │ quantity              │        └───────┬───────┘        │ reference_type:    │        │ subtotal/discount/  │
│  Completed     │        │ unit_price (snapshot) │                │                │  sales_order        │        │  taxable_amount      │
│ order_date     │        │ discount_pct          │                │                └────────┬───────────┘        │ cgst/sgst/igst      │
└───────┬───────┘        │ gst_rate (snapshot)    │                │                          │                   │ total_amount         │
        │                └──────────┬────────────┘                │                          │                   └─────────▲──────────┘
        │                           │                              │                          │                             │
        └───────────────────────────┴──────────────────────────────┴──────────────────────────┴─── all lines fed into ──────┘
                                                billing.compute_invoice_totals(lines, customer.state, business.state)
```

Each `sales_order_items` row snapshots the product's `unit_price` and `gst_rate` **at the moment of
sale** — later changes to a product's price or GST rate never retroactively alter a past order's
invoice.

---

## 4. Tech Stack

### 4.1 Summary

| Layer | Choice | Notes |
|---|---|---|
| Language / runtime | Python 3.9 | |
| Web framework | Flask 3.1 | Minimal, no ORM — direct SQL via `sqlite3` |
| Production server | Gunicorn 23 | Used on Render; Flask's dev server is used only for local runs |
| Database | SQLite (stdlib `sqlite3`) | File-based (`erp.db`); zero external dependency |
| Templating | Jinja2 (bundled with Flask) | Server-side rendering, one shared `base.html` layout + standalone `login.html` |
| Auth | Flask `session` + Werkzeug `security` (`generate_password_hash`/`check_password_hash`, `pbkdf2:sha256`) | Bundled with Flask — no new dependency |
| CSS | Tailwind CSS via CDN `<script>` | No build step; utility classes only, plus a print media-query block for invoices/POs |
| Client JS | Vanilla JS (`static/js/app.js`) | Modal open/close + edit-form population, dynamic PO/Order line-item builder, live client-side GST/total preview |
| Business logic module | `billing.py` | Sequential document numbering + the single shared GST total-calculation function (used by both the live app and the seed script) |
| Hosting | Render.com (free web service) | Auto-deploy from GitHub via `render.yaml` blueprint |
| Source control | GitHub — `jainviyom/sonal-gift-palace-erp` | Public repository |

### 4.2 Why This Stack

This mirrors the stack used for the author's earlier `smb-crm` project, for the same reasons:

- Installs entirely via `pip` — no compiler toolchain, no JS package manager, no Node.js
- Runs the exact same way locally and in production (`gunicorn app:app`)
- Needs no separate frontend build/bundle step — Tailwind loads from a CDN at runtime
- Keeps the whole app auditable in a small number of plain-text files, which matters for a
  finance-adjacent app (stock and billing) that a non-developer owner may eventually need someone
  else to inspect or modify
- Auth and GST math ride on Werkzeug (bundled with Flask) and a small hand-written module
  (`billing.py`) rather than pulling in an accounting/ERP framework that would be overkill for this
  business's size

### 4.3 Dependencies (`requirements.txt`)

```
Flask>=3.1
gunicorn>=23.0
```

No other third-party Python packages are required. Password hashing (Werkzeug) ships with Flask.
The frontend has zero installed dependencies (Tailwind and Google Fonts load from CDN URLs at
request time).

---

## 5. Data Model

### 5.1 Entity Overview

```
 business_profile (single row — drives invoice header + GST intra/interstate decision)

 users (login accounts, independent of business data)

 suppliers ──1───* purchase_orders ──1───* purchase_order_items ──*───1 products
                                                                        │
 customers ──1───* sales_orders ──1───┬──* sales_order_items ──*──────┘
                                       └──1  invoices

 products ──1───* stock_movements   (reference_type + reference_id point back to the
                                      purchase_order or sales_order that caused the movement,
                                      or 'manual' for direct adjustments)
```

### 5.2 Table Reference

**users** — login accounts
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| name | TEXT | |
| role | TEXT | `Admin` / `Staff` (role is stored but not yet enforced — see §9) |
| email | TEXT UNIQUE | Login identifier |
| password_hash | TEXT | Werkzeug `pbkdf2:sha256` hash |

**business_profile** — single-row table for the distributor's own details
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | Always `1` (checked via `CHECK (id = 1)`) |
| name, address, city, state, pincode | TEXT | Appears on every invoice header |
| gstin | TEXT | Business's own GSTIN |
| phone, email | TEXT | |

**suppliers** — companies Sonal Gift Palace buys stock from
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| name, contact_person, phone, email, address, gstin | TEXT | |
| created_at | TEXT | Defaults to `datetime('now')` |

**customers** — retail shops Sonal Gift Palace sells to
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| name, phone, email, address, gstin | TEXT | |
| state | TEXT | Compared against `business_profile.state` to decide CGST+SGST vs. IGST |
| created_at | TEXT | Defaults to `datetime('now')` |

**products** — the catalog
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| sku | TEXT UNIQUE | |
| name | TEXT | |
| category | TEXT | `Suitcase` / `Trolley Bag` / `Backpack` / `School Bag` / `Duffel Bag` / `Carry Bag` / `Other` |
| brand, size, color | TEXT | |
| hsn_code | TEXT | Default `4202` |
| gst_rate | REAL | Percent, e.g. `18` |
| cost_price, sale_price | REAL | |
| reorder_level | INTEGER | Triggers the low-stock alert when `stock_qty <= reorder_level` |
| stock_qty | INTEGER | Current stock on hand — kept in sync by every stock-affecting route; the `stock_movements` ledger is the audit trail behind this number |
| active | INTEGER | 0/1 — "delete" is a soft-deactivate, not a row delete |

**stock_movements** — append-only ledger of every stock change
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| product_id | INTEGER FK → products.id | |
| movement_type | TEXT | `in` / `out` / `adjustment` |
| quantity | INTEGER | |
| reference_type | TEXT | `purchase_order` / `sales_order` / `manual` |
| reference_id | INTEGER (nullable) | ID of the PO or sales order that caused this movement, if any |
| notes | TEXT | Human-readable reason, e.g. "PO received", "Order shipped", "Order cancelled — stock restored", or a manual adjustment's reason |
| created_at | TEXT | Defaults to `datetime('now')` |

**purchase_orders** — orders placed with a supplier
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| po_number | TEXT UNIQUE | Sequential, e.g. `PO-0001` |
| supplier_id | INTEGER FK → suppliers.id | |
| status | TEXT | `Draft` / `Received` / `Cancelled` |
| order_date | TEXT | |
| received_date | TEXT (nullable) | Set when marked Received |
| notes | TEXT | |

**purchase_order_items** — line items on a PO
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| po_id | INTEGER FK → purchase_orders.id | |
| product_id | INTEGER FK → products.id | |
| quantity | INTEGER | |
| unit_cost | REAL | Cost at time of ordering |

**sales_orders** — orders billed to a customer
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| order_number | TEXT UNIQUE | Sequential, e.g. `SO-0001` |
| customer_id | INTEGER FK → customers.id | |
| status | TEXT | `Completed` / `Cancelled` |
| order_date | TEXT | |
| notes | TEXT | |

**sales_order_items** — line items on an order, snapshotting price/GST at time of sale
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| order_id | INTEGER FK → sales_orders.id | |
| product_id | INTEGER FK → products.id | |
| quantity | INTEGER | |
| unit_price | REAL | Snapshot of `products.sale_price` at time of sale |
| discount_pct | REAL | Line-level discount percentage |
| gst_rate | REAL | Snapshot of `products.gst_rate` at time of sale |

**invoices** — one per (completed) sales order
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| invoice_number | TEXT UNIQUE | Sequential, e.g. `SGP-INV-0001` |
| order_id | INTEGER UNIQUE FK → sales_orders.id | |
| invoice_date | TEXT | |
| place_of_supply | TEXT | Customer's state (or business's, if the customer has none) |
| is_interstate | INTEGER | 0/1 — decides which of CGST+SGST vs. IGST is populated |
| subtotal | REAL | Sum of qty × unit_price across lines, before discount |
| discount_total | REAL | |
| taxable_amount | REAL | subtotal − discount_total |
| cgst_amount, sgst_amount, igst_amount | REAL | Exactly one pairing is non-zero per invoice |
| total_amount | REAL | taxable_amount + tax |

---

## 6. Application Reference (Routes)

| Method | Path | Purpose |
|---|---|---|
| GET, POST | `/login` | Login form / authenticates and starts a session |
| POST | `/logout` | Clears the session |
| GET | `/` | Dashboard: product/stock/revenue summary, low-stock alerts, recent orders & movements |
| GET | `/products` | Product list; `?q=`, `?category=`, `?low=1` filters |
| POST | `/products/new` | Creates a product (rejects a duplicate SKU); logs opening stock if given |
| POST | `/products/<id>/edit` | Updates a product's fields (not SKU or stock quantity) |
| POST | `/products/<id>/delete` | Soft-deactivates a product (`active = 0`) |
| POST | `/products/<id>/adjust-stock` | Manual stock in/out with a required reason; blocks an out that exceeds stock |
| GET | `/stock-movements` | Stock movement ledger, newest first; optional `?product_id=` filter |
| GET | `/suppliers` | Supplier list |
| POST | `/suppliers/new` | Creates a supplier |
| POST | `/suppliers/<id>/edit` | Updates a supplier's fields |
| POST | `/suppliers/<id>/delete` | Deletes a supplier (blocked if it has purchase orders) |
| GET | `/customers` | Customer list |
| POST | `/customers/new` | Creates a customer |
| POST | `/customers/<id>/edit` | Updates a customer's fields |
| POST | `/customers/<id>/delete` | Deletes a customer (blocked if it has orders) |
| GET | `/purchase-orders` | Purchase order list with computed cost total per PO |
| GET, POST | `/purchase-orders/new` | PO form (GET) / creates a Draft PO with line items (POST) |
| GET | `/purchase-orders/<id>` | PO detail — line items, total, Receive/Cancel actions |
| POST | `/purchase-orders/<id>/receive` | Adds stock for every line item, logs movements, sets status Received (Draft-only) |
| POST | `/purchase-orders/<id>/cancel` | Cancels a Draft PO |
| GET | `/orders` | Order list with linked invoice number/total |
| GET, POST | `/orders/new` | Order form (GET) / creates the order + deducts stock + generates the invoice (POST) |
| GET | `/orders/<id>` | Printable invoice view for that order |
| POST | `/orders/<id>/cancel` | Cancels a Completed order and restores its stock (Completed-only) |
| GET, POST | `/settings` | View (GET) / update (POST) the business profile |

All state-changing routes are `POST`; all `GET` routes are safe/idempotent. Every route except
`/login` and static assets requires an active session (enforced by `require_login`).

---

## 7. Feature Documentation

**Login** — A standalone sign-in screen (outside the shared sidebar layout) with email + password
fields; the demo credentials are printed on the screen itself so evaluators aren't blocked.

**Dashboard** — Four summary tiles (active products, stock value at cost, today's orders + revenue,
this month's revenue), a low-stock alert panel (product, current qty, reorder level), a recent-orders
table, and a recent-stock-movements table. A sidebar badge on **Products** shows the current
low-stock count everywhere in the app.

**Products** — A searchable/filterable table (by name/SKU/brand, category, or low-stock-only) with
**+ New Product**, **Adjust** (stock in/out with a reason), **Edit**, and **Deactivate** actions per
row, each via a modal form. New-product and edit-product share the same field partial
(`templates/partials/product_fields.html`).

**Stock Movements** — A chronological ledger of every stock change across all products, with a
per-product filter dropdown; each row shows type (in/out), quantity, what caused it (purchase
order, sales order, or manual), and the note/reason.

**Suppliers / Customers** — Simple CRUD list pages with modal create/edit forms; delete is blocked
server-side (with a flash message) if the record is referenced by an existing purchase order or
sales order, respectively.

**Purchase Orders** — A list of POs with status and cost total, a dedicated New Purchase Order page
with a dynamic add/remove line-item table (unit cost auto-fills from the product's cost price but
stays editable), and a PO detail page with **Mark Received** (adds stock, logs movements) and
**Cancel** actions, both gated by a confirmation dialog and only available while the PO is Draft.

**Orders** — A list of orders with their linked invoice number and total. The New Order page has the
same dynamic line-item builder as Purchase Orders, plus a live client-side preview of
subtotal/discount/taxable amount/CGST+SGST or IGST/total that updates as line items or the selected
customer change (switching between an in-state and out-of-state customer visibly swaps the tax
breakdown). Submitting creates the order, deducts stock, and redirects straight to the generated
invoice. **Cancel Order** on the invoice view restores stock and marks the order Cancelled.

**Invoice** — A print-ready tax invoice (business header with GSTIN, "Bill To" customer block,
place of supply and intrastate/interstate indicator, a line-item table with HSN/qty/rate/discount/
GST%, and the subtotal/discount/taxable/tax/total breakdown). A **Print** button uses the browser's
native print dialog; a `.no-print` CSS rule hides the sidebar/nav chrome when printing.

**Settings** — A single form for the business profile (name, address, city, state, pincode, GSTIN,
phone, email). The state field here is what every order's GST calculation is compared against.

---

## 8. Setup & Deployment Guide

### 8.1 Local development

```bash
git clone https://github.com/jainviyom/sonal-gift-palace-erp.git
cd sonal-gift-palace-erp
pip3 install -r requirements.txt
python3 seed.py        # creates erp.db with demo data (overwrites existing data)
python3 app.py          # http://127.0.0.1:8060 — sign in with admin@sonalgiftpalace.in / sonal1234
```

### 8.2 Production (Render)

1. Push to `main` on GitHub.
2. In Render: **New +** → **Blueprint** → connect the repo. Render reads `render.yaml` and
   pre-fills the service (build: `pip install -r requirements.txt`; start: `gunicorn app:app --bind
   0.0.0.0:$PORT`).
3. **Apply** — Render builds and deploys.
4. Every subsequent push to `main` auto-deploys.

### 8.3 Operational caveats

- **Ephemeral disk**: Render's free tier does not persist the filesystem across restarts/redeploys.
  `app.py` calls `seed.run()` automatically at import time if `erp.db` is missing, so the app always
  boots cleanly — but any real stock/order data entered by users is lost on the next restart. Before
  this app is used for real day-to-day operation, move to either a paid Render instance with a
  persistent disk, or migrate from SQLite to a hosted Postgres instance.
- **Session secret not fixed (action recommended)**: `app.py` falls back to a freshly generated
  `SECRET_KEY` on every process start if the `SECRET_KEY` environment variable isn't set. On
  Render's free tier this means every restart/redeploy invalidates all logged-in sessions. Set a
  fixed `SECRET_KEY` environment variable in the Render dashboard to keep sessions stable.
- **Cold start**: the free web service spins down after ~15 minutes idle; the first request
  afterward takes roughly 30–60 seconds to respond.
- **Single shared login, no per-user scoping**: any signed-in user can see and change every record;
  there's no concept of "my orders" vs. someone else's.

---

## 9. Known Limitations, Risks & Roadmap Notes

| Area | Note |
|---|---|
| Authorization scope | A `role` column exists on `users` (`Admin`/`Staff`) but nothing currently checks it — any signed-in user has full access to every module. |
| Session stability (hosted) | Without a fixed `SECRET_KEY` env var on Render, all sessions are invalidated on every restart (see §8.3). |
| Data persistence | Not durable on the current free hosting tier (see §8.3) — the highest-priority fix before this app is trusted with real day-to-day business data. |
| Partial PO receipt | A purchase order is received in one all-or-nothing action; there's no way to record a supplier delivering part of an order now and the rest later. |
| GST validation | The business/customer "state" fields are free text compared as strings — there's no GSTIN format validation or state-code lookup, so a typo in a customer's state (e.g. "U.P." vs. "Uttar Pradesh") would silently produce the wrong CGST/SGST-vs-IGST result. |
| Reporting | Beyond the dashboard's summary tiles, there's no dedicated reports page yet — e.g. sales by category/brand, a GST filing summary (total CGST/SGST/IGST collected in a period), or supplier spend over time. |
| Broader ERP roadmap | This module is scoped to inventory + orders/billing only. Natural next modules: supplier accounts-payable / payment tracking, expense tracking, and a proper reports section. |

---

## 10. Appendix

### 10.1 File Structure

```
sonal-gift-palace-erp/
├── app.py                          # Flask routes, auth guard, stock/GST business logic
├── billing.py                      # Sequential document numbering + shared GST total calculation
├── db.py                           # SQLite connection helper (Flask `g`-scoped)
├── schema.sql                      # Table definitions (10 tables)
├── seed.py                         # Demo data population (business profile, suppliers, customers,
│                                    #  18 products, a received + a draft PO, 8 invoiced orders)
├── requirements.txt
├── render.yaml                     # Render Blueprint (build/start commands)
├── .gitignore                      # excludes erp.db, __pycache__, .venv
├── README.md
├── docs/
│   └── PROJECT_DOCUMENTATION.md    # this file
├── static/
│   └── js/app.js                   # modals, dynamic PO/Order line-item builder, live GST preview
└── templates/
    ├── base.html                   # sidebar, flash messages, print-safe layout
    ├── login.html                  # standalone sign-in page
    ├── dashboard.html
    ├── products.html
    ├── stock_movements.html
    ├── suppliers.html
    ├── customers.html
    ├── purchase_orders.html
    ├── po_form.html
    ├── po_detail.html
    ├── orders.html
    ├── order_form.html
    ├── invoice.html
    ├── settings.html
    └── partials/
        ├── product_fields.html     # shared new/edit product form fields
        ├── supplier_fields.html    # shared new/edit supplier form fields
        └── customer_fields.html    # shared new/edit customer form fields
```

### 10.2 Glossary

| Term | Meaning |
|---|---|
| SKU | Stock Keeping Unit — the unique product code, auto-generated as `SGP-00NN` if left blank on creation |
| HSN code | Harmonized System of Nomenclature code — the GST classification code printed on invoices (default `4202` for bags/suitcases) |
| CGST / SGST | Central/State GST — split evenly when the sale is within the business's own state |
| IGST | Integrated GST — the full rate, applied when the sale crosses state lines |
| Place of Supply | The customer's state (or the business's, if unset) — the value printed on the invoice that determines the CGST+SGST vs. IGST split |
| Stock movement | One ledger entry recording a single change in a product's stock, with a type (in/out/adjustment) and a reference back to what caused it |
| Draft (PO status) | A purchase order that has been created but not yet received — no stock effect yet |
| Reorder level | The stock quantity at or below which a product appears in the low-stock alert list |

### 10.3 Version History (from commit log)

| Commit | Summary |
|---|---|
| Initial commit | Flask + SQLite + Tailwind ERP: products/inventory, stock movement ledger, suppliers, customers, purchase orders (Draft → Received), sales orders with GST invoicing (CGST/SGST/IGST), dashboard, settings |
