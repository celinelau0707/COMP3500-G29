import math
from datetime import datetime, timedelta, timezone

# The four order statuses agreed by the group.
ORDER_STATUSES = [
    "Pending",
    "Departed",
    "Customs On Hold",
    "Complete",
]

# ASSUMPTION - confirm with the team (especially Venus, whose delayed-order
# rule depends on this). The project scope lists the four statuses but does
# not say which moves are allowed. To relax a rule, just edit this table.
ALLOWED_TRANSITIONS = {
    "Pending": ["Departed", "Customs On Hold"],
    "Departed": ["Customs On Hold", "Complete"],
    "Customs On Hold": ["Departed", "Complete"],
    "Complete": [],
}

# Same UTC timestamp format that Jasmine's seed script writes to MongoDB.
ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
DATE_FORMAT = "%Y-%m-%d"


def _now(delta_days=0):
    moment = datetime.now(timezone.utc) - timedelta(days=delta_days)
    return moment.strftime(ISO_FORMAT)


# ---------------------------------------------------------------- validation

def _clean_text(value):
    """Return a stripped string, or "" if the value is not a string."""
    return value.strip() if isinstance(value, str) else ""


def validate_date(value):
    """Check a date given as YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ.

    Returns (True, iso_string), or (True, None) when empty,
    or (False, error_message).
    """
    if value is None:
        return True, None
    if not isinstance(value, str):
        return False, "expected_delivery_date must be text, e.g. 2026-10-25."

    value = value.strip()
    if not value:
        return True, None

    for date_format in (DATE_FORMAT, ISO_FORMAT):
        try:
            parsed = datetime.strptime(value, date_format)
        except ValueError:
            continue
        return True, parsed.strftime(ISO_FORMAT)

    return False, "expected_delivery_date must be a valid date (YYYY-MM-DD)."


def validate_items(items):
    """Check and complete the embedded order items.

    The items list is optional (project scope: an order links to products
    "where necessary"), so None or [] is fine. The README only says
    "items[]", so the item fields follow Jasmine's seed script.

    Each item needs: sku, product_name, quantity, unit_price.
    inventory_item_id is optional for now (it will come from Adela's
    inventory module later). subtotal is calculated here.

    Returns (True, cleaned_items) or (False, error_message).
    """
    if items is None:
        return True, []
    if not isinstance(items, list):
        return False, "items must be a list."

    cleaned = []
    for position, item in enumerate(items, start=1):
        label = f"Item {position}"

        if not isinstance(item, dict):
            return False, f"{label} must be an object."

        sku = _clean_text(item.get("sku"))
        product_name = _clean_text(item.get("product_name"))
        quantity = item.get("quantity")
        unit_price = item.get("unit_price")

        if not sku:
            return False, f"{label}: sku is required."
        if not product_name:
            return False, f"{label}: product_name is required."
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            return False, f"{label}: quantity must be a positive whole number."
        if (
            isinstance(unit_price, bool)
            or not isinstance(unit_price, (int, float))
            or not math.isfinite(unit_price)
            or unit_price < 0
        ):
            return False, f"{label}: unit_price must be a number, 0 or more."

        unit_price = round(float(unit_price), 2)

        cleaned.append({
            "inventory_item_id": _clean_text(item.get("inventory_item_id")),
            "sku": sku,
            "product_name": product_name,
            "quantity": quantity,
            "unit_price": unit_price,
            "subtotal": round(quantity * unit_price, 2),
        })

    return True, cleaned


def _validate_email(value):
    """Optional field. Returns (True, cleaned_or_None) or (False, message)."""
    if value is None:
        return True, None
    email = _clean_text(value)
    if not email:
        return True, None
    if "@" not in email:
        return False, "customer_email is not a valid email address."
    return True, email


# --------------------------------------------------------------- sample data

def _build_sample_orders():
    """Temporary mock data (same shape as Schema v1), replaced by MongoDB later."""
    def make(number, name, status, due_in_days, age_days, sku, product, qty, price):
        ok, items = validate_items([{
            "sku": sku, "product_name": product,
            "quantity": qty, "unit_price": price,
        }])
        return {
            "order_number": number,
            "customer_name": name,
            "customer_email": None,
            "status": status,
            "created_by": "demo_user",
            "expected_delivery_date": _now(-due_in_days),
            "actual_delivery_date": None,
            "notes": None,
            "items": items,
            "created_at": _now(age_days),
            "updated_at": _now(age_days),
        }

    return [
        make("ORD-2026-0001", "Alice Wong", "Pending", 10, 0, "SKU0", "haircare - SKU0", 2, 69.81),
        make("ORD-2026-0002", "David Lee", "Departed", 13, 2, "SKU1", "skincare - SKU1", 1, 14.84),
        # The next two are overdue, so the exception demo has something to detect:
        make("ORD-2026-0003", "Mary Chan", "Customs On Hold", -2, 5, "SKU2", "haircare - SKU2", 4, 11.32),
        make("ORD-2026-0004", "Peter Ho", "Pending", -3, 10, "SKU3", "skincare - SKU3", 3, 61.16),
    ]


