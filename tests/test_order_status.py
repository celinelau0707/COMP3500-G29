import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.orders.services import (
    create_order,
    get_order,
    reset_sample_data,
    update_order_status,
)


def _create_pending_order(order_number="TEST-001"):
    ok, order = create_order(
        order_number,
        "Test Customer",
        items=[{
            "sku": "SKU-TEST",
            "product_name": "Test Product",
            "quantity": 1,
            "unit_price": 10,
        }],
    )
    assert ok is True
    return order


def test_new_order_starts_pending():
    reset_sample_data()
    order = _create_pending_order()
    assert order["status"] == "Pending"


def test_allowed_transition_path_to_complete():
    reset_sample_data()
    _create_pending_order()

    ok, order = update_order_status("TEST-001", "Departed")
    assert ok is True
    assert order["status"] == "Departed"

    ok, order = update_order_status("TEST-001", "Customs On Hold")
    assert ok is True
    assert order["status"] == "Customs On Hold"

    ok, order = update_order_status("TEST-001", "Complete")
    assert ok is True
    assert order["status"] == "Complete"
    assert order.get("actual_delivery_date")


def test_invalid_transition_is_rejected():
    reset_sample_data()
    _create_pending_order("TEST-002")

    ok, _ = update_order_status("TEST-002", "Complete")
    assert ok is False
    assert get_order("TEST-002")["status"] == "Pending"


def test_duplicate_order_number_is_rejected():
    reset_sample_data()
    _create_pending_order("TEST-003")

    ok, _ = create_order(
        "TEST-003",
        "Another Customer",
        items=[{
            "sku": "SKU-TEST",
            "product_name": "Test Product",
            "quantity": 2,
            "unit_price": 5,
        }],
    )
    assert ok is False
