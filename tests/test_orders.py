import copy
import re
from datetime import datetime, timezone

import pytest
from flask import Flask

from app.orders import services
from app.orders.repository import (
    DuplicateKeyError,
    DuplicateOrderError,
    InMemoryInventoryLookup,
    InMemoryOrderRepository,
    MongoInventoryLookup,
    MongoOrderRepository,
    PyMongoError,
    StorageError,
    get_repository,
    set_inventory_lookup,
    set_repository,
)
from app.orders.routes import orders_bp, orders_pages_bp

ITEM = {"sku": "SKU9", "product_name": "Test product", "quantity": 3, "unit_price": 10}
YEAR = datetime.now(timezone.utc).year


@pytest.fixture(autouse=True)
def fresh_data():
    """Every test starts from the same mock data and leaves nothing behind."""
    services.reset_sample_data()
    yield
    services.reset_sample_data()


@pytest.fixture
def client():
    app = Flask(__name__)
    app.register_blueprint(orders_bp, url_prefix="/api/orders")
    app.register_blueprint(orders_pages_bp, url_prefix="/orders")
    return app.test_client()


# ---------------------------------------------------------- create (services)

def test_create_order_matches_schema_v1():
    ok, order = services.create_order("ORD-T1", "Test Customer", "2026-11-01", [ITEM])
    assert ok
    assert re.fullmatch(r"[0-9a-f]{24}", order["_id"])
    assert order["status"] == "Pending"
    assert order["expected_delivery_date"] == "2026-11-01T00:00:00Z"
    assert order["actual_delivery_date"] is None
    assert order["items"][0]["subtotal"] == 30.0
    assert order["items"][0]["unit_price"] == 10.0
    # The README's key fields for the orders collection:
    for field in ("order_number", "customer_name", "status", "created_by",
                  "expected_delivery_date", "items", "created_at", "updated_at"):
        assert field in order


def test_order_number_is_generated_when_blank():
    ok, first = services.create_order("", "A", "", [ITEM])
    ok2, second = services.create_order(None, "B", "", [ITEM])
    assert ok and ok2
    assert first["order_number"] == f"ORD-{YEAR}-0005"   # 4 sample orders exist
    assert second["order_number"] == f"ORD-{YEAR}-0006"


def test_explicit_order_number_still_works():
    ok, order = services.create_order("ORD-T10", "A", "", [ITEM])
    assert ok and order["order_number"] == "ORD-T10"


def test_create_order_without_date_is_allowed():
    ok, order = services.create_order("ORD-T2", "A", "", [ITEM])
    assert ok
    assert order["expected_delivery_date"] is None


def test_create_order_without_items_is_allowed():
    ok, order = services.create_order("ORD-T8", "A", "", None)
    assert ok
    assert order["items"] == []
    assert services.create_order("ORD-T9", "A", "", [])[0]


def test_create_order_needs_customer_name():
    assert services.create_order("ORD-T3", "   ", "", [ITEM])[0] is False
    assert services.create_order("", None, "", [ITEM])[0] is False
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
    assert services.get_order("ORD-2026-0001")["customer_name"] == "New Name"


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






# ------------------------------------------------------ summary and filtering

def test_summary_matches_dashboard_format():
    summary = services.get_order_summary()
    assert summary["total_orders"] == 4
    assert summary["total_active_orders"] == 4
    assert summary["orders_by_status"]["Pending"] == 2
    assert summary["orders_by_status"]["Customs On Hold"] == 1
    assert set(summary["orders_by_status"]) == set(services.ORDER_STATUSES)

    services.update_order_status("ORD-2026-0002", "Departed")
    services.update_order_status("ORD-2026-0002", "Complete")
    assert services.get_order_summary()["total_active_orders"] == 3


def test_filter_by_status():
    pending = services.get_all_orders("Pending")
    assert {o["order_number"] for o in pending} == {"ORD-2026-0001", "ORD-2026-0004"}


# --------------------------------------------------- storage (the DB "seam")

def test_sample_orders_have_schema_ids():
    for order in services.get_all_orders():
        assert re.fullmatch(r"[0-9a-f]{24}", order["_id"])


def test_services_use_whatever_repository_is_set():
    set_repository(InMemoryOrderRepository())      # empty storage
    assert services.get_all_orders() == []
    ok, order = services.create_order("", "Fresh", "", [ITEM])
    assert ok and order["order_number"] == f"ORD-{YEAR}-0001"
    assert get_repository().get_order(order["order_number"]) is order


# ------------------------------------------------------------------- the API

NEW_ORDER = {
    "customer_name": "API Customer",
    "items": [ITEM],
}


def test_api_list_and_filter(client):
    assert len(client.get("/api/orders/").get_json()) == 4
    assert len(client.get("/api/orders?status=Pending").get_json()) == 2
    assert client.get("/api/orders?status=Bogus").status_code == 400


