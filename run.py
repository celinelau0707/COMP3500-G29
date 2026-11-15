from datetime import datetime, timezone
from flask import Flask, render_template, abort, jsonify, request
from app.dashboard_mvp import get_dashboard_data
from app.inventory.routes import bp as inventory_bp  # blueprints
from app.orders import orders_bp, orders_pages_bp, init_mongo_storage
from bson import ObjectId
from pymongo.errors import PyMongoError
import os
import secrets
from dotenv import load_dotenv

from app.auth.decorators import current_user, login_required, capability_required
from app.auth.routes import bp as auth_bp
from app.users.routes import bp as users_bp
from app.db import db, ping, log_audit, get_user
from app import roles

load_dotenv()

app = Flask(__name__, 
            template_folder="app/templates",
            static_folder ="app/static")
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(24)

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


def to_object_id(value):
    """Return an ObjectId for value, or None when value is not a valid id."""
    try:
        return ObjectId(value)
    except Exception:
        return None


def find_exception_or_none(exception_id):
    """Look up one exception, accepting string or ObjectId `_id` values."""
    for candidate in (exception_id, to_object_id(exception_id)):
        if candidate is None:
            continue
        exception = db.exceptions.find_one({"_id": candidate})
        if exception is not None:
            return exception
    return None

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

    # FR-EM-12: close a low-inventory exception once stock is restored.
    for item in db.inventory.find():
        stock = item.get("current_stock")
        minimum = item.get("minimum_stock_level")
        if (
            isinstance(stock, (int, float))
            and isinstance(minimum, (int, float))
            and stock >= minimum
        ):
            db.exceptions.update_many(
                {
                    "exception_type": "Low Inventory",
                    "related_inventory_item_id": item.get("_id"),
                    "status": {"$in": ["Open", "In Progress"]},
                },
                {"$set": {"status": "Resolved", "updated_at": now_utc()}},
            )

    for item in db.inventory.find():
        stock = item.get("current_stock")
        minimum = item.get("minimum_stock_level")
        product = item.get("product_name") or item.get("sku") or str(item.get("_id"))

        # FR-EM-03: incorrect stock quantities are a data-quality problem.
        if not isinstance(stock, (int, float)) or (
            isinstance(stock, (int, float)) and stock < 0
        ):
            created += int(create_exception(
                "Data Quality",
                f"Inventory item {product} has an invalid stock quantity.",
                "High",
                inventory_role,
                related_inventory_item_id=item.get("_id"),
                suggested_action="Verify the physical stock and correct the record.",
            ))
            continue

        if not isinstance(minimum, (int, float)):
            continue
        if stock >= minimum:
            continue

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

    # FR-EM-03: data-quality checks on order records.
    valid_statuses = {"pending", "departed", "customs on hold", "complete"}
    for order in db.orders.find():
        order_ref = order.get("order_number") or str(order.get("_id"))
        items = order.get("items")
        customer_name = order.get("customer_name")
        status_raw = order.get("status")
        status = str(status_raw or "").strip().lower()
        expected_raw = order.get("expected_delivery_date")
        expected = parse_date(expected_raw)

        if not customer_name:
            created += int(create_exception(
                "Data Quality",
                f"Order {order_ref} is missing the customer name.",
                "High",
                service_role,
                related_order_id=order.get("_id"),
                suggested_action="Confirm the customer information and update the order.",
            ))

        if expected_raw and expected is None:
            created += int(create_exception(
                "Data Quality",
                f"Order {order_ref} has an invalid expected delivery date.",
                "High",
                service_role,
                related_order_id=order.get("_id"),
                suggested_action="Correct the expected delivery date.",
            ))

        if status and status not in valid_statuses:
            created += int(create_exception(
                "Data Quality",
                f"Order {order_ref} has an invalid status '{status_raw}'.",
                "High",
                service_role,
                related_order_id=order.get("_id"),
                suggested_action="Correct the order status.",
            ))

        if not isinstance(items, list) or not items:
            created += int(create_exception(
                "Data Quality",
                f"Order {order_ref} has no order items.",
                "High",
                service_role,
                related_order_id=order.get("_id"),
                suggested_action="Review the order and add valid items if appropriate.",
            ))
            continue

        for index, line in enumerate(items, start=1):
            if not isinstance(line, dict):
                created += int(create_exception(
                    "Data Quality",
                    f"Order {order_ref}, item {index} is not a valid order item.",
                    "High",
                    service_role,
                    related_order_id=order.get("_id"),
                    suggested_action="Correct or remove the invalid order item.",
                ))
                continue

            quantity = line.get("quantity")
            unit_price = line.get("unit_price")
            subtotal = line.get("subtotal")

            if (
                isinstance(quantity, bool)
                or not isinstance(quantity, (int, float))
                or quantity <= 0
            ):
                created += int(create_exception(
                    "Data Quality",
                    f"Order {order_ref}, item {index} has an invalid quantity.",
                    "High",
                    service_role,
                    related_order_id=order.get("_id"),
                    suggested_action="Correct the quantity to a positive number.",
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
                        f"Order {order_ref}, item {index} has a subtotal mismatch "
                        f"(expected {quantity * unit_price:.2f}, found {subtotal:.2f})."
                    ),
                    "Medium",
                    service_role,
                    related_order_id=order.get("_id"),
                    suggested_action="Verify the quantity, unit price, and subtotal.",
                ))

    # FR-EM-03: duplicate-order check using customer, delivery date, and items.
    seen = {}
    for order in db.orders.find():
        items = order.get("items") or []
        signature = (
            order.get("customer_name"),
            order.get("expected_delivery_date"),
            tuple(
                sorted(
                    (str(line.get("sku")), line.get("quantity"))
                    for line in items
                    if isinstance(line, dict)
                )
            ),
        )
        if not signature[0] or not signature[2]:
            continue
        if signature in seen:
            created += int(create_exception(
                "Data Quality",
                f"Order {order.get('order_number') or order.get('_id')} appears to duplicate an existing order.",
                "Critical",
                service_role,
                related_order_id=order.get("_id"),
                suggested_action="Confirm and remove or merge the duplicate order.",
            ))
        else:
            seen[signature] = order.get("_id")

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
@capability_required("view_dashboard")
def home():
    return dashboard()

