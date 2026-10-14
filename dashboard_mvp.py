from pathlib import Path
import json

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

def get_dashboard_data():

    def load_data():
        with open(DATA_DIR / "order.json", encoding="utf-8") as f:
            orders = json.load(f)
        with open(DATA_DIR / "inventory.json", encoding="utf-8") as f:
            inventory = json.load(f)
        with open(DATA_DIR / "exception.json", encoding="utf-8") as f:
            exceptions = json.load(f)
        return orders, inventory, exceptions
    
    #Load data from JSON files
    orders, inventory, exceptions = load_data()

    # Calculate KPI Cards in row 1
    active_orders = sum( 
        1 for order in orders
        if order["status"] != "Complete"
    )

    delayed_orders = sum(
        1 for e in exceptions
        if e["type"] == "Delayed Order" and e["status"] in {"Open", "In Progress"}
    )

    low_stock_items = sum(
        1 for item in inventory
        if item["quantity"] < item["threshold"]
    )

    open_exceptions = sum(
        1 for e in exceptions
        if e["status"] in ["Open", "In Progress"]
    )

    # Create dashboard summary 
    summary = {
        "active_orders": active_orders,
        "delayed_orders": delayed_orders,
        "low_stock_items": low_stock_items,
        "open_exceptions": open_exceptions
    }

    # Create exception panels 
    def get_exception_panel(exceptions, exception_type):
        active_statuses = {"Open", "In Progress"}

        filtered = [
            e for e in exceptions
            if e["type"] == exception_type and e["status"] in active_statuses
        ]
        return {
            "open_count": len(filtered),
            "latest": filtered[:5]
        }

    exception_panels = {
        "delayed_order":
            get_exception_panel(
                exceptions, "Delayed Order"
            ),
        "low_inventory":
            get_exception_panel(
                exceptions, "Low Inventory"
            ),
        "data_quality":
            get_exception_panel(
                exceptions, "Data Quality"
            )
    }

    # Overview in row 3: Order by status
    order_status_counts = {}
    for order in orders:
        status = order["status"]
        order_status_counts[status] = (
            order_status_counts.get(status, 0) +1
        )

    # Inventory summary
    inventory_summary = {
        "total_items": len(inventory),
        "total_stock": sum(item["quantity"] for item in inventory),
        "low_stock": sum(1 for item in inventory if item["quantity"] < item["threshold"]),
        "out_of_stock": sum(1 for item in inventory if item["quantity"]==0)
    }

    # Number of exceptions by owner
    owner_counts = {}
    for exception in exceptions:
        if exception["status"] in {"Open", "In Progress"}:
            owner = exception["owner"]
            owner_counts[owner] = (owner_counts.get(owner, 0) +1)

    return{
        "summary": summary,
        "exception_panels": exception_panels,
        "order_status_counts": order_status_counts,
        "inventory_summary": inventory_summary,
        "owner_counts": owner_counts
    }



# @app.route('/dashboard')
#def dashboard():
#    data = dashboard_mvp.get_dashboard_data()
#    return render_template("dashboard.html", data=data) 