def test_api_works_without_trailing_slash(client):
    assert client.get("/api/orders").status_code == 200
    assert client.post("/api/orders", json=NEW_ORDER).status_code == 201


def test_api_detail(client):
    assert client.get("/api/orders/ORD-2026-0001").status_code == 200
    assert client.get("/api/orders/NOPE").status_code == 404


def test_api_create_with_agreed_input(client):
    """Interface: POST /api/orders with customer_name and items[] only."""
    good = client.post("/api/orders", json=NEW_ORDER)
    assert good.status_code == 201
    body = good.get_json()
    assert body["status"] == "Pending"
    assert body["order_number"].startswith(f"ORD-{YEAR}-")
    assert client.get(f"/api/orders/{body['order_number']}").status_code == 200


def test_api_create_errors(client):
    assert client.post("/api/orders", json={}).status_code == 400
    assert client.post("/api/orders", data="not json").status_code == 400
    assert client.post("/api/orders", json={**NEW_ORDER, "items": "bad"}).status_code == 400
    assert client.post("/api/orders", json={
        **NEW_ORDER, "order_number": "ORD-2026-0001"
    }).status_code == 400  # duplicate
    assert client.post("/api/orders", json={"customer_name": "No items"}).status_code == 201


def test_api_edit(client):
    ok = client.patch("/api/orders/ORD-2026-0001", json={"customer_name": "Edited"})
    assert ok.status_code == 200
    assert ok.get_json()["customer_name"] == "Edited"

    assert client.patch("/api/orders/ORD-2026-0001", json={}).status_code == 400
    assert client.patch("/api/orders/NOPE", json={"customer_name": "x"}).status_code == 404


def test_api_status(client):
    """Interface: PATCH /api/orders/{order_number}/status (actor and note are accepted)."""
    url = "/api/orders/ORD-2026-0001/status"
    ok = client.patch(url, json={"status": "Departed", "actor": "alice", "note": "On the way"})
    assert ok.status_code == 200
    assert ok.get_json()["status"] == "Departed"
    assert client.patch(url, json={"status": "Bogus"}).status_code == 400
    assert client.patch(url, json={"status": "Pending"}).status_code == 400
    assert client.patch("/api/orders/NOPE/status", json={"status": "Departed"}).status_code == 404

    assert client.get("/api/orders/ORD-2026-0001/history").status_code == 404


def test_api_summary(client):
    data = client.get("/api/orders/summary").get_json()
    assert data["total_orders"] == 4
    assert data["total_active_orders"] == 4
    assert "Customs On Hold" in data["orders_by_status"]


# ------------------------------------------------------------------ the page

@pytest.mark.parametrize("url", ["/orders/", "/orders/manage"])
def test_manage_page_renders(client, url):
    response = client.get(url)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Order Management" in html
    assert "Customs On Hold" in html               # statuses are passed to the page
    assert 'const API = "/api/orders/";' in html   # JS calls the JSON API


# ====================================================================
# Database side: Mongo repository, inventory link, error handling.
# These use a small fake of a PyMongo collection, so they run without
# MongoDB. They check our own logic (date conversion, numbering, linking);
# they do not replace one real test against the Atlas database.
# ====================================================================

class FakeResult:
    def __init__(self, matched):
        self.matched_count = matched


class FakeCollection:
    """Just enough of a PyMongo collection for the repository code."""

    def __init__(self, docs=None):
        self.docs = [copy.deepcopy(d) for d in (docs or [])]

    def _matches(self, doc, query):
        for key, wanted in query.items():
            if isinstance(wanted, dict) and "$regex" in wanted:
                if not re.search(wanted["$regex"], str(doc.get(key, ""))):
                    return False
            elif doc.get(key) != wanted:
                return False
        return True

    def find(self, query=None, projection=None):
        return [copy.deepcopy(d) for d in self.docs if self._matches(d, query or {})]

    def find_one(self, query):
        found = self.find(query)
        return found[0] if found else None

    def insert_one(self, doc):
        if any(d["order_number"] == doc.get("order_number") for d in self.docs):
            raise DuplicateKeyError("duplicate order_number")
        self.docs.append(copy.deepcopy(doc))

    def update_one(self, query, update):
        for doc in self.docs:
            if self._matches(doc, query):
                doc.update(copy.deepcopy(update["$set"]))
                return FakeResult(1)
        return FakeResult(0)


class BrokenCollection:
    def find(self, *args, **kwargs):
        raise PyMongoError("network down")

    find_one = insert_one = update_one = find


