# Order Management Module

Owner: Andy | Branch: `order-records-and-status`

This module lets Customer Service Staff create, update and view orders, and track their status:
`Pending` → `Departed` → `Customs On Hold` → `Complete`.

It runs in two modes:

- **Mock mode** (default): orders are kept in memory and reset when the program restarts.
- **Database mode**: orders are stored in MongoDB (`orders` collection), and order items are linked to the `inventory` collection by SKU.

The mode is chosen by whether `MONGO_URI` is set in `.env`. No code changes are needed to switch.

---

## 1. Where each file goes

```
COMP3500-G29-1/                      <- repo root (the folder opened in VS Code)
├── demo_orders.py                   <- repo root
├── app/
│   ├── __init__.py                  <- empty file, not part of this module
│   └── orders/
│       ├── __init__.py
│       ├── README_orders.md         <- this document
│       ├── routes.py
│       ├── services.py
│       ├── repository.py
│       └── templates/
│           └── orders/
│               └── manage.html      <- create both folder levels
└── tests/
    └── test_orders.py
```

| File | Location |
| --- | --- |
| `demo_orders.py` | repo root |
| `__init__.py`, `routes.py`, `services.py`, `repository.py`, `README_orders.md` | `app/orders/` |
| `manage.html` | `app/orders/templates/orders/` |
| `test_orders.py` | `tests/` |

**Notes**

- Overwrite files that already exist. Do not keep two copies.
- `app/__init__.py` must exist (an empty file is enough). Other team members may create it too; if Git reports a conflict, ask who owns it.
- Do not commit `venv/` or `.env`. Check that `.gitignore` lists both.
- **Never put the database username or password in any code file, README or screenshot.** They go only in `.env`.

---

## 2. Connecting to the database

1. Install the extra packages (once, with the venv active):
   ```powershell
   pip install "pymongo[srv]" python-dotenv
   ```
2. In the repo root, add these lines to your own `.env` (it is git-ignored). Use the values Jasmine gives you:
   ```
   MONGO_URI=mongodb+srv://<user>:<password>@<cluster-host>/?retryWrites=true&w=majority
   MONGO_DB_NAME=Schema
   ```
   If the password contains characters such as `@`, `/` or `:`, they must be URL-encoded.
3. Run `python demo_orders.py`. The first line printed tells you which mode is active:
   - `*** Connected to MongoDB database 'Schema'. ***`
   - `*** MONGO_URI is not set: using MOCK DATA in memory. ***`

If the connection fails, the program stops with a message. The usual causes are a wrong password, or your IP address not being in the Atlas **Network Access** list (ask Jasmine to add it).

When the main app (app factory) is ready, it connects the same way:

```python
from app.orders import init_mongo_storage
init_mongo_storage(db)        # db = the PyMongo database object, e.g. from app/db.py
```

If the database becomes unreachable while the app is running, the order API answers `503` with a JSON error instead of crashing.

---

## 3. What each file does

### `services.py` — the order rules (the core)

| Name | Purpose |
| --- | --- |
| `ORDER_STATUSES` | The four valid statuses |
| `ALLOWED_TRANSITIONS` | Which status changes are allowed (assumption, see section 6) |
| `create_order()` | Creates an order with status Pending. A blank order number is generated automatically, e.g. `ORD-2026-0005` |
| `update_order()` | Updates customer name, email, expected delivery date, notes and items. If any field is invalid, nothing is changed |
| `update_order_status()` | Changes the status after checking the transition rules. Moving to Complete fills `actual_delivery_date` |
| `get_all_orders()` | Orders, newest first, optionally filtered by status |
| `get_order()` | One order by order number |
| `get_order_summary()` | Dashboard counts: `total_orders`, `total_active_orders`, `orders_by_status` |
| `validate_date()` | Accepts `2026-10-25` or full ISO format, normalises to `2026-10-25T00:00:00Z` |
| `validate_items()` | Checks items, links them to inventory when a database is connected, and calculates `subtotal` |
| `reset_sample_data()` | Switches back to mock mode with 4 sample orders (demos and tests) |

Functions return `(success, result_or_error_message)`.

**Order items and inventory.** In database mode each item needs only `sku` and `quantity`:

- the SKU must exist in `inventory`, otherwise the order is rejected;
- `inventory_item_id` and `product_name` are copied from inventory;
- `unit_price` is taken from inventory unless the caller sends a different price;
- `subtotal` = quantity × unit price.

In mock mode there is no inventory to look up, so each item must also carry `product_name` and `unit_price`. Orders do not change stock levels; stock is updated by Inventory Staff.

### `repository.py` — all storage in one file

The first half is the storage seam used by `services.py`; the second half (marked by a banner comment) is the MongoDB version.

