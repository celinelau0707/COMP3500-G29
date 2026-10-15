from flask import Blueprint, jsonify, render_template, request
from app.orders.services import (
    ALLOWED_TRANSITIONS,
    ORDER_STATUSES,
    create_order,
    get_all_orders,
    get_order,
    get_order_summary,
    get_status_history,
    update_order,
    update_order_status,
)

orders_bp = Blueprint("orders", __name__, template_folder="templates")


@orders_bp.route("/manage", methods=["GET"])
def manage_orders():
    """The order management web page (HTML). The JSON API is below."""
    return render_template(
        "orders/manage.html",
        statuses=ORDER_STATUSES,
        transitions=ALLOWED_TRANSITIONS,
    )


@orders_bp.route("/", methods=["GET"])
def list_orders():
    """Return all orders. Optional filter: /orders/?status=Pending"""
    status = request.args.get("status")

    if status and status not in ORDER_STATUSES:
        return jsonify({
            "error": "Invalid order status.",
            "allowed_statuses": ORDER_STATUSES,
        }), 400

    return jsonify(get_all_orders(status)), 200


@orders_bp.route("/summary", methods=["GET"])
def order_summary():
    """Return order counts for the dashboard."""
    return jsonify(get_order_summary()), 200


@orders_bp.route("/<order_number>", methods=["GET"])
def order_detail(order_number):
    """Return one order."""
    order = get_order(order_number)
    if order is None:
        return jsonify({"error": "Order not found."}), 404

    return jsonify(order), 200


@orders_bp.route("/<order_number>/history", methods=["GET"])
def order_history(order_number):
    """Return the status history of one order."""
    if get_order(order_number) is None:
        return jsonify({"error": "Order not found."}), 404

    return jsonify(get_status_history(order_number)), 200


@orders_bp.route("/", methods=["POST"])
def add_order():
    """Create a new order."""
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
def change_order_status(order_number):
    """Update an order's status."""
    if get_order(order_number) is None:
        return jsonify({"error": "Order not found."}), 404

    data = request.get_json(silent=True) or {}
    new_status = data.get("status", "")

    if new_status not in ORDER_STATUSES:
        return jsonify({
            "error": "Invalid order status.",
            "allowed_statuses": ORDER_STATUSES,
        }), 400

    success, result = update_order_status(
        order_number, new_status, note=data.get("note", "")
    )

    if not success:
        return jsonify({"error": result}), 400

    return jsonify(result), 200