def seed_like_doc(number, status="Pending"):
    """A document shaped like the ones Jasmine's Schema.R seed script inserts."""
    when = datetime(2026, 10, 8, 12, 30, 0)          # PyMongo returns naive UTC
    return {
        "_id": "65f1a2b3c4d5e6f7a8b9c0d3", "order_number": number,
        "customer_name": "Customer 1", "customer_email": "cust1@example.com",
        "status": status, "created_by": "65f1a2b3c4d5e6f7a8b9c0d2",
        "items": [{"inventory_item_id": "65f1a2b3c4d5e6f7a8b9c0d1", "sku": "SKU001",
                   "product_name": "Laptop - SKU001", "quantity": 2,
                   "unit_price": 5000.0, "subtotal": 10000.0}],
        "expected_delivery_date": when, "actual_delivery_date": None, "notes": "",
        "created_at": when, "updated_at": when,
    }


def use_mongo(docs=None):
    collection = FakeCollection(docs)
    set_repository(MongoOrderRepository(collection))
    return collection


# --------------------------------------------------------- order repository

def test_dates_are_stored_as_datetimes_and_returned_as_iso_strings():
    collection = use_mongo()
    ok, order = services.create_order("", "Alice", "2026-11-01", [ITEM])
    assert ok
    stored = collection.docs[0]
    for field in ("created_at", "updated_at", "expected_delivery_date"):
        assert isinstance(stored[field], datetime)       # BSON Date in the database
    assert stored["actual_delivery_date"] is None
    assert services.get_order(order["order_number"])["expected_delivery_date"] == "2026-11-01T00:00:00Z"


def test_reads_documents_like_the_seed_script():
    use_mongo([seed_like_doc(f"ORD-{YEAR}-0001"), seed_like_doc(f"ORD-{YEAR}-0002", "Departed")])
    order = services.get_order(f"ORD-{YEAR}-0001")
    assert order["created_at"] == "2026-10-08T12:30:00Z"
    assert order["expected_delivery_date"] == "2026-10-08T12:30:00Z"
    assert order["actual_delivery_date"] is None
    assert len(services.get_all_orders()) == 2
    assert [o["order_number"] for o in services.get_all_orders("Departed")] == [f"ORD-{YEAR}-0002"]


def test_summary_works_on_database_data():
    use_mongo([seed_like_doc(f"ORD-{YEAR}-0001"), seed_like_doc(f"ORD-{YEAR}-0002", "Complete")])
    summary = services.get_order_summary()
    assert summary["total_orders"] == 2
    assert summary["total_active_orders"] == 1
    assert summary["orders_by_status"]["Complete"] == 1


def test_update_and_status_change_are_saved():
    collection = use_mongo([seed_like_doc(f"ORD-{YEAR}-0001")])
    number = f"ORD-{YEAR}-0001"
    ok, order = services.update_order(number, customer_name="Renamed", expected_delivery_date="2026-12-24")
    assert ok and order["customer_name"] == "Renamed"
    assert order["expected_delivery_date"] == "2026-12-24T00:00:00Z"

    assert services.update_order_status(number, "Departed")[0]
    ok, order = services.update_order_status(number, "Complete")
    assert ok and order["status"] == "Complete"
    assert collection.docs[0]["status"] == "Complete"
    assert isinstance(collection.docs[0]["actual_delivery_date"], datetime)


def test_unknown_order_in_database():
    use_mongo()
    assert services.get_order("NOPE") is None
    assert services.update_order("NOPE", customer_name="x") == (False, "Order not found.")


def test_duplicate_order_number():
    use_mongo()
    assert services.create_order("ORD-X1", "A", "", [ITEM])[0]
    assert services.create_order("ORD-X1", "B", "", [ITEM]) == (False, "This order number already exists.")
    with pytest.raises(DuplicateOrderError):                  # the database-level check
        MongoOrderRepository(FakeCollection([seed_like_doc("ORD-X2")])).insert_order(
            {**seed_like_doc("ORD-X2"), "created_at": "2026-10-08T12:30:00Z"})


def test_automatic_number_continues_after_existing_orders():
    use_mongo([seed_like_doc(f"ORD-{YEAR}-0001"), seed_like_doc(f"ORD-{YEAR}-0007"),
               seed_like_doc("ORD-1999-0042")])
    ok, order = services.create_order("", "A", "", [ITEM])
    assert ok and order["order_number"] == f"ORD-{YEAR}-0008"


def test_automatic_number_retries_when_someone_took_it():
    inner = InMemoryOrderRepository()

    class RacingRepository(InMemoryOrderRepository):
        raced = False

        def insert_order(self, order):
            if not self.raced:
                self.raced = True
                inner.insert_order({**order, "_id": "c" * 24, "customer_name": "Competitor"})
                raise DuplicateOrderError(order["order_number"])
            return inner.insert_order(order)

        list_order_numbers = lambda self, prefix: inner.list_order_numbers(prefix)

    set_repository(RacingRepository())
    ok, order = services.create_order("", "Me", "", [ITEM])
    assert ok
    assert order["order_number"] == f"ORD-{YEAR}-0002"


