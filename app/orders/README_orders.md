# Order Management Module

Owner: Andy | Branch: `order-records-and-status`

This module lets Customer Service Staff create, update and view orders, and track their status:
`Pending` → `Departed` → `Customs On Hold` → `Complete`.

Orders are currently kept in memory as mock data (they reset when the program restarts). Once the database connection is ready, only `repository.py` needs to be replaced.

---

## 1. Where each file goes

```
COMP3500-G29-1/                      <- repo root (the folder opened in VS Code)
├── demo_orders.py                   <- goes here (repo root)
├── app/
│   ├── __init__.py                  <- empty file, not part of this module (see notes)
│   └── orders/
│       ├── __init__.py              <- goes here
│       ├── README_orders.md         <- this document
│       ├── routes.py                <- goes here
│       ├── services.py              <- goes here
│       ├── repository.py            <- goes here
│       └── templates/
│           └── orders/
│               └── manage.html      <- goes here (create both folder levels)
└── tests/
    └── test_orders.py               <- goes here (tests/ is in the repo root)
```

| File | Location | Note |
| --- | --- | --- |
| `demo_orders.py` | repo root | Runs the orders module on its own |
| `__init__.py` | `app/orders/` | |
| `routes.py` | `app/orders/` | |
| `services.py` | `app/orders/` | |
| `repository.py` | `app/orders/` | |
| `manage.html` | `app/orders/templates/orders/` | Two levels of folders |
| `test_orders.py` | `tests/` | |
| `README_orders.md` | `app/orders/` | This document |

**Notes**

- If a new file has the same name as an old one, overwrite it. Do not keep two copies.
- `app/__init__.py` must exist (an empty file is enough). The repo root also contains `app.py`, and without `app/__init__.py` Python may treat `app.py` as `app`, which breaks imports. Other team members may create this file too; if Git reports a conflict, ask who owns it.
- Do not commit the `venv/` folder. Check that `.gitignore` includes it.
- Never commit passwords or a `.env` file.

---

## 2. What each file does

### `services.py` — the order rules (the core)

All the "what is allowed for an order" logic lives here. It does not access storage directly.

| Name | Purpose |
| --- | --- |
| `ORDER_STATUSES` | The four valid statuses |
| `ALLOWED_TRANSITIONS` | Which status changes are allowed (see section 5; this is an assumption to confirm) |
| `create_order()` | Creates an order with status Pending. If the order number is blank, the next one is generated, e.g. `ORD-2026-0005` |
| `update_order()` | Updates customer name, email, expected delivery date, notes and items. If any field is invalid, nothing is changed |
| `update_order_status()` | Changes the status, checks the transition rules, and records a status event. Moving to Complete fills `actual_delivery_date` |
| `get_all_orders()` | Returns orders (newest first), optionally filtered by status |
| `get_order()` | Finds one order by order number |
| `get_status_history()` | Returns the status change history of one order |
| `get_order_summary()` | Dashboard counts: total orders, active orders, orders by status |
| `validate_date()` | Checks a date (`2026-10-25` or full ISO format) and normalises it to `2026-10-25T00:00:00Z` |
| `validate_items()` | Checks order items and calculates `subtotal` (quantity × unit price) |
| `reset_sample_data()` | Loads the 4 sample orders (used for demos and tests) |

The functions return `(success, result_or_error_message)`.

### `repository.py` — where the data is stored

| Name | Purpose |
| --- | --- |
| `InMemoryOrderRepository` | Keeps orders and status events in Python lists (used now) |
| `get_repository()` / `set_repository()` | Get or switch the storage in use |

It has six methods: `list_orders`, `get_order`, `insert_order`, `update_order`, `add_event`, `list_events`. A future MongoDB version only needs to provide the same six methods; `services.py`, `routes.py` and the web page stay unchanged.

Matching database collections: orders → `orders`, status events → `order_status_events`.

### `routes.py` — URLs and the web page entry

It defines two blueprints.

**Web page** (`orders_pages_bp`, registered at `/orders`)

| URL | Purpose |
| --- | --- |
| `GET /orders/` or `/orders/manage` | Opens the order management page |

**JSON API** (`orders_bp`, registered at `/api/orders`, following Jasmine's Interface Definitions)

| Method and URL | Purpose |
| --- | --- |
| `GET /api/orders?status=` | View orders, optionally filtered by status |
| `GET /api/orders/summary` | Counts for the dashboard |
| `GET /api/orders/<order_number>` | View one order |
| `GET /api/orders/<order_number>/history` | View the status history |
| `POST /api/orders` | Create an order (`customer_name` required, `items` optional) |
| `PATCH /api/orders/<order_number>` | Update order details |
| `PATCH /api/orders/<order_number>/status` | Change status (`status`, optional `actor` and `note`) |

Error codes: 404 when the order is not found; 400 for invalid data or a status change that is not allowed.

### `templates/orders/manage.html` — the order management page

One page for everything, reading and writing through the JSON API:

- Summary cards at the top (total orders, active orders, count per status)
- Order table with a status filter and search by order number or customer name
- **New order**: create an order, with any number of item rows
- **View**: details, item subtotals, total, and the status history
- **Edit**: change order details
- A dropdown on each row that lists only the allowed status changes
- Overdue, unfinished orders get a red **Past due** badge (display only; the official Delayed Order exception belongs to Venus)

The page loads Bootstrap from the internet, so the computer needs to be online when demonstrating.

### `__init__.py` — what the package exports

Exports `orders_bp` and `orders_pages_bp` so the main app can register them.

### `demo_orders.py` — run the orders module on its own

```powershell
python demo_orders.py
```

- Web page: <http://127.0.0.1:5000/orders/>
- API: <http://127.0.0.1:5000/api/orders>

The real main app (app factory) registers the same two blueprints in the same way.

### `tests/test_orders.py` — automated tests (45 tests)

```powershell
python -m pytest
```

Covers: creating orders, automatic order numbers, date and item validation, updating orders, status transition rules, status history, dashboard counts, replacing the storage layer, every API URL, and the page loading.

---

## 3. How the files connect

```
Browser (manage.html)
      │  fetch
      ▼
routes.py            <- receives URLs and JSON, returns results
      │
      ▼
services.py          <- validates data, applies the rules
      │
      ▼
repository.py        <- reads and writes data (now: memory; later: MongoDB)
```

Other team members (Teresa's dashboard, Venus's exceptions) should call `/api/orders` or the functions in `services.py`, not read `repository.py` directly.

---

## 4. Data format (Schema v1)

Order fields: `_id`, `order_number`, `customer_name`, `customer_email`, `status`, `created_by`, `items[]`, `expected_delivery_date`, `actual_delivery_date`, `notes`, `created_at`, `updated_at`.

Each item: `inventory_item_id`, `sku`, `product_name`, `quantity`, `unit_price`, `subtotal`.

Dates are always in the form `2026-10-15T00:00:00Z`.

---