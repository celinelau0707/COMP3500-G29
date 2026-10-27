from datetime import datetime, timezone
from flask import Flask, render_template, abort, jsonify
from app.dashboard_mvp import get_dashboard_data
from app.inventory.routes import bp as inventory_bp  # blueprints
from app.orders import orders_bp, orders_pages_bp, init_mongo_storage
from bson import ObjectId
from pymongo.errors import PyMongoError
import os
from dotenv import load_dotenv

from app.auth.decorators import current_user, login_required, capability_required
from app.auth.routes import bp as auth_bp
from app.users.routes import bp as users_bp
from app.db import db, ping
from app import roles

load_dotenv()

app = Flask(__name__, 
            template_folder="app/templates",
            static_folder ="app/static")
app.secret_key = "unique123"

# pass the shared db to the order module
init_mongo_storage(db)

# register all blueprints
app.register_blueprint(inventory_bp)
app.register_blueprint(orders_pages_bp, url_prefix="/orders")   # web interface
app.register_blueprint(orders_bp, url_prefix="/api/orders")         # JSON API interface
app.register_blueprint(auth_bp)
app.register_blueprint(users_bp)


@app.context_processor
def inject_user():
    """Make the logged-in user and a role check available to templates."""
    user = current_user()

    def has_role(*capabilities):
        if user is None:
            return False
        return any(
            roles.role_has_capability(user.get("role_name"), capability)
            for capability in capabilities
        )

    return {"current_user": user, "has_role": has_role}


# for solving exception API endpoints
def json_safe(value):
    # Convert MongoDB values into JSON-compatible values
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

def get_records(collection_name, query=None, limit=500):
    return [
        json_safe(doc)
        for doc in db[collection_name].find(query or {}).limit(limit)
    ]


def exception_visibility_query(user):
    """Limit exceptions to what the user's role may see (FR-EM-10).

    A role that can see both orders and inventory (the Operations Manager)
    sees everything. Inventory staff see inventory-related exceptions and
    customer-service staff see order-related exceptions.
    """
    role_name = (user or {}).get("role_name")
    if not role_name:
        return {}

    can_see_orders = roles.role_has_capability(role_name, "view_orders")
    can_see_inventory = roles.role_has_capability(role_name, "view_inventory")

    if can_see_orders and can_see_inventory:
        return {}
    if can_see_inventory:
        return {"$or": [
            {"exception_type": "Low Inventory"},
            {"related_inventory_item_id": {"$exists": True, "$ne": None}},
        ]}
    if can_see_orders:
        return {"$or": [
            {"exception_type": "Delayed Order"},
            {"related_order_id": {"$exists": True, "$ne": None}},
        ]}
    return {}

def now_utc():
    return datetime.now(timezone.utc)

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
    roles = list(db.roles.find())
    wanted = [name.strip().lower() for name in role_names]
    for role in roles:
        name = str(role.get("role_name") or role.get("name") or role.get("role") or "").strip().lower()
        if name in wanted:
            return role.get("_id")
    for role in roles:
        name = str(role.get("role_name") or role.get("name") or role.get("role") or "").strip().lower()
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
    created = 0
    inventory_role = find_role_id("Inventory / Warehouse Staff", "Inventory/Warehouse Staff", "Inventory Staff", "Warehouse Staff")
    service_role = find_role_id("Customer Service Staff", "Customer Service")

    for item in db.inventory.find():
        stock = item.get("current_stock")
        minimum = item.get("minimum_stock_level")
        if not isinstance(stock, (int, float)) or not isinstance(minimum, (int, float)):
            continue
        if stock >= minimum:
            continue
        product = item.get("product_name") or item.get("sku") or str(item.get("_id"))
        priority = "Critical" if stock <= 0 else ("High" if stock <= minimum / 2 else "Medium")
        description = f"Low inventory for {product}: current stock is {stock}, below minimum level {minimum}."
        created += int(create_exception(
            "Low Inventory", description, priority, inventory_role,
            related_inventory_item_id=item.get("_id"),
            suggested_action="Review stock levels and arrange replenishment if required."
        ))

    now = now_utc()
    for order in db.orders.find():
        status = str(order.get("status", "")).strip().lower()
        if status == "complete" or order.get("actual_delivery_date"):
            continue
        expected = parse_date(order.get("expected_delivery_date"))
        if expected is None or (now - expected).total_seconds() <= 24 * 3600:
            continue
        days_late = (now - expected).total_seconds() / 86400
        order_ref = order.get("order_number") or str(order.get("_id"))
        priority = "High" if days_late > 7 else "Medium"
        description = f"Order {order_ref} is overdue by approximately {days_late:.1f} day(s)."
        created += int(create_exception(
            "Delayed Order", description, priority, service_role,
            related_order_id=order.get("_id"),
            suggested_action="Check shipment status and contact the relevant party."
        ))
    return {"created": created, "message": f"Detection complete. Created {created} new exception(s)."}