@app.route("/dashboard")
@capability_required("view_dashboard")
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


@app.route("/api/users")
@capability_required("view_exceptions")
def api_users():
    """Minimal, active-user list used by the exception desk for assignment."""
    try:
        users = [
            {
                "_id": user.get("_id"),
                "username": user.get("username"),
                "full_name": user.get("full_name"),
                "role_id": user.get("role_id"),
            }
            for user in get_records("users", {"is_active": True})
        ]
        return jsonify(users)
    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/roles")
@capability_required("view_exceptions")
def api_roles():
    """Role-id to display-name lookup used by the exception desk."""
    try:
        roles_list = [
            {
                "_id": role.get("_id"),
                "role_name": role.get("role_name") or role.get("name") or role.get("role"),
            }
            for role in get_records("roles")
        ]
        return jsonify(roles_list)
    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/exceptions/<exception_id>/assign", methods=["PATCH"])
@capability_required("assign_exceptions")
def api_assign_exception(exception_id):
    """Assign an exception to a specific user (FR-EM-07)."""
    try:
        exception = find_exception_or_none(exception_id)
        if exception is None:
            return jsonify({"error": "Exception not found."}), 404

        data = request.get_json(silent=True) or {}
        user = get_user(data.get("user_id"))
        if user is None:
            return jsonify({"error": "A valid user_id is required."}), 400

        db.exceptions.update_one(
            {"_id": exception["_id"]},
            {
                "$set": {
                    "responsible_user_id": user["_id"],
                    "updated_at": now_utc(),
                }
            },
        )
        actor = current_user()
        log_audit(
            "exception_assigned",
            actor_user_id=actor.get("_id"),
            actor_name=actor.get("full_name"),
            details={
                "exception_id": str(exception["_id"]),
                "assigned_user_id": str(user["_id"]),
            },
        )
        return jsonify({"ok": True})
    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/exceptions/<exception_id>/follow-up", methods=["PATCH"])
@capability_required("view_exceptions")
def api_follow_up_exception(exception_id):
    """Record a follow-up note and update the exception status (FR-EM-08)."""
    try:
        exception = find_exception_or_none(exception_id)
        if exception is None:
            return jsonify({"error": "Exception not found."}), 404

        data = request.get_json(silent=True) or {}
        note = (data.get("note") or "").strip()
        status = (data.get("status") or "").strip()

        if not note:
            return jsonify({"error": "A follow-up note is required."}), 400
        if status not in ("Open", "In Progress", "Resolved"):
            return jsonify({"error": "Status must be Open, In Progress, or Resolved."}), 400

        actor = current_user()
        follow_up = {
            "note": note,
            "user_id": actor.get("_id"),
            "user_name": actor.get("full_name") or actor.get("username"),
            "created_at": now_utc(),
        }

        db.exceptions.update_one(
            {"_id": exception["_id"]},
            {
                "$set": {"status": status, "updated_at": now_utc()},
                "$push": {"follow_ups": follow_up},
            },
        )
        log_audit(
            "exception_follow_up",
            actor_user_id=actor.get("_id"),
            actor_name=actor.get("full_name"),
            details={"exception_id": str(exception["_id"]), "status": status},
        )
        return jsonify({"ok": True})
    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500

@app.route("/api/detect", methods=["POST"])
@capability_required("view_exceptions")
def api_detect():
    try:
        result = detect_exceptions()
        actor = current_user()
        log_audit(
            "exceptions_detected",
            actor_user_id=actor.get("_id"),
            actor_name=actor.get("full_name"),
            details={"created": result.get("created")},
        )
        return jsonify(result)
    except PyMongoError as exc:
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    app.run(debug=True)