| Name | Purpose |
| --- | --- |
| `InMemoryOrderRepository` | Orders in a Python list (mock mode) |
| `InMemoryInventoryLookup` | A small fake catalogue for tests |
| `get_repository()` / `set_repository()` | Which order storage is in use |
| `get_inventory_lookup()` / `set_inventory_lookup()` | Which inventory lookup is in use (none = mock mode) |
| `DuplicateOrderError`, `StorageError` | Errors the storage can raise |
| `MongoOrderRepository` | MongoDB version of the order storage (`orders` collection) |
| `MongoInventoryLookup` | Read-only `find_by_sku` on the `inventory` collection |
| `init_mongo_storage(db)` | Switches the module to MongoDB |

An order repository has five methods: `list_orders`, `get_order`, `insert_order`, `update_order`, `list_order_numbers`. An inventory lookup has one: `find_by_sku`.

- **Dates:** the database stores BSON Date; everything else uses ISO strings. The conversion happens only in the MongoDB half of this file.
- **Duplicates:** the unique index on `order_number` is respected. If two people create an order at the same moment and get the same automatic number, the second one is retried with the next number.
- If a SKU exists in more than one warehouse location, the first match is used.

### `routes.py` — URLs

**Web page** (`orders_pages_bp`, register at `/orders`)

| URL | Purpose |
| --- | --- |
| `GET /orders/` or `/orders/manage` | The order management page |

**JSON API** (`orders_bp`, register at `/api/orders`, following Jasmine's interface definitions)

| Method and URL | Purpose |
| --- | --- |
| `GET /api/orders?status=` | View orders, optionally filtered by status |
| `GET /api/orders/summary` | Counts for the dashboard |
| `GET /api/orders/<order_number>` | View one order |
| `POST /api/orders` | Create an order (`customer_name` required; `items` optional) |
| `PATCH /api/orders/<order_number>` | Update order details |
| `PATCH /api/orders/<order_number>/status` | Change status (`status`; `actor` and `note` are accepted but not stored) |

Error codes: 404 order not found; 400 invalid data or a status change that is not allowed; 503 database unavailable.

### `templates/orders/manage.html` — the order management page

- Summary cards (total orders, active orders, count per status)
- Order table with status filter and search by order number or customer name
- **New order** and **Edit**: items need only a SKU and quantity when the database is connected (name and price show "(auto)")
- **View**: details, item subtotals and total
- Per-row dropdown that lists only the allowed status changes
- A red **Past due** badge on overdue, unfinished orders (display only; the official Delayed Order exception belongs to Venus)

The page loads Bootstrap from the internet, so the computer must be online.

### `__init__.py`, `demo_orders.py`

`__init__.py` exports `orders_bp`, `orders_pages_bp` and `init_mongo_storage`. `demo_orders.py` runs the module on its own at <http://127.0.0.1:5000/orders/> (API: <http://127.0.0.1:5000/api/orders>) and connects to MongoDB when `MONGO_URI` is set.

### `tests/test_orders.py` — tests (62 checks)

```powershell
python -m pytest
```

- **Orders and the API:** creating and updating orders, automatic numbers, validation, status rules, dashboard counts, every API URL, the page.
- **Database side** (second half of the file): the MongoDB repository, date conversion, numbering and retry, database errors (503), and the inventory link. These use a small fake of a database collection, so they need no connection. They do **not** replace one real test against Atlas.

---

## 4. How the files connect

```
Browser (manage.html)
      │  fetch
      ▼
routes.py                 <- URLs and JSON
      │
      ▼
services.py               <- validation and rules
      │
      ▼
repository.py  ──►  mock mode:      in-memory list
                    database mode:  MongoOrderRepository ──► orders + inventory (MongoDB)
```

## 5. For the dashboard (Teresa)

Either call `GET /api/orders/summary`, or in Python:

```python
from app.orders.services import get_order_summary
get_order_summary()
# {"total_orders": 50, "total_active_orders": 37,
#  "orders_by_status": {"Pending": 15, "Departed": 15, "Customs On Hold": 5, "Complete": 13}}
```

The keys match the dashboard summary format in Jasmine's interface definitions.

## 6. Assumptions and to-do

**To confirm with the team**

- **Status transition rules** (ask Venus): Pending → Departed or Customs On Hold; Departed and Customs On Hold can switch between each other, and both can go to Complete; Complete is final. Edit `ALLOWED_TRANSITIONS` in `services.py` to change them.
- **"Active orders"** (ask Jasmine and Teresa): currently every order that is not Complete.
- **Items on an order**: the database validator asks for at least one item (it only warns), while the main README and project scope treat items as optional. This module allows empty items.
- **Status history**: removed, because the team lead marked `order_status_events` as out of scope. The `actor` and `note` fields in the status API are accepted but not stored.

**To do later**

- `created_by` is `demo_user`; the schema expects a `users._id`. Replace it once Celine's login is ready.
- Restrict access by role (only Operations Manager and Customer Service Staff may work with orders), which needs Celine's role check.
- If Adela's inventory module provides its own lookup function, point `set_inventory_lookup()` at it instead of reading the `inventory` collection directly.