def dashboard_summary(user=None):
    total_products = 0
    low_stock = 0
    for item in db.inventory.find({}, {"current_stock": 1, "minimum_stock_level": 1}):
        total_products += 1
        stock = item.get("current_stock")
        minimum = item.get("minimum_stock_level")
        if isinstance(stock, (int, float)) and isinstance(minimum, (int, float)) and stock < minimum:
            low_stock += 1

    active_query = {"status": {"$in": ["Open", "In Progress"]}}
    visibility = exception_visibility_query(user)
    can_see_orders = (
        user is None
        or roles.role_has_capability((user or {}).get("role_name"), "view_orders")
    )

    exceptions_by_type = {}
    for item in db.exceptions.find(visibility, {"exception_type": 1}):
        kind = item.get("exception_type") or "Uncategorized"
        exceptions_by_type[kind] = exceptions_by_type.get(kind, 0) + 1

    return {
        "total_products": total_products,
        "low_stock": low_stock,
        "total_orders": db.orders.count_documents({}) if can_see_orders else 0,
        "active_exceptions": db.exceptions.count_documents({**active_query, **visibility}),
        "delayed_orders": (
            db.exceptions.count_documents({**active_query, "exception_type": "Delayed Order"})
            if can_see_orders
            else 0
        ),
        "exceptions_by_type": exceptions_by_type,
    }


# Standard web routes
@app.route("/")
@login_required
def home():
    return dashboard()

@app.route("/dashboard")
@login_required
def dashboard():
    data = get_dashboard_data()
    user = current_user()
    return render_template(
        "dashboard.html",
        data=data,
        active_page='dashboard',
        last_refreshed=datetime.now().strftime(
            "%d %b %Y %I:%M %p"
        ),
        current_user_name=user["full_name"],
        current_user_role=user["role_name"])

@app.route("/exceptions/")
@app.route("/exceptions/<exception_type>")
@capability_required("view_exceptions")
def exceptions_page(exception_type=None):
    allowed_types = {
        "delayed_order",
        "low_inventory",
        "data_quality"
    }
    if exception_type and exception_type not in allowed_types:
        abort(404)
    
    return render_template(
        "exception/exception_dashboard.html",
        exception_type=exception_type,
        active_page="exceptions"
    )

# API Endpoints for exception dashboard
@app.route("/api/health")
@login_required
def api_health():
    try:
        ping()
        return jsonify({"ok": True, "database": os.getenv("MONGO_DB_NAME", "Schema")})
    except PyMongoError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500

@app.route("/api/summary")
@capability_required("view_exceptions")
def api_summary():
    try:
        return jsonify(json_safe(dashboard_summary(current_user())))
    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/orders")
@capability_required("view_orders")
def api_orders():
    try:
        return jsonify(get_records("orders"))
    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/exceptions")
@capability_required("view_exceptions")
def api_exceptions():
    try:
        return jsonify(get_records("exceptions", exception_visibility_query(current_user())))
    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/detect", methods=["POST"])
@capability_required("view_exceptions")
def api_detect():
    try:
        return jsonify(detect_exceptions())
    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    app.run(debug=True)

