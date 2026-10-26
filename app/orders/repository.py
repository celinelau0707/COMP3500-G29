"""Where orders (and the inventory they point to) are read from and written to.

services.py never touches storage directly; it only calls the methods below.

    * InMemoryOrderRepository - mock data in a Python list (default, no database)
    * MongoOrderRepository    - the real MongoDB database (orders collection)

Switching is done with set_repository(); services.py, routes.py and the web
page do not change. init_mongo_storage(db) does the switching for you:

    from app.orders import init_mongo_storage
    init_mongo_storage(db)          # db = client["Schema"], e.g. from app/db.py

Dates: the database stores BSON Date; the rest of this module works with ISO
strings such as "2026-10-15T00:00:00Z". The conversion happens in the MongoDB
section at the bottom of this file only.
"""
import re
from datetime import datetime, timezone
from functools import wraps

try:
    from pymongo.errors import DuplicateKeyError, PyMongoError
except ImportError:  # pymongo is not installed (mock mode and the tests)
    class PyMongoError(Exception):
        pass

    class DuplicateKeyError(PyMongoError):
        pass


class StorageError(Exception):
    """The storage (e.g. the database) could not be reached or failed."""


class DuplicateOrderError(Exception):
    """An order with this order_number already exists."""


# ------------------------------------------------------------------- orders

class InMemoryOrderRepository:
    """Keeps orders in a Python list. Data resets when the program restarts."""

    def __init__(self, orders=None):
        self._orders = list(orders or [])

    def list_orders(self, status=None):
        if status:
            return [o for o in self._orders if o["status"] == status]
        return list(self._orders)

    def get_order(self, order_number):
        for order in self._orders:
            if order["order_number"] == order_number:
                return order
        return None

    def insert_order(self, order):
        if self.get_order(order["order_number"]) is not None:
            raise DuplicateOrderError(order["order_number"])
        self._orders.append(order)
        return order

    def update_order(self, order_number, changes):
        """Apply a dict of changes and return the updated order (or None)."""
        order = self.get_order(order_number)
        if order is None:
            return None
        order.update(changes)
        return order

    def list_order_numbers(self, prefix):
        """All order numbers that start with prefix (for numbering)."""
        return [o["order_number"] for o in self._orders
                if o["order_number"].startswith(prefix)]


_repository = InMemoryOrderRepository()


def get_repository():
    return _repository


def set_repository(repository):
    global _repository
    _repository = repository


# ---------------------------------------------------------------- inventory
#
# An "inventory lookup" has one method:
#     find_by_sku(sku) -> {"inventory_item_id", "sku", "product_name",
#                          "unit_price", "current_stock"}  or None
# When one is set, order items are linked to the inventory item with that
# SKU. When none is set (mock mode), items must carry their own name and price.

class InMemoryInventoryLookup:
    """A small fake catalogue, used for tests and mock demos."""

    def __init__(self, items=None):
        self._by_sku = {item["sku"]: item for item in (items or [])}

    def find_by_sku(self, sku):
        item = self._by_sku.get(sku)
        return dict(item) if item else None


_inventory_lookup = None


def get_inventory_lookup():
    return _inventory_lookup


def set_inventory_lookup(lookup):
    global _inventory_lookup
    _inventory_lookup = lookup


# ====================================================================
# MongoDB version (Schema v1). Used when MONGO_URI is set in .env.
# Collections: "orders" and "inventory".
# ====================================================================

ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
DATE_FIELDS = ("created_at", "updated_at", "expected_delivery_date", "actual_delivery_date")


# --------------------------------------------------------- date conversion

def _to_datetime(value):
    """ISO string -> datetime (UTC). Anything else is returned unchanged."""
    if isinstance(value, str):
        try:
            return datetime.strptime(value, ISO_FORMAT).replace(tzinfo=timezone.utc)
        except ValueError:
            return value
    return value


def _to_iso(value):
    """datetime -> ISO string. Anything else is returned unchanged."""
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc)
        return value.strftime(ISO_FORMAT)
    return value


def dates_to_db(document):
    """Copy of document with its date fields as datetimes."""
    converted = dict(document)
    for field in DATE_FIELDS:
        if field in converted:
            converted[field] = _to_datetime(converted[field])
    return converted


def dates_from_db(document):
    """Copy of document with its date fields as ISO strings."""
    converted = dict(document)
    for field in DATE_FIELDS:
        if field in converted:
            converted[field] = _to_iso(converted[field])
    return converted


def _storage_errors(method):
    """Turn database failures into StorageError (the routes answer 503)."""
    @wraps(method)
    def wrapper(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except (DuplicateOrderError, StorageError):
            raise
        except PyMongoError as error:
            raise StorageError(f"Database error: {error.__class__.__name__}") from error
    return wrapper


# ------------------------------------------------------------------ orders

class MongoOrderRepository:
    """Same methods as InMemoryOrderRepository, backed by the orders collection."""

    def __init__(self, collection):
        self._orders = collection

    @_storage_errors
    def list_orders(self, status=None):
        query = {"status": status} if status else {}
        return [dates_from_db(doc) for doc in self._orders.find(query)]

    @_storage_errors
    def get_order(self, order_number):
        doc = self._orders.find_one({"order_number": order_number})
        return dates_from_db(doc) if doc else None

    @_storage_errors
    def insert_order(self, order):
        try:
            self._orders.insert_one(dates_to_db(order))
        except DuplicateKeyError as error:
            raise DuplicateOrderError(order["order_number"]) from error
        return order

    @_storage_errors
    def update_order(self, order_number, changes):
        result = self._orders.update_one(
            {"order_number": order_number},
            {"$set": dates_to_db(changes)},
        )
        if result.matched_count == 0:
            return None
        return self.get_order(order_number)

    @_storage_errors
    def list_order_numbers(self, prefix):
        docs = self._orders.find(
            {"order_number": {"$regex": "^" + re.escape(prefix)}},
            {"order_number": 1},
        )
        return [doc["order_number"] for doc in docs]


# --------------------------------------------------------------- inventory

class MongoInventoryLookup:
    """Read-only: finds an inventory item by SKU.

    Inventory has one document per (sku, location). If a SKU exists in more
    than one location, the first one found is used.
    """

    def __init__(self, collection):
        self._inventory = collection

    @_storage_errors
    def find_by_sku(self, sku):
        doc = self._inventory.find_one({"sku": sku})
        if doc is None:
            return None
        return {
            "inventory_item_id": str(doc["_id"]),
            "sku": doc.get("sku"),
            "product_name": doc.get("product_name"),
            "unit_price": doc.get("unit_price"),
            "current_stock": doc.get("current_stock"),
        }


def init_mongo_storage(db):
    """Use MongoDB for orders and for the inventory lookup. db is a PyMongo Database."""
    set_repository(MongoOrderRepository(db["orders"]))
    set_inventory_lookup(MongoInventoryLookup(db["inventory"]))
