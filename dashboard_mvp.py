from pathlib import Path
from pymongo import MongoClient

MONGO_URI = "mongodb+srv://Kuro:abc12345678@cluster0.n5hfjhx.mongodb.net/admin?retryWrites=true&w=majority"
client = MongoClient(MONGO_URI)
db = client["Schema"]

def get_dashboard_data():

    def load_data():
        orders = list(db.orders.find({}))
        inventory = list(db.inventory.find({}))
        exceptions = list(db.exceptions.find({}))
        return orders, inventory, exceptions

    #Load data from MongoDB
    orders, inventory, exceptions = load_data()

    # Calculate KPI Cards in row 1
    active_orders = sum( 
        1 for order in orders
        if order.get("status") != "Complete"
    )

    delayed_orders = sum(
        1 for e in exceptions
        if e.get("exception_type") == "Delayed Order" and e.get("status") in {"Open", "In Progress"}
    )

    low_stock_items = sum(
        1 for item in inventory
        if item.get("current_stock",0) <= item.get("minimum_stock_level", 0)
    )

    open_exceptions = sum(
        1 for e in exceptions
        if e.get("status") in ["Open", "In Progress"]
    )

    # Create dashboard summary 
    summary = {
        "active_orders": active_orders,
        "delayed_orders": delayed_orders,
        "low_stock_items": low_stock_items,
        "open_exceptions": open_exceptions
    }

    # Create exception panels 
    def get_exception_panel(exceptions_list, exception_type):
        active_statuses = {"Open", "In Progress"}
        filtered = []

        for e in exceptions_list:
            if e.get("exception_type") == exception_type and e.get("status") in active_statuses:
                filtered.append({
                    "exception_id": str(e.get("_id", ""))[:8],
                    "reference": e.get("description", "No description"),
                    "owner": e.get("responsible_user_id", "Unassigned"),
                    "priority": e.get("priority", "Medium"),
                    "status": e.get("status", "Open")
                })
        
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
        status = order.get("status", "Pending")
        order_status_counts[status] = (
            order_status_counts.get(status, 0) +1
        )

    # Inventory summary
    inventory_summary = {
        "total_items": len(inventory),
        "total_stock": sum(item.get("current_stock",0) for item in inventory),
        "low_stock": sum(1 for item in inventory if item.get("current_stock",0) <= item.get("minimum_stock_level",0)),
        "out_of_stock": sum(1 for item in inventory if item.get("current_stock",0) == 0)
    }

    # Number of exceptions by owner
    owner_counts = {}
    for exception in exceptions:
        if exception.get("status") in {"Open", "In Progress"}:
            owner = exception.get("responsible_user_id", "Unassigned")
            owner_counts[owner] = owner_counts.get(owner, 0) +1

    return{
        "summary": summary,
        "exception_panels": exception_panels,
        "order_status_counts": order_status_counts,
        "inventory_summary": inventory_summary,
        "owner_counts": owner_counts
    }


