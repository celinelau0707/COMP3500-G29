import pytest
from flask import Flask

from app.orders import services
from app.orders.routes import orders_bp

ITEM = {"sku": "SKU9", "product_name": "Test product", "quantity": 3, "unit_price": 10}


@pytest.fixture(autouse=True)
def fresh_data():
    """Every test starts from the same mock data."""
    services.reset_sample_data()


@pytest.fixture
def client():
    app = Flask(__name__)
    app.register_blueprint(orders_bp, url_prefix="/orders")
    return app.test_client()


# ---------------------------------------------------------- create (services)

def test_create_order_matches_schema_v1():
    ok, order = services.create_order("ORD-T1", "Test Customer", "2026-11-01", [ITEM])
    assert ok
    assert order["status"] == "Pending"
    assert order["expected_delivery_date"] == "2026-11-01T00:00:00Z"
    assert order["actual_delivery_date"] is None
    assert order["items"][0]["subtotal"] == 30.0
    assert order["items"][0]["unit_price"] == 10.0
    # The README's key fields for the orders collection:
    for field in ("order_number", "customer_name", "status", "created_by",
                  "expected_delivery_date", "items", "created_at", "updated_at"):
        assert field in order


def test_create_order_without_date_is_allowed():
    ok, order = services.create_order("ORD-T2", "A", "", [ITEM])
    assert ok
    assert order["expected_delivery_date"] is None


def test_create_order_without_items_is_allowed():
    ok, order = services.create_order("ORD-T8", "A", "", None)
    assert ok
    assert order["items"] == []
    assert services.create_order("ORD-T9", "A", "", [])[0]


def test_create_order_missing_fields():
    assert services.create_order("", "Someone", "", [ITEM])[0] is False
    assert services.create_order("ORD-T3", "   ", "", [ITEM])[0] is False
    assert services.create_order(None, 123, "", [ITEM])[0] is False


def test_create_order_duplicate_number():
    ok, message = services.create_order("ORD-2026-0001", "Someone", "", [ITEM])
    assert not ok
    assert "already exists" in message


def test_create_order_invalid_date():
    assert services.create_order("ORD-T4", "A", "2026-13-45", [ITEM])[0] is False
    assert services.create_order("ORD-T4", "A", "25/10/2026", [ITEM])[0] is False
    assert services.get_order("ORD-T4") is None


def test_create_order_invalid_email():
    assert services.create_order("ORD-T5", "A", "", [ITEM], customer_email="nope")[0] is False
    assert services.create_order("ORD-T5", "A", "", [ITEM], customer_email="a@b.com")[0]


@pytest.mark.parametrize("bad_items", [
    "not a list",
    ["not an object"],
    [{**ITEM, "sku": ""}],
    [{**ITEM, "product_name": ""}],
    [{**ITEM, "quantity": 0}],
    [{**ITEM, "quantity": -2}],
    [{**ITEM, "quantity": 1.5}],
    [{**ITEM, "quantity": True}],
    [{**ITEM, "unit_price": -1}],
    [{**ITEM, "unit_price": "10"}],
    [{**ITEM, "unit_price": float("nan")}],
])
def test_create_order_invalid_items(bad_items):
    assert services.create_order("ORD-T6", "A", "", bad_items)[0] is False


# ---------------------------------------------------------- update (services)

def test_update_order_details():
    ok, order = services.update_order("ORD-2026-0001", customer_name="New Name", notes="Fragile")
    assert ok
    assert order["customer_name"] == "New Name"
    assert order["notes"] == "Fragile"
    assert order["order_number"] == "ORD-2026-0001"


def test_update_order_items_recalculates_subtotal():
    ok, order = services.update_order("ORD-2026-0001", items=[{**ITEM, "quantity": 2}])
    assert ok
    assert order["items"][0]["subtotal"] == 20.0


def test_update_order_can_clear_items():
    ok, order = services.update_order("ORD-2026-0001", items=[])
    assert ok
    assert order["items"] == []


def test_update_order_bad_field_changes_nothing():
    ok, _ = services.update_order(
        "ORD-2026-0001", customer_name="Changed", expected_delivery_date="bad"
    )
    assert not ok
    assert services.get_order("ORD-2026-0001")["customer_name"] == "Alice Wong"


def test_update_order_nothing_or_missing():
    assert services.update_order("ORD-2026-0001")[0] is False
    assert services.update_order("NOPE", customer_name="x")[0] is False


# ------------------------------------------------------- status (services)

