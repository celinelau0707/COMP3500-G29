from flask import Blueprint, jsonify, render_template, request
from ..auth.decorators import capability_required
from app.orders.repository import StorageError
from app.orders.services import (
    ALLOWED_TRANSITIONS,
    ORDER_STATUSES,
    create_order,
    get_all_orders,
    get_order,
    get_order_summary,
    update_order,
    update_order_status,
)

# The JSON API. Register it at /api/orders (the agreed interface):
#     app.register_blueprint(orders_bp, url_prefix="/api/orders")
orders_bp = Blueprint("orders", __name__)

# The web page. Register it at /orders:
#     app.register_blueprint(orders_pages_bp, url_prefix="/orders")
orders_pages_bp = Blueprint("orders_pages", __name__, template_folder="templates")


@orders_bp.errorhandler(StorageError)
def storage_unavailable(error):
    """The database could not be reached."""
    return jsonify({"error": str(error) or "Storage unavailable."}), 503


# ------------------------------------------------------------------ the page

@orders_pages_bp.route("/", methods=["GET"])
@orders_pages_bp.route("/manage", methods=["GET"])
@capability_required("view_orders")
def manage_orders():
    """The order management web page. It talks to the JSON API below."""
    return render_template(
        "orders/manage.html",
        statuses=ORDER_STATUSES,
        transitions=ALLOWED_TRANSITIONS,
        active_page='orders'  # for sidebar highlight
    )


# ------------------------------------------------------------------- the API

@orders_bp.route("/", methods=["GET"], strict_slashes=False)
@capability_required("view_orders")
def list_orders():
    """View orders. Optional filter: GET /api/orders?status=Pending"""
    status = request.args.get("status")

    if status and status not in ORDER_STATUSES:
        return jsonify({
            "error": "Invalid order status.",
            "allowed_statuses": ORDER_STATUSES,
        }), 400

    return jsonify(get_all_orders(status)), 200


@orders_bp.route("/summary", methods=["GET"])
@capability_required("view_orders")
def order_summary():
    """Order counts for the dashboard."""
    return jsonify(get_order_summary()), 200


@orders_bp.route("/<order_number>", methods=["GET"])
@capability_required("view_orders")
def order_detail(order_number):
    """Return one order."""
    order = get_order(order_number)
    if order is None:
        return jsonify({"error": "Order not found."}), 404

    return jsonify(order), 200


@orders_bp.route("/", methods=["POST"], strict_slashes=False)
@capability_required("view_orders")
def add_order():
    """Create an order. Input: customer_name, items[] (order_number optional)."""
    data = request.get_json(silent=True) or {}

    success, result = create_order(
        data.get("order_number", ""),
        data.get("customer_name", ""),
        data.get("expected_delivery_date", ""),
        data.get("items"),
        customer_email=data.get("customer_email"),
        notes=data.get("notes"),
    )

    if not success:
        return jsonify({"error": result}), 400

    return jsonify(result), 201


@orders_bp.route("/<order_number>", methods=["PATCH"])
@capability_required("view_orders")
def edit_order(order_number):
    """Update order details (name, email, delivery date, notes, items)."""
    if get_order(order_number) is None:
        return jsonify({"error": "Order not found."}), 404

    data = request.get_json(silent=True) or {}

    success, result = update_order(
        order_number,
        customer_name=data.get("customer_name"),
        expected_delivery_date=data.get("expected_delivery_date"),
        items=data.get("items"),
        customer_email=data.get("customer_email"),
        notes=data.get("notes"),
    )

    if not success:
        return jsonify({"error": result}), 400

    return jsonify(result), 200


@orders_bp.route("/<order_number>/status", methods=["PATCH"])
@capability_required("view_orders")
def change_order_status(order_number):
    """Update order status. Input: status.

    The agreed interface also lists actor and note. They are accepted but not
    stored: the order_status_events collection is out of scope for now.
    """
    if get_order(order_number) is None:
        return jsonify({"error": "Order not found."}), 404

    data = request.get_json(silent=True) or {}
    new_status = data.get("status", "")

    if new_status not in ORDER_STATUSES:
        return jsonify({
            "error": "Invalid order status.",
            "allowed_statuses": ORDER_STATUSES,
        }), 400

    success, result = update_order_status(order_number, new_status)

    if not success:
        return jsonify({"error": result}), 400

    return jsonify(result), 200