_orders = []          # Resets when the Python program restarts.
_status_events = []   # Mirrors Jasmine's order_status_events collection.


def _record_event(order_number, status, actor, note, event_time=None):
    _status_events.append({
        "order_number": order_number,
        "status": status,
        "event_time": event_time or _now(),
        "actor": actor,
        "note": note,
    })


def reset_sample_data():
    """Restore the mock data (also used by tests)."""
    _orders[:] = _build_sample_orders()
    _status_events[:] = []
    for order in _orders:
        _record_event(order["order_number"], "Pending", "demo_user",
                      "Order created", order["created_at"])
        if order["status"] != "Pending":
            _record_event(order["order_number"], order["status"], "demo_user",
                          "Sample data", order["updated_at"])


reset_sample_data()


# ------------------------------------------------------------------- queries

def get_all_orders(status=None):
    """Return all orders, newest first. Optionally filter by status."""
    orders = _orders
    if status:
        orders = [order for order in orders if order["status"] == status]

    return sorted(
        orders,
        key=lambda order: order["created_at"],
        reverse=True,
    )


def get_order(order_number):
    """Find an order using its order number."""
    for order in _orders:
        if order["order_number"] == order_number:
            return order

    return None


def get_status_history(order_number):
    """Return the status events of one order, oldest first."""
    return [e for e in _status_events if e["order_number"] == order_number]


def get_order_summary():
    """Counts for the dashboard (Teresa): total, active, and by status."""
    by_status = {status: 0 for status in ORDER_STATUSES}
    for order in _orders:
        if order["status"] in by_status:
            by_status[order["status"]] += 1

    active = sum(1 for order in _orders if order["status"] != "Complete")

    return {
        "total_orders": len(_orders),
        "active_orders": active,
        "by_status": by_status,
    }


# ------------------------------------------------------------------ changes

def create_order(
    order_number,
    customer_name,
    expected_delivery_date="",
    items=None,
    created_by="demo_user",
    customer_email=None,
    notes=None,
):
    """Create a new order with Pending status.

    created_by is "demo_user" until Celine's login module can supply
    the logged-in user.
    """
    order_number = _clean_text(order_number)
    customer_name = _clean_text(customer_name)

    if not order_number or not customer_name:
        return False, "Order number and customer name are required."

    if get_order(order_number) is not None:
        return False, "This order number already exists."

    ok, expected_delivery_date = validate_date(expected_delivery_date)
    if not ok:
        return False, expected_delivery_date

    ok, items = validate_items(items)
    if not ok:
        return False, items

    ok, customer_email = _validate_email(customer_email)
    if not ok:
        return False, customer_email

    now = _now()

    new_order = {
        "order_number": order_number,
        "customer_name": customer_name,
        "customer_email": customer_email,
        "status": "Pending",
        "created_by": created_by,
        "expected_delivery_date": expected_delivery_date,
        "actual_delivery_date": None,
        "notes": _clean_text(notes) or None,
        "items": items,
        "created_at": now,
        "updated_at": now,
    }

    _orders.append(new_order)
    _record_event(order_number, "Pending", created_by, "Order created", now)

    return True, new_order


def update_order(
    order_number,
    customer_name=None,
    expected_delivery_date=None,
    items=None,
    customer_email=None,
    notes=None,
):
    """Update order details. Only the fields you pass (not None) change.

    The order number and the status cannot be changed here; use
    update_order_status() for the status.
    """
    order = get_order(order_number)

    if order is None:
        return False, "Order not found."

    if all(v is None for v in (
        customer_name, expected_delivery_date, items, customer_email, notes
    )):
        return False, "Nothing to update."

    # Validate everything first so a bad field changes nothing.
    changes = {}

    if customer_name is not None:
        customer_name = _clean_text(customer_name)
        if not customer_name:
            return False, "Customer name cannot be empty."
        changes["customer_name"] = customer_name

    if expected_delivery_date is not None:
        ok, value = validate_date(expected_delivery_date)
        if not ok:
            return False, value
        changes["expected_delivery_date"] = value

    if items is not None:
        ok, value = validate_items(items)
        if not ok:
            return False, value
        changes["items"] = value

    if customer_email is not None:
        ok, value = _validate_email(customer_email)
        if not ok:
            return False, value
        changes["customer_email"] = value

    if notes is not None:
        changes["notes"] = _clean_text(notes) or None

    order.update(changes)
    order["updated_at"] = _now()

    return True, order


def update_order_status(order_number, new_status, actor="demo_user", note=""):
    """Update the status of an existing order and log the change."""
    order = get_order(order_number)

    if order is None:
        return False, "Order not found."

    if new_status not in ORDER_STATUSES:
        return False, "Invalid order status."

    current = order["status"]

    if new_status == current:
        return False, f"Order is already '{current}'."

    if new_status not in ALLOWED_TRANSITIONS.get(current, []):
        return False, f"Cannot change status from '{current}' to '{new_status}'."

    now = _now()
    order["status"] = new_status
    order["updated_at"] = now
    if new_status == "Complete":
        order["actual_delivery_date"] = now

    _record_event(order_number, new_status, actor, _clean_text(note) or None, now)

    return True, order