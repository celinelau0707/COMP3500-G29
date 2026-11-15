from

# COMP3500-G29 — Logistics Management and Exception Monitoring System

Group 29 project for COMP3500.

A small internal web platform for managing user accounts, inventory, customer orders and operational exceptions. The focus is **exception visibility**: what went wrong, how serious it is, who is responsible, and what should happen next.

The system answers five everyday questions:

- What inventory is currently available, and what is running low?
- What is the status of each order?
- Which orders are delayed or on customs hold?
- Which records contain problems that need correcting?
- Who is responsible for resolving an exception?

> **Status: early development.** Nothing is implemented yet. The setup instructions below describe the agreed target structure.

## Team

| Member  | Role                               | Owns                                                     |
| ------- | ---------------------------------- | -------------------------------------------------------- |
| Celine  | Project Manager                    | Login & User Management, progress tracking               |
| Jasmine | Software Architect + Data Engineer | ER diagram, architecture, database foundation and schema |
| Teresa  | Requirements                       | Dashboard and cross-module integration                   |
| Venus   | Developer                          | Exception assignment and follow-up tracking              |
| Adela   | Use Cases                          | Inventory management                                     |
| Andy    | Stakeholder Analysis               | Order management                                         |
| Bruce   | QA Engineer                        | Test plan, test cases, UAT                               |

## User Roles

Four roles are supported. Users are granted exactly one role.

| Role                        | Can do                                                                       |
| --------------------------- | ---------------------------------------------------------------------------- |
| Operations Manager          | View everything: inventory, orders, exceptions, dashboards                   |
| Inventory / Warehouse Staff | Add and update stock, view inventory, see low-stock and inventory exceptions |
| Customer Service Staff      | Create, update and track orders, see order-related exceptions                |
| System Administrator        | Create, update and view user accounts, manage roles and access               |

## Functional Scope

- **User management** — login, role-based access control, administrator-managed account creation and updates.
- **Inventory management** — add stock, update quantities, view inventory by product or SKU, low-stock alerts.
- **Order management** — create, update and view orders, track status through `Pending` → `Departed` → `Customs On Hold` → `Complete`.
- **Exception monitoring** — detect low inventory, delayed order and data quality exceptions, and record follow-up actions.
- **Dashboard** — counts and summaries: active orders, orders by status, low-stock items, open exceptions, exceptions by type, inventory totals.

Explicitly **out of scope**: live carrier integrations, real-time GPS or container tracking, automated purchasing or fulfilment, demand-forecasting models, blockchain, autonomous AI decision-making, mobile apps, IoT or barcode hardware, and payment processing. See docs for the full list.

## Tech Stack

| Layer                 | Technology                                         |
| --------------------- | -------------------------------------------------- |
| Backend               | Python 3 + Flask                                   |
| Database              | MongoDB (via PyMongo)                              |
| Frontend              | HTML, CSS, Bootstrap, JavaScript, Jinja2 templates |
| Charts                | Chart.js                                           |
| Data analysis / rules | pandas                                             |
| Authentication        | Werkzeug password hashing + Flask sessions         |
| Testing               | pytest                                             |
| Configuration         | python-dotenv (`.env`)                           |

## Repository Structure

```
COMP3500-G29/
├── app.py                  # Flask entry point
├── config.py               # reads configuration from .env
├── requirements.txt
├── .env.example            # template only — never commit a real .env
├── .gitignore
├── app/
│   ├── __init__.py         # app factory and blueprint registration
│   ├── db.py               # MongoDB connection and collection helpers
│   ├── auth/               # login, logout, role checks        (Celine)
│   ├── users/              # administrator account management  (Celine)
│   ├── inventory/          # inventory and stock               (Adela)
│   ├── orders/             # order records and status          (Andy)
│   ├── exceptions/         # exception detection and follow-up (Venus)
│   ├── dashboard/          # summaries and charts              (Teresa)
│   ├── templates/          # Jinja2 templates
│   └── static/             # css, js, images
├── data/                   # sample and seed data (JSON)
├── scripts/                # one-off helpers, e.g. seed_data.py
├── docs/                   # diagrams, schema notes, presentation exports
└── tests/                  # pytest test suite
```

## Getting Started

### Prerequisites

- Python 3.10 or newer
- MongoDB — either a local server or a free MongoDB Atlas cluster
- Git

### Setup

```Shell
git clone https://github.com/celinelau0707/COMP3500-G29.git
cd COMP3500-G29
```

Create a virtual environment and install dependencies (Windows PowerShell):

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create your local configuration file and fill in your own values:

```powershell
Copy-Item .env.example .env
```

Generate a personal Flask session key and add it to `.env`:

```powershell
python -c "import secrets; print(secrets.token_hex(24))"
```

Copy the printed value into `.env` as:

```text
SECRET_KEY=<paste the generated value here>
```

The key is local to your machine and does not need to match other teammates.

Load the sample data, then start the app:

```powershell
python scripts/seed_data.py
python app.py
```

The app runs at [http://127.0.0.1:5000](http://127.0.0.1:5000).

## Environment Variables

Configuration lives in `.env`, which is **git-ignored**. `.env.example` is the committed template.

| Variable          | Purpose                                                        |
| ----------------- | -------------------------------------------------------------- |
| `SECRET_KEY`    | Flask session signing key. Generate your own; never commit it. |
| `MONGO_URI`     | MongoDB connection string, local or Atlas.                     |
| `MONGO_DB_NAME` | Database name, e.g. `comp3500_g29`.                          |
| `FLASK_ENV`     | `development` or `production`.                             |

**Never commit `.env`, credentials, or private keys.** If a secret is committed by accident, rotate it — deleting the file is not enough.

## Development Accounts

Sample accounts are created by `scripts/seed_data.py`, one per role, using development-only passwords defined in that script.

| Username      | Role                        |
| ------------- | --------------------------- |
| `admin`     | System Administrator        |
| `ops`       | Operations Manager          |
| `inventory` | Inventory / Warehouse Staff |
| `service`   | Customer Service Staff      |

These are throwaway development accounts. Do not reuse these credentials anywhere else.

## Data Model (Schema v1)

MongoDB collections, aligned with the agreed Schema v1. Field names listed here are the contract between modules — do not rename them locally.

| Collection          | Key fields                                                                                                                                                                                                       |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `users`           | `_id`, `username`, `password_hash`, `email`, `full_name`, `role_id`, `is_active`, `created_at`, `updated_at`                                                                                   |
| `roles`           | `_id`, `role_name`, `description`, `permissions[]`                                                                                                                                                       |
| `inventory_items` | `_id`, `sku`, `product_name`, `unit_price`, `minimum_stock_level`, `current_stock`, `location`, timestamps                                                                                         |
| `orders`          | `_id`, `order_number`, `customer_name`, `status`, `created_by`, `expected_delivery_date`, `items[]` (embedded order items), timestamps                                                             |
| `exceptions`      | `_id`, `exception_type`, `related_order_id`, `related_inventory_item_id`, `priority`, `status`, `responsible_user_id`, `responsible_role_id`, `suggested_action`, `follow_ups[]`, timestamps |

Relationships are mixed by design: `Order → OrderItem` and `InventoryItem → StockRecord` are embedded; `User → Role` and `Exception → Order / InventoryItem` are references. Jasmine owns the full ER diagram and field-level documentation in `docs/`.

## Running Tests

```bash
pytest
```

Test coverage targets, per the project scope: login and role-access, inventory updates, order status transitions, low-stock detection, delayed-order detection and data-quality validation.