# -------------------------------------------------------- database failures

def test_database_error_becomes_storage_error():
    set_repository(MongoOrderRepository(BrokenCollection()))
    with pytest.raises(StorageError):
        services.get_all_orders()


def test_api_answers_503_when_database_is_down():
    set_repository(MongoOrderRepository(BrokenCollection()))
    app = Flask(__name__)
    app.register_blueprint(orders_bp, url_prefix="/api/orders")
    client = app.test_client()
    assert client.get("/api/orders").status_code == 503
    assert "error" in client.get("/api/orders/summary").get_json()
    assert client.post("/api/orders", json={"customer_name": "A"}).status_code == 503


# --------------------------------------------------------- inventory link

CATALOGUE = [
    {"inventory_item_id": "65f1a2b3c4d5e6f7a8b9c0d1", "sku": "SKU001",
     "product_name": "Laptop - SKU001", "unit_price": 5000.0, "current_stock": 100},
    {"inventory_item_id": "65f1a2b3c4d5e6f7a8b9c0d9", "sku": "SKU002",
     "product_name": "Phone - SKU002", "unit_price": None, "current_stock": 5},
]


def test_items_are_filled_in_from_inventory():
    set_inventory_lookup(InMemoryInventoryLookup(CATALOGUE))
    ok, order = services.create_order("ORD-L1", "A", "", [{"sku": "SKU001", "quantity": 2}])
    assert ok
    item = order["items"][0]
    assert item["inventory_item_id"] == "65f1a2b3c4d5e6f7a8b9c0d1"
    assert item["product_name"] == "Laptop - SKU001"
    assert item["unit_price"] == 5000.0
    assert item["subtotal"] == 10000.0


def test_blank_name_and_price_from_the_web_form_are_filled_in():
    set_inventory_lookup(InMemoryInventoryLookup(CATALOGUE))
    ok, order = services.create_order("ORD-L2", "A", "", [
        {"sku": " SKU001 ", "product_name": "", "quantity": 1, "unit_price": ""}])
    assert ok and order["items"][0]["unit_price"] == 5000.0


def test_caller_price_overrides_inventory_price():
    set_inventory_lookup(InMemoryInventoryLookup(CATALOGUE))
    ok, order = services.create_order("ORD-L3", "A", "", [
        {"sku": "SKU001", "quantity": 2, "unit_price": 4500}])
    assert ok and order["items"][0]["subtotal"] == 9000.0


def test_unknown_sku_is_rejected():
    set_inventory_lookup(InMemoryInventoryLookup(CATALOGUE))
    ok, message = services.create_order("ORD-L4", "A", "", [{"sku": "NOPE", "quantity": 1}])
    assert not ok and "not found in inventory" in message
    assert services.get_order("ORD-L4") is None


def test_inventory_item_without_price_needs_a_price():
    set_inventory_lookup(InMemoryInventoryLookup(CATALOGUE))
    assert services.create_order("ORD-L5", "A", "", [{"sku": "SKU002", "quantity": 1}])[0] is False
    assert services.create_order("ORD-L5", "A", "", [{"sku": "SKU002", "quantity": 1, "unit_price": 99}])[0]


def test_quantity_is_still_checked_with_inventory():
    set_inventory_lookup(InMemoryInventoryLookup(CATALOGUE))
    assert services.create_order("ORD-L6", "A", "", [{"sku": "SKU001", "quantity": 0}])[0] is False


def test_update_order_items_use_inventory_too():
    set_inventory_lookup(InMemoryInventoryLookup(CATALOGUE))
    ok, order = services.update_order("ORD-2026-0001", items=[{"sku": "SKU001", "quantity": 1}])
    assert ok and order["items"][0]["product_name"] == "Laptop - SKU001"


def test_mongo_inventory_lookup():
    collection = FakeCollection()
    collection.docs = [
        {"_id": "65f1a2b3c4d5e6f7a8b9c0d1", "sku": "SKU001", "product_name": "Laptop - SKU001",
         "unit_price": 5000.0, "current_stock": 100, "location": "WH-A"},
    ]
    lookup = MongoInventoryLookup(collection)
    found = lookup.find_by_sku("SKU001")
    assert found["inventory_item_id"] == "65f1a2b3c4d5e6f7a8b9c0d1"
    assert found["unit_price"] == 5000.0 and found["current_stock"] == 100
    assert lookup.find_by_sku("NOPE") is None
    with pytest.raises(StorageError):
        MongoInventoryLookup(BrokenCollection()).find_by_sku("SKU001")


def test_reset_sample_data_switches_inventory_link_off():
    set_inventory_lookup(InMemoryInventoryLookup(CATALOGUE))
    services.reset_sample_data()
    assert services.create_order("ORD-L7", "A", "", [{"sku": "SKU001", "quantity": 1}])[0] is False
