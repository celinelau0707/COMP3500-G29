"""Exception-management MVP built on Schema v1. Mock data comes from mock_ship_DATA.xlsx.

    python mvp_app.py          then open http://127.0.0.1:8000

Keep mock_ship_DATA.xlsx in the same folder as this file.

"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, render_template, abort, send_file

from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

# Load settings from .env in this file's folder.
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

MONGO_URL = os.getenv("MONGO_URL", "").strip()
MONGO_DB = os.getenv("MONGO_DB", "Schema").strip()
HOST = "127.0.0.1"
PORT = int(os.getenv("PORT", "8000"))

if not MONGO_URL:
    raise RuntimeError(
        "MONGO_URL is missing. Add your MongoDB connection string to .env."
    )

client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=8000)
db = client[MONGO_DB]


def now_utc():
    return datetime.now(timezone.utc)


def json_safe(value):
    """Convert MongoDB values into JSON-compatible values."""
    if isinstance(value, ObjectId):
        return str(value)

    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()

    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}

    if isinstance(value, list):
        return [json_safe(v) for v in value]

    return value


def get_records(collection_name, limit=500):
    return [
        json_safe(doc)
        for doc in db[collection_name].find().limit(limit)
    ]


def parse_date(value):
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    return dt


def find_role_id(*role_names):
    """Find a matching role in the roles collection."""
    roles = list(db.roles.find())
    wanted = [name.strip().lower() for name in role_names]

    for role in roles:
        name = str(
            role.get("role_name")
            or role.get("name")
            or role.get("role")
            or ""
        ).strip().lower()

        if name in wanted:
            return role.get("_id")

    # Fallback for slightly different role names.
    for role in roles:
        name = str(
            role.get("role_name")
            or role.get("name")
            or role.get("role")
            or ""
        ).strip().lower()

        if any(term in name for term in wanted):
            return role.get("_id")

    return None


def create_exception(
    exception_type,
    description,
    priority,
    responsible_role_id,
    related_order_id=None,
    related_inventory_item_id=None,
    suggested_action="",
):
    """Create an exception only if an equivalent active one does not exist."""
    query = {
        "exception_type": exception_type,
        "description": description,
        "status": {"$in": ["Open", "In Progress"]},
    }

    if related_order_id is not None:
        query["related_order_id"] = related_order_id

    if related_inventory_item_id is not None:
        query["related_inventory_item_id"] = related_inventory_item_id

    if db.exceptions.find_one(query, {"_id": 1}):
        return False

    stamp = now_utc()

    db.exceptions.insert_one({
        "_id": ObjectId(),
        "exception_type": exception_type,
        "related_order_id": related_order_id,
        "related_inventory_item_id": related_inventory_item_id,
        "priority": priority,
        "description": description,
        "status": "Open",
        "responsible_user_id": None,
        "responsible_role_id": responsible_role_id,
        "suggested_action": suggested_action,
        "follow_ups": [],
        "created_at": stamp,
        "updated_at": stamp,
    })

    return True


def detect_exceptions():
    """Detect low stock, overdue orders and basic data-quality issues."""
    created = 0

    inventory_role = find_role_id(
        "Inventory / Warehouse Staff",
        "Inventory/Warehouse Staff",
        "Inventory Staff",
        "Warehouse Staff",
    )

    service_role = find_role_id(
        "Customer Service Staff",
        "Customer Service",
    )

    # 1. Low inventory exceptions
    # Inventory remains in the backend for exception detection,
    # but is not displayed as a dashboard section.
    for item in db.inventory.find():
        stock = item.get("current_stock")
        minimum = item.get("minimum_stock_level")

        if not isinstance(stock, (int, float)):
            continue

        if not isinstance(minimum, (int, float)):
            continue

        if stock >= minimum:
            continue

        product = (
            item.get("product_name")
            or item.get("sku")
            or str(item.get("_id"))
        )

        if stock <= 0:
            priority = "Critical"
        elif stock <= minimum / 2:
            priority = "High"
        else:
            priority = "Medium"

        description = (
            f"Low inventory for {product}: current stock is {stock}, "
            f"below minimum level {minimum}."
        )

        created += int(create_exception(
            "Low Inventory",
            description,
            priority,
            inventory_role,
            related_inventory_item_id=item.get("_id"),
            suggested_action=(
                "Review stock levels and arrange replenishment if required."
            ),
        ))

    # 2. Delayed-order exceptions
    now = now_utc()

    for order in db.orders.find():
        status = str(order.get("status", "")).strip().lower()

        if status == "complete" or order.get("actual_delivery_date"):
            continue

        expected = parse_date(order.get("expected_delivery_date"))

        # Only flag orders more than 24 hours overdue.
        if expected is None:
            continue

        if (now - expected).total_seconds() <= 24 * 3600:
            continue

        days_late = (now - expected).total_seconds() / 86400
        order_ref = order.get("order_number") or str(order.get("_id"))

        priority = "High" if days_late > 7 else "Medium"

        description = (
            f"Order {order_ref} is overdue by approximately "
            f"{days_late:.1f} day(s) and has no actual delivery date."
        )

        created += int(create_exception(
            "Delayed Order",
            description,
            priority,
            service_role,
            related_order_id=order.get("_id"),
            suggested_action=(
                "Check shipment status and contact the relevant party "
                "for an update."
            ),
        ))

    # 3. Basic data-quality exceptions
    for order in db.orders.find():
        order_ref = order.get("order_number") or str(order.get("_id"))
        items = order.get("items")

        if not order.get("customer_name"):
            created += int(create_exception(
                "Data Quality",
                f"Order {order_ref} is missing the customer name.",
                "High",
                service_role,
                related_order_id=order.get("_id"),
                suggested_action=(
                    "Confirm the customer information and update the order."
                ),
            ))

        if not isinstance(items, list) or not items:
            created += int(create_exception(
                "Data Quality",
                f"Order {order_ref} has no order items.",
                "High",
                service_role,
                related_order_id=order.get("_id"),
                suggested_action=(
                    "Review the order and add valid items if appropriate."
                ),
            ))
            continue

        for index, line in enumerate(items, start=1):
            quantity = line.get("quantity")
            unit_price = line.get("unit_price")
            subtotal = line.get("subtotal")

            if (
                not isinstance(quantity, (int, float))
                or quantity <= 0
            ):
                created += int(create_exception(
                    "Data Quality",
                    f"Order {order_ref}, item {index} has an invalid quantity.",
                    "High",
                    service_role,
                    related_order_id=order.get("_id"),
                    suggested_action=(
                        "Correct the quantity to a positive number."
                    ),
                ))
                continue

            if (
                isinstance(unit_price, (int, float))
                and isinstance(subtotal, (int, float))
                and abs(quantity * unit_price - subtotal) > 0.01
            ):
                created += int(create_exception(
                    "Data Quality",
                    (
                        f"Order {order_ref}, item {index} has a subtotal "
                        f"mismatch (expected {quantity * unit_price:.2f}, "
                        f"found {subtotal:.2f})."
                    ),
                    "Medium",
                    service_role,
                    related_order_id=order.get("_id"),
                    suggested_action=(
                        "Verify the quantity, unit price, and subtotal."
                    ),
                ))

    return {
        "created": created,
        "message": (
            f"Detection complete. Created {created} new exception(s)."
        ),
    }


def dashboard_summary():
    total_products = 0
    low_stock = 0

    for item in db.inventory.find(
        {},
        {"current_stock": 1, "minimum_stock_level": 1},
    ):
        total_products += 1
        stock = item.get("current_stock")
        minimum = item.get("minimum_stock_level")

        if (
            isinstance(stock, (int, float))
            and isinstance(minimum, (int, float))
            and stock < minimum
        ):
            low_stock += 1

    active_query = {"status": {"$in": ["Open", "In Progress"]}}
    exceptions_by_type = {}

    for item in db.exceptions.find({}, {"exception_type": 1}):
        kind = item.get("exception_type") or "Uncategorized"
        exceptions_by_type[kind] = exceptions_by_type.get(kind, 0) + 1

    return {
        "total_products": total_products,
        "low_stock": low_stock,
        "total_orders": db.orders.count_documents({}),
        "active_exceptions": db.exceptions.count_documents(active_query),
        "delayed_orders": db.exceptions.count_documents({
            **active_query,
            "exception_type": "Delayed Order",
        }),
        "exceptions_by_type": exceptions_by_type,
    }


# ---------------------------------------------------------------------------
# Flask dashboard integration
# ---------------------------------------------------------------------------

app = Flask(__name__, template_folder=str(BASE_DIR), static_folder=None)


@app.route("/static/<path:filename>", endpoint="static")
def dashboard_stylesheet(filename):
    """Serve the existing root-level CSS without modifying dashboard.css."""
    if filename != "css/dashboard.css":
        abort(404)

    css_path = BASE_DIR / "dashboard.css"

    if not css_path.is_file():
        abort(404)

    return send_file(css_path, mimetype="text/css")


def _role_label(raw_name):
    """Normalize role names to the three owner labels used by the dashboard."""
    name = str(raw_name or "").strip().lower()
    name = name.replace("_", " ").replace("-", " ")
    compact = " ".join(name.split())

    if compact in {
        "warehouse staff",
        "inventory staff",
        "inventory warehouse staff",
        "inventory / warehouse staff",
        "inventory/warehouse staff",
        "warehouse",
    }:
        return "Warehouse Staff"

    if compact in {
        "customer service",
        "customer service staff",
        "customer support",
    }:
        return "Customer Service"

    if compact in {
        "operations manager",
        "operation manager",
        "operations",
        "operations management",
    }:
        return "Operations Manager"

    return str(raw_name).strip() if raw_name else "Unassigned"


def _load_role_names():
    """Build a role-ID-to-display-name lookup from the roles collection."""
    role_names = {}

    try:
        for role in db.roles.find():
            role_id = role.get("_id")
            role_name = (
                role.get("role_name")
                or role.get("name")
                or role.get("role")
            )

            if role_id is not None and role_name:
                role_names[str(role_id)] = _role_label(role_name)

    except PyMongoError:
        pass

    return role_names


def _exception_owner(exception, role_names):
    # Support both newer role-ID records and older sample records.
    direct_owner = exception.get("owner")

    if direct_owner:
        return _role_label(direct_owner)

    role_id = exception.get("responsible_role_id")

    if role_id is not None:
        return _role_label(role_names.get(str(role_id), "Unassigned"))

    # Some older records may store a role name in responsible_user_id.
    responsible_user = exception.get("responsible_user_id")

    if (
        isinstance(responsible_user, str)
        and not ObjectId.is_valid(responsible_user)
    ):
        return _role_label(responsible_user)

    return "Unassigned"


def get_dashboard_data():
    """Return the data structure expected by the existing dashboard template."""
    orders = list(db.orders.find({}))
    inventory = list(db.inventory.find({}))
    exceptions = list(db.exceptions.find({}))
    role_names = _load_role_names()
    active_statuses = {"Open", "In Progress"}

    active_orders = sum(
        1 for order in orders
        if str(order.get("status", "")).strip().lower() != "complete"
    )

    delayed_orders = sum(
        1 for exc in exceptions
        if exc.get("exception_type") == "Delayed Order"
        and exc.get("status") in active_statuses
    )

    low_stock_items = sum(
        1 for item in inventory
        if isinstance(item.get("current_stock"), (int, float))
        and isinstance(item.get("minimum_stock_level"), (int, float))
        and item["current_stock"] < item["minimum_stock_level"]
    )

    open_exceptions = sum(
        1 for exc in exceptions
        if exc.get("status") in active_statuses
    )

    def get_exception_panel(exception_type):
        matched = [
            exc for exc in exceptions
            if exc.get("exception_type") == exception_type
            and exc.get("status") in active_statuses
        ]

        matched.sort(
            key=lambda exc: str(
                exc.get("created_at") or exc.get("_id") or ""
            ),
            reverse=True,
        )

        latest = []

        for exc in matched[:5]:
            latest.append({
                "exception_id": str(
                    exc.get("exception_id") or exc.get("_id", "")
                )[:8],
                "reference": (
                    exc.get("reference")
                    or exc.get("description")
                    or exc.get("order_number")
                    or "No description"
                ),
                "owner": _exception_owner(exc, role_names),
                "priority": exc.get("priority", "Medium"),
                "status": exc.get("status", "Open"),
            })

        return {
            "open_count": len(matched),
            "latest": latest,
        }

    exception_panels = {
        "delayed_order": get_exception_panel("Delayed Order"),
        "low_inventory": get_exception_panel("Low Inventory"),
        "data_quality": get_exception_panel("Data Quality"),
    }

    order_status_counts = {}

    for order in orders:
        status = order.get("status") or "Pending"
        order_status_counts[status] = (
            order_status_counts.get(status, 0) + 1
        )

    numeric_stocks = [
        item.get("current_stock", 0)
        for item in inventory
        if isinstance(item.get("current_stock", 0), (int, float))
    ]

    inventory_summary = {
        "total_items": len(inventory),
        "total_stock": sum(numeric_stocks),
        "low_stock": low_stock_items,
        "out_of_stock": sum(
            1 for item in inventory
            if item.get("current_stock") == 0
        ),
    }

    # Keep the three requested teams visible even when their count is zero.
    owner_counts = {
        "Warehouse Staff": 0,
        "Customer Service": 0,
        "Operations Manager": 0,
    }

    for exc in exceptions:
        if exc.get("status") not in active_statuses:
            continue

        owner = _exception_owner(exc, role_names)

        if owner in owner_counts:
            owner_counts[owner] += 1

    return {
        "summary": {
            "active_orders": active_orders,
            "delayed_orders": delayed_orders,
            "low_stock_items": low_stock_items,
            "open_exceptions": open_exceptions,
        },
        "exception_panels": exception_panels,
        "order_status_counts": order_status_counts,
        "inventory_summary": inventory_summary,
        "owner_counts": owner_counts,
    }


@app.route("/")
@app.route("/dashboard")
def dashboard():
    try:
        data = get_dashboard_data()

    except PyMongoError as exc:
        return (
            "Could not load dashboard data from MongoDB. "
            f"Check your connection settings. Details: {exc}",
            503,
        )

    return render_template(
        "dashboard.html",
        data=data,
        last_refreshed=datetime.now().strftime("%d %b %Y %I:%M %p"),
        current_user_name="Chris Wong",
        current_user_role="Operations Manager",
    )


@app.route("/exceptions/<exception_type>")
def exceptions_page(exception_type=None):
    allowed_types = {
        "delayed_order",
        "low_inventory",
        "data_quality",

        # If a specific type is prvided but invalid, abort
        if exception_type and exception_type not in allowed_types:
            abort(404)

        # Fetch exceptions from MongoDB
        query = {}
        if exception_type:
        # Map URL slug back to db exception_type string
            type_mapping = {
                "delayed_order": "Delayed Order",
                "low_inventory": "Low Inventory",
                "data_quality": "Data Quality"
            }
            query["exception_type"] = type.mapping.get(exception_type)

        exceptions_list = list(db.exceptions.find(query))

        # Convert ObjectIDs to strings for template safety
        for exc in exception_list:
            exc["_id"] = str(exc["_id"])

        return render_template(
            "exceptions/exception_dashboard.html",
            exceptions=exception_list,
            selected_type=exception_type,
            active_page="exceptions"
        )

        return f"Exception page: {exception_type.replace('_',' ').title()}"
    }

    if exception_type not in allowed_types:
        abort(404)

    return f"Exception page: {exception_type.replace('_', ' ').title()}"


# ---------------------------------------------------------------------------
# API endpoints used by dashboard.html
# ---------------------------------------------------------------------------

@app.route("/api/health")
def api_health():
    try:
        client.admin.command("ping")
        return jsonify({
            "ok": True,
            "database": MONGO_DB,
        })

    except PyMongoError as exc:
        return jsonify({
            "ok": False,
            "error": str(exc),
        }), 500


@app.route("/api/summary")
def api_summary():
    try:
        return jsonify(json_safe(dashboard_summary()))

    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/orders")
def api_orders():
    """Return orders for the order-monitoring panel."""
    try:
        return jsonify(get_records("orders"))

    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/exceptions")
def api_exceptions():
    try:
        return jsonify(get_records("exceptions"))

    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/detect", methods=["POST"])
def api_detect():
    try:
        return jsonify(detect_exceptions())

    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500


def main():
    try:
        client.admin.command("ping")
        print(f"Connected to MongoDB database: {MONGO_DB}")

    except PyMongoError as exc:
        print(
            "Warning: MongoDB connection could not be verified: "
            f"{exc}"
        )
        print(
            "The dashboard will return an error until MongoDB is reachable."
        )

    print(f"Dashboard running at http://{HOST}:{PORT}/")

    app.run(
        host=HOST,
        port=PORT,
        debug=False,
        use_reloader=False,
    )


if __name__ == "__main__":
    main()
