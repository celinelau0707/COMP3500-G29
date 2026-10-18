"""Where orders are stored.

services.py never touches storage directly; it only calls the methods of
the repository below. Today that is a plain Python list (mock data). When
Jasmine's MongoDB connection is ready, a MongoOrderRepository with the same
six methods can be plugged in with set_repository(), and services.py,
routes.py and the web page do not need to change.

Mapping for the future MongoDB version (Schema v1):
    list_orders / get_order / insert_order / update_order -> collection "orders"
    add_event / list_events -> collection "order_status_events"

Things the MongoDB version must handle:
    - dates are BSON Date in the database but ISO strings
      ("2026-10-15T00:00:00Z") in this module's API output;
    - order_number has a unique index (inserting a duplicate raises an error);
    - order_status_events._id is "<order_number>::<status>::<event_time>".
"""


class InMemoryOrderRepository:
    """Keeps orders and status events in lists. Data resets on restart."""

    def __init__(self, orders=None, events=None):
        self._orders = list(orders or [])
        self._events = list(events or [])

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
        self._orders.append(order)
        return order

    def update_order(self, order_number, changes):
        """Apply a dict of changes and return the updated order (or None)."""
        order = self.get_order(order_number)
        if order is None:
            return None
        order.update(changes)
        return order

    def add_event(self, event):
        self._events.append(event)
        return event

    def list_events(self, order_number):
        return [e for e in self._events if e["order_number"] == order_number]


_repository = InMemoryOrderRepository()


def get_repository():
    return _repository


def set_repository(repository):
    """Switch the storage (used by the sample-data reset and, later, MongoDB)."""
    global _repository
    _repository = repository