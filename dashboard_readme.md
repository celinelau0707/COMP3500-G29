# Logistics Management System - Developer Setup & Navigation Guide

This project is a Flask-based Logistics Management System built for the Software Engineering course (COMP3500). It features real-time operational summaries, exception monitoring, and CRUD management for inventory and orders using MongoDB (`Schema` database).

---

## 🛠️ Prerequisites & Setup

1. **Environment Setup**: Ensure Python 3.x and `pip` are installed.
2. **Install Dependencies**:
   ```bash
   pip install flask pymongo python-dotenv
   ```
3. **Environment Configuration (`.env`)**:
   Ensure you have a `.env` file in the root directory configured as follows:
   ```env
   MONGO_URI=your_mongodb_connection_string
   MONGO_DB_NAME=Schema
   ```

---

## 🚀 Running the Application

Start the Flask development server by running:

```bash
python run.py
```

Once running, the application will be accessible at `http://127.0.0.1:5000/`.

---

## 🌐 Application Routes & Page Links

| Module / Feature | Route Path | Description |
| :--- | :--- | :--- |
| **Home Redirect** | `http://127.0.0.1:5000/` | Automatically redirects to the main Dashboard. |
| **Dashboard** | `http://127.0.0.1:5000/dashboard` | Main operational overview displaying KPIs, exception panels, and inventory/order statistics. |
| **Inventory List** | `http://127.0.0.1:5000/inventory/` | View all inventory items, search by SKU, and filter by stock status (`low_stock`, `out_of_stock`). |
| **Add Inventory Item** | `http://127.0.0.1:5000/inventory/add` | Form to create new inventory items with Save and Cancel options. |
| **Update Inventory Item** | `http://127.0.0.1:5000/inventory/update/<item_id>` | Edit existing item details and stock levels. |
| **Exceptions Detail** | `http://127.0.0.1:5000/exceptions/<exception_type>` | View specific exceptions (`delayed_order`, `low_inventory`, or `data_quality`). |

---

## 📁 Project Structure Overview

```text
Comp3500 project/
│
├── app/
│   ├── inventory/
│   │   ├── __init__.py
│   │   └── routes.py         # Inventory routes, search logic, & status filtering
│   └── orders/
│       ├── __init__.py
│       ├── repository.py
│       ├── routes.py
│       └── services.py
│
├── static/
│   └── css/
│       └── dashboard.css     # UI styling for Dashboard and navigation components
│
├── templates/
│   ├── inventory/
│   │   ├── form.html         # Add / Update item form
│   │   └── list.html         # Inventory list table with search & filter UI
│   ├── orders/
│   │   └── manage.html
│   ├── base.html             # Base layout template
│   ├── dashboard.html        # Main dashboard panel template
│   └── sidebar.html          # Universal sidebar navigation
│
├── .env                      # Database configuration (MONGO_DB_NAME=Schema)
├── dashboard_mvp.py          # Dashboard KPI calculation logic & DB aggregations
├── run.py                    # Main application entry point & root routes
└── README.md                 # Project documentation
```