def test_valid_status_transitions():
    number = "ORD-2026-0001"
    assert services.update_order_status(number, "Departed")[0]
    assert services.update_order_status(number, "Customs On Hold")[0]
    ok, order = services.update_order_status(number, "Complete")
    assert ok
    assert order["actual_delivery_date"] is not None


def test_invalid_status_value():
    ok, message = services.update_order_status("ORD-2026-0001", "Shipped")
    assert not ok
    assert message == "Invalid order status."


def test_invalid_transitions():
    # Pending cannot jump straight to Complete.
    assert services.update_order_status("ORD-2026-0001", "Complete")[0] is False
    # Same status again.
    assert services.update_order_status("ORD-2026-0001", "Pending")[0] is False
    # Complete is final.
    services.update_order_status("ORD-2026-0002", "Complete")
    assert services.update_order_status("ORD-2026-0002", "Departed")[0] is False


def test_status_change_unknown_order():
    assert services.update_order_status("NOPE", "Departed") == (False, "Order not found.")


def test_status_history_is_recorded():
    services.update_order_status("ORD-2026-0001", "Departed", actor="cs_staff", note="Left depot")
    history = services.get_status_history("ORD-2026-0001")
    assert [e["status"] for e in history] == ["Pending", "Departed"]
    assert history[-1]["actor"] == "cs_staff"
    assert history[-1]["note"] == "Left depot"

    # A rejected change must not be logged.
    services.update_order_status("ORD-2026-0001", "Pending")
    assert len(services.get_status_history("ORD-2026-0001")) == 2


def test_new_order_gets_first_history_event():
    services.create_order("ORD-T7", "A", "", [ITEM])
    assert [e["status"] for e in services.get_status_history("ORD-T7")] == ["Pending"]


# ------------------------------------------------------ summary and filtering

def test_summary_counts():
    summary = services.get_order_summary()
    assert summary["total_orders"] == 4
    assert summary["active_orders"] == 4
    assert summary["by_status"]["Pending"] == 2
    assert summary["by_status"]["Customs On Hold"] == 1

    services.update_order_status("ORD-2026-0002", "Complete")
    assert services.get_order_summary()["active_orders"] == 3


def test_filter_by_status():
    pending = services.get_all_orders("Pending")
    assert {o["order_number"] for o in pending} == {"ORD-2026-0001", "ORD-2026-0004"}


# ------------------------------------------------------------------- the API

NEW_ORDER = {
    "order_number": "ORD-API-1",
    "customer_name": "API Customer",
    "expected_delivery_date": "2026-11-05",
    "items": [ITEM],
}


def test_api_list_and_filter(client):
    assert len(client.get("/orders/").get_json()) == 4
    assert len(client.get("/orders/?status=Pending").get_json()) == 2
    assert client.get("/orders/?status=Bogus").status_code == 400


def test_api_detail(client):
    assert client.get("/orders/ORD-2026-0001").status_code == 200
    assert client.get("/orders/NOPE").status_code == 404


def test_api_create(client):
    good = client.post("/orders/", json=NEW_ORDER)
    assert good.status_code == 201
    assert good.get_json()["status"] == "Pending"

    assert client.post("/orders/", json={}).status_code == 400
    assert client.post("/orders/", data="not json").status_code == 400
    assert client.post("/orders/", json=NEW_ORDER).status_code == 400  # duplicate
    assert client.post("/orders/", json={**NEW_ORDER, "order_number": "X", "items": "bad"}).status_code == 400
    assert client.post("/orders/", json={"order_number": "Y", "customer_name": "No items"}).status_code == 201


def test_api_edit(client):
    ok = client.patch("/orders/ORD-2026-0001", json={"customer_name": "Edited"})
    assert ok.status_code == 200
    assert ok.get_json()["customer_name"] == "Edited"

    assert client.patch("/orders/ORD-2026-0001", json={}).status_code == 400
    assert client.patch("/orders/NOPE", json={"customer_name": "x"}).status_code == 404


def test_api_status_and_history(client):
    url = "/orders/ORD-2026-0001/status"
    assert client.patch(url, json={"status": "Departed", "note": "On the way"}).status_code == 200
    assert client.patch(url, json={"status": "Bogus"}).status_code == 400
    assert client.patch(url, json={"status": "Pending"}).status_code == 400
    assert client.patch("/orders/NOPE/status", json={"status": "Departed"}).status_code == 404

    history = client.get("/orders/ORD-2026-0001/history").get_json()
    assert [e["status"] for e in history] == ["Pending", "Departed"]
    assert client.get("/orders/NOPE/history").status_code == 404


def test_api_summary(client):
    data = client.get("/orders/summary").get_json()
    assert data["total_orders"] == 4