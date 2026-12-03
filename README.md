# COMP3500-G29 — Logistics Management and Exception Monitoring System

Group 29 project for COMP3500SEF (Software Engineering), Hong Kong Metropolitan University.

A small internal web platform for managing user accounts, inventory, customer orders and operational exceptions. The focus is **exception visibility**: what went wrong, how serious it is, who is responsible, and what should happen next.

The system answers six everyday questions:

- What inventory is currently available, and what is running low?
- What is the status of each order?
- Which orders are delayed or on customs hold?
- Which records contain problems that need correcting?
- Who is responsible for resolving an exception?
- What is the overall operational picture right now?

> **Status:** all five modules are implemented and connected to MongoDB (user management, inventory, orders, exception monitoring, dashboard). Sample data is used for development and demonstration. Automated tests: see [Running Tests](#running-tests).

## Team

| Member  | Role                               | Owns                                                     |
| ------- | ---------------------------------- | -------------------------------------------------------- |
| Celine  | Project Manager                    | Login & User Management, progress tracking               |
| Jasmine | Software Architect + Data Engineer | ER diagram, architecture, database foundation and schema |
| Teresa  | Requirements                       | Dashboard and cross-module integration                   |
| Venus   | Developer                          | Exception detection, assignment and follow-up tracking   |
| Adela   | Use Cases                          | Inventory management                                     |
| Andy    | Stakeholder Analysis               | Order management                                         |
| Bruce   | QA Engineer                        | Test plan, test cases, UAT                               |

## User Roles

Four roles are supported. Each user has exactly one role. Access is enforced on the server through capability checks (`app/roles.py`, `app/auth/decorators.py`), not only hidden in the interface. A user without the right capability sees a 403 page.

| Role                        | Can do                                                                       |
| --------------------------- | ---------------------------------------------------------------------------- |
| Operations Manager          | View inventory, orders, exceptions and the dashboard; reassign exceptions    |
| Inventory / Warehouse Staff | Add and update stock, view inventory, see low-stock and inventory exceptions |
| Customer Service Staff      | Create, update and track orders, see order-related exceptions                |
| System Administrator        | Create, update and view user accounts, manage roles, reset passwords         |

## Functional Scope

- **User management** — login and logout, role-based access control, administrator-managed accounts (create, edit, change role, activate or deactivate, reset password), audit log of login and account events.
- **Inventory management** — add, update and delete items, unique SKU check, low-stock and out-of-stock highlighting, search by SKU.
- **Order management** — create, update and view orders, automatic order numbers, SKU validation against inventory, status tracking (see the status flow below).
- **Exception monitoring** — detect Low Inventory, Delayed Order and Data Quality exceptions on demand, assign an owner, record follow-ups, filter by status and priority.
- **Dashboard** — active orders, orders by status, low-stock items, open exceptions, exceptions by type, inventory summary, exceptions per responsible user or team.

Explicitly **out of scope**: live carrier integrations, real-time GPS or container tracking, automated purchasing or fulfilment, demand-forecasting models, blockchain, autonomous AI decision-making, mobile apps, IoT or barcode hardware, and payment processing.

### Order status flow (as implemented)

| From             | Allowed next status             |
| ---------------- | ------------------------------- |
| Pending          | Departed, Customs On Hold       |
| Departed         | Customs On Hold, Complete       |
| Customs On Hold  | Departed, Complete              |
| Complete         | none (final)                    |

### Delayed-order rule (as implemented)

An order is flagged when it is not complete, has no actual delivery date, and is more than 24 hours past its expected delivery date. Priority is High if it is more than 7 days late, otherwise Medium. Exception rules live in `app/exception/mvp_app.py`.

## Tech Stack

| Layer          | Technology                                                       |
| -------------- | ---------------------------------------------------------------- |
| Backend        | Python 3 + Flask                                                 |
| Database       | MongoDB (via PyMongo)                                            |
| Frontend       | Flask/Jinja2 templates, HTML, CSS, JavaScript                    |
| UI libraries   | Bootstrap 5 and Chart.js (loaded from a CDN, so internet needed) |
| Authentication | Werkzeug password hashing + Flask sessions                       |
| Data loading   | R script (`scripts/Schema.R`, uses mongolite)                    |
| Testing        | pytest                                                           |
| Configuration  | python-dotenv (`.env`)                                           |

## Repository Structure

```
COMP3500-G29/
├── run.py                  # Flask entry point: registers blueprints, dashboard and exception routes
├── requirements.txt
├── .env.example            # template only — never commit a real .env
├── .gitignore
├── app/
│   ├── db.py               # MongoDB connection, user/role access, audit log
│   ├── roles.py            # role names and capability map
│   ├── auth/               # login, logout, access decorators      (Celine)
│   ├── users/              # administrator account management      (Celine)
│   ├── inventory/          # inventory and stock                   (Adela)
│   ├── orders/             # order pages, JSON API, services       (Andy)
│   ├── exception/          # exception detection and follow-up     (Venus)
│   ├── dashboard_mvp.py    # dashboard data aggregation            (Teresa)
│   ├── templates/          # shared Jinja2 templates
│   └── static/             # css
├── scripts/
│   ├── Schema.R            # main data loader: builds collections, validators, indexes
│   ├── generate_password_hash.py
│   ├── seed_data.py        # deprecated early JSON seed, the app does not read it
│   └── README.md
├── docs/
│   └── qa-test-accounts.md # demo login accounts for testers
├── dashboard_readme.md     # dashboard developer notes
└── app/orders/README_orders.md   # order module notes
```

## Getting Started

### Prerequisites

- Python 3.10 or newer
- Git
- MongoDB: either a local server or a free MongoDB Atlas cluster
- R with the packages `mongolite`, `readr`, `dplyr`, `tibble`, `jsonlite` (only needed to load the sample data)

### 1. Clone and install

```bash
git clone https://github.com/celinelau0707/COMP3500-G29.git
cd COMP3500-G29
```

Create a virtual environment and install dependencies (Windows PowerShell):

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS or Linux:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure `.env`

Create your local configuration file and fill in your own values:

```bash
cp .env.example .env        # PowerShell: Copy-Item .env.example .env
```

Generate a personal Flask session key and paste it into `.env`:

```bash
python -c "import secrets; print(secrets.token_hex(24))"
```

| Variable         | Used by          | Purpose                                                       |
| ---------------- | ---------------- | ------------------------------------------------------------- |
| `MONGO_URI`      | app and Schema.R | MongoDB connection string, local or Atlas                     |
| `MONGO_DB_NAME`  | app and Schema.R | Database name. The code defaults to `Schema` if unset         |
| `SECRET_KEY`     | app              | Flask session signing key. Generate your own; never commit it |
| `MONGO_USERNAME` | Schema.R only    | Database user, used to fill the connection string template    |
| `MONGO_PASSWORD` | Schema.R only    | Database password                                             |
| `BASE_PATH`      | Schema.R only    | Folder that holds the source CSV files                        |

The app must point at the same database that `Schema.R` loaded. **Never commit `.env`, credentials, or private keys.** If a secret is committed by accident, rotate it, because deleting the file is not enough.

### 3. Load the sample data

The app reads from MongoDB only. `scripts/Schema.R` builds the `roles`, `users`, `inventory`, `orders` and `exceptions` collections (plus supporting ones the app does not read yet), with validators and indexes. It reads four CSV files from `BASE_PATH`:

- `supply_chain_data.csv`
- `dynamic_supply_chain_logistics_dataset.csv`
- `ML-Dataset.csv`
- `smart_logistics_dataset.csv`

<!-- TODO (team): these CSV files are not in the repository. Add them (or a download link) here, or a fresh clone cannot load the data. -->

> **TODO for the team:** state where to get the four CSV files, for example a shared folder link or a `data/` folder in the repository.

Then run:

```bash
Rscript scripts/Schema.R
```

Re-running the script removes and re-inserts each collection, so it resets all data.

### 4. Start the app

```bash
python run.py
```

The app runs at <http://127.0.0.1:5000>. A quick check that the database connection works: open <http://127.0.0.1:5000/api/health>.

## Development Accounts

Seeded demo accounts, one per role:

| Username    | Role                        |
| ----------- | --------------------------- |
| `admin`     | System Administrator        |
| `ops_mgr`   | Operations Manager          |
| `inv_staff` | Inventory / Warehouse Staff |
| `cs_staff`  | Customer Service Staff      |

Passwords for testers are listed in [`docs/qa-test-accounts.md`](docs/qa-test-accounts.md). They are demo-only; do not reuse them anywhere else, and change them for any real deployment. The `password_hash` values in MongoDB are salted Werkzeug (scrypt) hashes, never plain text.

## Data Model

Collections used by the application. Field names are the contract between modules, so do not rename them locally.

| Collection   | Key fields                                                                                                                                                                  |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `roles`      | `_id`, `role_name`, `description`, `permissions[]`                                                                                                                          |
| `users`      | `_id`, `username`, `password_hash`, `email`, `full_name`, `role_id`, `is_active`, `created_at`, `updated_at`                                                                |
| `inventory`  | `_id`, `sku`, `product_name`, `category`, `unit_price`, `minimum_stock_level`, `current_stock`, `location`, `stock_records[]` (embedded), timestamps                          |
| `orders`     | `_id`, `order_number`, `customer_name`, `status`, `created_by`, `expected_delivery_date`, `items[]` (embedded order items), timestamps                                      |
| `exceptions` | `_id`, `exception_type`, `related_order_id`, `related_inventory_item_id`, `priority`, `status`, `description`, `responsible_user_id`, `responsible_role_id`, `suggested_action`, `follow_ups[]` (embedded), timestamps |
| `audit_logs` | Created by the app on first use: login, logout, failed login, account changes, exception detection, assignment and follow-up                                                |

Relationships are mixed by design: order items, stock records and follow-ups are embedded in their parent document; `User → Role` and `Exception → Order / Inventory item` are references. Unique indexes are created by `Schema.R` on `users.username`, `inventory (sku, location)` and `orders.order_number`. The ER diagram and field-level notes are in the project report.

## Running Tests

<!-- TODO (team): replace this section once the pytest suite is pushed. -->

> **TODO for the team:** no `tests/` folder is committed yet. When it is, `pytest` runs it from the repository root. Until then, manual test results are in the project report (testing evidence appendix).

Planned coverage, per the project scope: login and role access, inventory updates, order status transitions, low-stock detection, delayed-order detection and data-quality validation.

## Known Limitations

- Exception detection runs on demand ("Detect exceptions"), not on a schedule.
- Stock quantity validation is incomplete: negative quantities can still be entered through the inventory form.
- The database connection in `app/db.py` currently skips TLS certificate verification (`tlsAllowInvalidCertificates=True`), which is acceptable for a course demo but must be removed for production use.
- Bootstrap and Chart.js load from a CDN, so the interface needs internet access.
- No live carrier, customs or supplier integrations (out of scope).
