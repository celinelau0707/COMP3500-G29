"""Exception-management MVP built on Schema v1. Mock data comes from mock_ship_DATA.xlsx.

    python mvp_app.py          then open http://127.0.0.1:5001

Keep mock_ship_DATA.xlsx in the same folder as this file.

"""
import hashlib
import os
import re
import secrets
from datetime import datetime, time, timedelta, timezone
from functools import lru_cache

import pandas as pd
from flask import Flask, abort, flash, jsonify, redirect, render_template_string, request, session, url_for

HEX24 = re.compile(r"^[0-9a-f]{24}$")
ORDER_STATUSES = ("Pending", "Departed", "Customs On Hold", "Complete")      # dashboard sample
EXCEPTION_TYPES = ("Low Inventory", "Delayed Order", "Data Quality")         # dashboard sample
# NOT listed in the document (only "Enum"; the sample shows "Open" and "High"). Assumed, to confirm:
EXCEPTION_PRIORITIES = ("High", "Medium", "Low")
EXCEPTION_STATUSES = ("Open", "Assigned", "In Progress", "Resolved", "Escalated")

_num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
FIELD_TYPES = {"str": lambda v: isinstance(v, str), "id": lambda v: isinstance(v, str) and bool(HEX24.match(v)),
         "int": lambda v: isinstance(v, int) and not isinstance(v, bool), "num": _num,
         "bool": lambda v: isinstance(v, bool), "date": lambda v: isinstance(v, datetime),
         "list": lambda v: isinstance(v, list), "dict": lambda v: isinstance(v, dict)}

SPEC = {
    "roles": {"_id": ("id", 1), "role_name": ("str", 1), "description": ("str", 0), "permissions": ("list", 1)},
    "users": {"_id": ("id", 1), "username": ("str", 1), "password_hash": ("str", 1), "email": ("str", 1),
              "full_name": ("str", 1), "role_id": ("id", 1), "is_active": ("bool", 1),
              "created_at": ("date", 1), "updated_at": ("date", 1)},
    "inventory": {"_id": ("id", 1), "sku": ("str", 1), "product_name": ("str", 1), "description": ("str", 0),
                  "category": ("str", 0), "unit_price": ("num", 1), "minimum_stock_level": ("int", 1),
                  "current_stock": ("int", 1), "location": ("str", 0), "stock_records": ("list", 0),
                  "created_at": ("date", 1), "updated_at": ("date", 1)},
    "inventory.stock_records": {"quantity": ("int", 1), "location": ("str", 1),
                                "last_updated_by": ("id", 1), "updated_at": ("date", 1)},
    "orders": {"_id": ("id", 1), "order_number": ("str", 1), "customer_name": ("str", 1),
               "customer_email": ("str", 0), "status": ("str", 1), "created_by": ("id", 1),
               "items": ("list", 1), "expected_delivery_date": ("date", 0), "actual_delivery_date": ("date", 0),
               "notes": ("str", 0), "created_at": ("date", 1), "updated_at": ("date", 1)},
    "orders.items": {"inventory_item_id": ("id", 1), "sku": ("str", 1), "product_name": ("str", 1),
                     "quantity": ("int", 1), "unit_price": ("num", 1), "subtotal": ("num", 1)},
    "exceptions": {"_id": ("id", 1), "exception_type": ("str", 1), "related_order_id": ("id", 0),
                   "related_inventory_item_id": ("id", 0), "priority": ("str", 1), "description": ("str", 1),
                   "status": ("str", 1), "responsible_user_id": ("id", 0), "responsible_role_id": ("id", 0),
                   "suggested_action": ("str", 1), "follow_ups": ("list", 0),
                   "created_at": ("date", 1), "updated_at": ("date", 1)},
    "exceptions.follow_ups": {"action_taken": ("str", 1), "action_by": ("id", 1), "action_date": ("date", 1),
                              "notes": ("str", 0), "status_after_action": ("str", 1)},
}
ENUMS = {("orders", "status"): ORDER_STATUSES, ("exceptions", "exception_type"): EXCEPTION_TYPES,
         ("exceptions", "priority"): EXCEPTION_PRIORITIES, ("exceptions", "status"): EXCEPTION_STATUSES,
         ("exceptions.follow_ups", "status_after_action"): EXCEPTION_STATUSES}
NESTED = {"orders": ("items", "orders.items"), "exceptions": ("follow_ups", "exceptions.follow_ups"),
          "inventory": ("stock_records", "inventory.stock_records")}


class SchemaError(Exception):
    pass


def _check(path, doc, label):
    problems = []
    for field, (kind, required) in SPEC[path].items():
        value = doc.get(field)
        if value is None:
            if required:
                problems.append(f"{label}.{field} is required")
            continue
        if not FIELD_TYPES[kind](value):
            problems.append(f"{label}.{field} should be {kind}, got {value!r}")
        elif (path, field) in ENUMS and value not in ENUMS[(path, field)]:
            problems.append(f"{label}.{field} must be one of {ENUMS[(path, field)]}, got {value!r}")
    return problems


def check(collection, doc):
    problems = _check(collection, doc, collection)
    if collection in NESTED:
        field, path = NESTED[collection]
        for n, sub in enumerate(doc.get(field) or []):
            problems += _check(path, sub, f"{collection}.{field}[{n}]")
    return problems


def extra_fields(collection, doc):
    return sorted(set(doc) - set(SPEC[collection]))


def assert_valid(collection, doc):
    problems = check(collection, doc)
    if problems:
        raise SchemaError("; ".join(problems))


XLSX = os.environ.get("MOCK_XLSX") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "mock_ship_DATA.xlsx")
SHEET_REF_DATE = datetime(2025, 1, 10)    
GRACE_HOURS = 24            
HIGH_DELAY_DAYS = 7
HBL_WINDOW_DAYS = 3
TYPES, STATUSES = EXCEPTION_TYPES, EXCEPTION_STATUSES
NEXT = {"Open": ("Assigned", "Escalated"), "Assigned": ("In Progress", "Escalated"),
        "In Progress": ("Resolved", "Escalated"), "Escalated": ("Assigned", "In Progress"),
        "Resolved": ()}
RANK = {"High": 0, "Medium": 1, "Low": 2}
POLICY = {"High": ("SMS alert", "In-app notification", "Push notification (Teams/Slack)"),
          "Medium": ("Email alert", "In-app notification"),
          "Low": ("Dashboard banner", "In-app notification")}
ESCALATION = ("SMS alert", "Push notification (Teams/Slack)", "In-app notification")
ALERT_PREFIX = "Alert sent (simulated)"
ROLE_OPS, ROLE_INV, ROLE_CS, ROLE_ADM = ("Operations Manager", "Inventory / Warehouse Staff",
                                         "Customer Service Staff", "System Administrator")
ROLES = [(ROLE_OPS, "Full access", ["view_inventory", "add_stock", "update_stock", "manage_orders",
                                    "view_exceptions", "resolve_exceptions"]),
         (ROLE_INV, "Stock and inventory exceptions", ["view_inventory", "add_stock", "update_stock",
                                                       "view_exceptions", "resolve_exceptions"]),
         (ROLE_CS, "Orders and delivery exceptions", ["manage_orders", "view_exceptions", "resolve_exceptions"]),
         (ROLE_ADM, "Accounts and access only", ["manage_users"])]
PEOPLE = [("ops", "Dana Cho", ROLE_OPS), ("inventory", "Kai Wong", ROLE_INV), ("service", "Mina Lau", ROLE_CS),
          ("admin", "Raj Patel", ROLE_ADM), ("system", "System (automated checks)", ROLE_ADM)]
STOCK = {"2MZWL9-REDS": (780, 500), "71XEEYP-YEW2X": (180, 400), "G862ELP-BLK1X": (320, 450),
         "TT26162445-DANL": (900, 450), "YP90Y0-BLMXXL": (520, 300)}
STATE = {}


class RuleError(Exception):
    pass


class Forbidden(RuleError):
    pass


def hid(kind, key):
    """A stable 24-char hex id for mock records."""
    return hashlib.sha1(f"{kind}:{key}".encode()).hexdigest()[:24]


SYSTEM_ID = hid("user", "system")


def clock():
    """The current time as naive UTC (Schema v1 dates are UTC). Tests replace this with a fixed time."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def fmt(dt, pattern="%d %b %Y %H:%M"):
    return dt.replace(tzinfo=timezone.utc).astimezone().strftime(pattern) if dt else ""


# ------------------------------------------------------------------ mock data from the spreadsheet
@lru_cache(maxsize=1)
def _sheet():
    if not os.path.exists(XLSX):
        raise SystemExit(f"Cannot find {XLSX}. Put mock_ship_DATA.xlsx next to mvp_app.py.")
    return pd.read_excel(XLSX)


def _ts(v):
    return None if pd.isna(v) else pd.Timestamp(v).to_pydatetime()


def select_orders(orders, now):
    due = lambda o: o["expected_delivery_date"]
    late_h = lambda o: (now - due(o)).total_seconds() / 3600
    sku = lambda o: o["items"][0]["sku"]
    sh = lambda o: o["shipment"]
    chosen = {}

    def add(o):
        chosen.setdefault(o["_id"], o)

    overdue = sorted((o for o in orders if late_h(o) > GRACE_HOURS), key=lambda o: -late_h(o))
    for k in sorted({sku(o) for o in overdue}):
        mine = [o for o in overdue if sku(o) == k]
        add(mine[0])
        p1 = next((o for o in mine if sh(o)["container_priority"] == 1), None)
        if p1:
            add(p1)
        elif len(mine) > 1:
            add(mine[1])
    medium = [o for o in overdue if sh(o)["container_priority"] == 4 and late_h(o) <= HIGH_DELAY_DAYS * 24]
    if medium:
        add(medium[0])
    for o in orders:
        if 0 < late_h(o) <= GRACE_HOURS:
            add(o)
    counts = pd.Series([o["order_number"] for o in orders]).value_counts()
    for o in orders:
        if counts[o["order_number"]] > 1:
            add(o)
    for o in orders:
        d = (due(o) - now).total_seconds() / 86400
        if o["status"] == "Departed" and not sh(o)["house_bill_of_lading"] and 0 <= d <= HBL_WINDOW_DAYS:
            add(o)
    departed = sorted((o for o in orders if o["status"] == "Departed" and late_h(o) <= 0), key=due)
    for o in [o for o in departed if (due(o) - now).days < 8 and o["_id"] not in chosen][:3]:
        add(o)
    for o in sorted((o for o in orders if o["status"] == "Pending"), key=lambda o: sh(o)["etd_origin"])[:3]:
        add(o)
    for k in sorted({sku(o) for o in orders}):
        spare = sorted((o for o in orders if sku(o) == k and o["_id"] not in chosen),
                       key=lambda o: (not (o["status"] == "Departed" and late_h(o) <= 0), due(o)))
        have = sum(1 for o in chosen.values() if sku(o) == k)
        for o in spare[:max(0, 3 - have)]:
            add(o)
    for value in {o["customer_name"] for o in orders} - {o["customer_name"] for o in chosen.values()}:
        add(next(o for o in sorted(orders, key=due) if o["customer_name"] == value))
    return sorted(chosen.values(), key=lambda o: (o["expected_delivery_date"], o["order_number"]))


def load_workbook_data():
    """Build the Schema v1 collections from the spreadsheet."""
    df = _sheet().copy()
    df["sku"] = df["Concatenate mtl + size"]
    ref = clock()
    shift = datetime.combine(ref.date(), time()) - SHEET_REF_DATE      
    stamp = ref - timedelta(days=60)
    roles = [{"_id": hid("role", n), "role_name": n, "description": d, "permissions": list(p)} for n, d, p in ROLES]
    role_id = {r["role_name"]: r["_id"] for r in roles}
    password_hash = hashlib.sha256(b"dev-only").hexdigest()            
    users = [{"_id": hid("user", u), "username": u, "password_hash": password_hash,
              "email": f"{u}@smartlogistics.local", "full_name": f, "role_id": role_id[r], "is_active": True,
              "created_at": stamp, "updated_at": stamp} for u, f, r in PEOPLE]
    location = str(df["Destination warehouse"].iloc[0])
    items, ids, names = [], {}, {}
    for k, g in df.groupby("sku"):
        cur, mn = STOCK[k]
        ids[k], names[k] = hid("inventory", f"{k}:{location}"), str(g["Material Description"].iloc[0]).split(" / ")[0].strip()
        items.append({"_id": ids[k], "sku": k, "product_name": names[k], "description": None, "category": "Apparel",
                      "unit_price": round(float(g["Tot in Transit Amt"].sum() / g["Tot qty in Transit in PC"].sum()), 2),
                      "minimum_stock_level": mn, "current_stock": cur, "location": location,
                      "stock_records": [{"quantity": cur, "location": location,
                                         "last_updated_by": hid("user", "inventory"), "updated_at": stamp}],
                      "created_at": stamp, "updated_at": stamp})
    orders = []
    for row in df.to_dict("records"):
        etd, qty, k = _ts(row["ETD origin"]) + shift, int(row["Tot qty in Transit in PC"]), row["sku"]
        price = round(float(row["Tot in Transit Amt"]) / qty, 2)
        hold = "hold" in str(row["Customs clearance status"]).lower()
        created = _ts(row["Receipts list date"]) + shift
        orders.append({
            "_id": hid("order", f"{row['Purchase order']}:{row['Container ID']}"),
            "order_number": row["Purchase order"], "customer_name": row["Customer name"], "customer_email": None,
            "status": "Customs On Hold" if hold else ("Departed" if etd <= ref else "Pending"),
            "created_by": hid("user", "service"),
            "items": [{"inventory_item_id": ids[k], "sku": k, "product_name": names[k], "quantity": qty,
                       "unit_price": price, "subtotal": round(qty * price, 2)}],
            "expected_delivery_date": _ts(row["ETA Warehouse"]) + shift, "actual_delivery_date": None,
            "notes": f"Container {row['Container ID']}, vessel {row['Vessel Name']}, {row['Port of Entry']}",
            "created_at": created, "updated_at": created,
            "shipment": {"container_id": row["Container ID"], "vessel_name": row["Vessel Name"], "etd_origin": etd,
                         "container_priority": int(row["Container priority"]),
                         "house_bill_of_lading": None if pd.isna(row["House bill of lading"]) else row["House bill of lading"]}})
    return {"roles": roles, "users": users, "inventory": items, "orders": select_orders(orders, ref)}


def seed():
    raw = load_workbook_data()
    STATE.update(raw, exceptions=[])
    for coll in ("roles", "users", "inventory", "orders"):
        for doc in STATE[coll]:
            assert_valid(coll, doc)


def by_id(coll, _id):
    return next((d for d in STATE[coll] if d["_id"] == _id), None)


def can(user, permission):
    return permission in by_id("roles", user["role_id"])["permissions"]


def role_name(user):
    return by_id("roles", user["role_id"])["role_name"]


def role_id_of(name):
    return next(r["_id"] for r in STATE["roles"] if r["role_name"] == name)


def uname(uid):
    u = by_id("users", uid) if uid else None
    return u["full_name"] if u else "Unassigned"


def related(e):
    if e["related_order_id"]:
        return by_id("orders", e["related_order_id"])["order_number"]
    return by_id("inventory", e["related_inventory_item_id"])["sku"]


def ship(o):
    return o.get("shipment") or {}


# ------------------------------------------------------------------ rules
def _late_hours(o):
    return (clock() - o["expected_delivery_date"]).total_seconds() / 3600


def _is_late(o):
    return (o["status"] != "Complete" and not o.get("actual_delivery_date")
            and o.get("expected_delivery_date") is not None and _late_hours(o) > GRACE_HOURS)


def _alert(e, to, channels):
    e["follow_ups"].append({"action_taken": f"{ALERT_PREFIX} via {', '.join(channels)} to {to}.",
                            "action_by": SYSTEM_ID, "action_date": clock(), "notes": "",
                            "status_after_action": e["status"]})


def _new(etype, prio, role, description, action, order=None, item=None):
    now = clock()
    return {"_id": secrets.token_hex(12), "exception_type": etype, "related_order_id": order,
            "related_inventory_item_id": item, "priority": prio, "description": description,
            "status": "Open", "responsible_user_id": None, "responsible_role_id": role_id_of(role),
            "suggested_action": action, "follow_ups": [], "created_at": now, "updated_at": now}


def detect():
    """Run every rule, store new exceptions, queue alerts. Returns the number created."""
    now, orders, found = clock(), STATE["orders"], []
    inv_ids = {i["_id"] for i in STATE["inventory"]}
    inbound = {}
    for o in orders:
        if o["status"] != "Complete" and not o.get("actual_delivery_date"):
            for it in o["items"]:
                inbound.setdefault(it.get("inventory_item_id"), []).append((o, it))
    for i in STATE["inventory"]:
        cur, mn = i["current_stock"], i["minimum_stock_level"]
        if cur >= mn:
            continue
        ib = inbound.get(i["_id"], [])
        late = [o for o, _ in ib if _is_late(o)]
        shown = ", ".join(f"{o['order_number']}" + (f" ({ship(o)['container_id']})" if ship(o).get("container_id") else "")
                          for o in late[:3])
        more = f" and {len(late) - 3} more" if len(late) > 3 else ""
        desc = (f"{i['sku']} at {i.get('location') or 'unknown location'} is at {cur} (min {mn}). "
                f"{i['product_name']}: {len(ib)} inbound order(s) carry {sum(it['quantity'] for _, it in ib)} units; "
                + (f"{len(late)} already overdue: {shown}{more}." if late else "none are overdue."))
        action = f"Restock at least {mn - cur} units." + (" Chase the overdue containers first." if late else "")
        found.append(_new("Low Inventory", "High" if cur <= mn / 2 or late else "Medium", ROLE_INV, desc, action,
                          item=i["_id"]))
    for o in orders:
        line, sh, cust = (o["items"][0] if o["items"] else None), ship(o), o.get("customer_name") or ""
        if _is_late(o):
            days = _late_hours(o) / 24
            item = by_id("inventory", line.get("inventory_item_id")) if line else None
            low = item and item["current_stock"] < item["minimum_stock_level"]
            where = f"container {sh['container_id']}, " if sh.get("container_id") else ""
            what = f"{line['quantity']} x {line['sku']}" if line else "no items"
            desc = (f"Order {o['order_number']} for {cust or 'an unnamed customer'} ({where}{what}) is {days:.1f} days "
                    f"past its expected delivery date on {o['expected_delivery_date']:%d %b}. "
                    + (f"{line['sku']} is already below its minimum stock." if low else "Stock for this item is not yet below minimum."))
            action = ("Contact the customs broker and give the customer a new date." if o["status"] == "Customs On Hold"
                      else f"Ask the carrier where {sh['vessel_name']} is and give {cust or 'the customer'} a new arrival date."
                      if sh.get("vessel_name") else f"Ask the carrier for a new arrival date and update {cust or 'the customer'}.")
            found.append(_new("Delayed Order", "High" if sh.get("container_priority") == 1 or days > HIGH_DELAY_DAYS
                              else "Medium", ROLE_CS, desc, action, order=o["_id"]))
        problems, actions = [], []
        same = [x for x in orders if x["order_number"] == o["order_number"] and x["_id"] != o["_id"]]
        if same:
            problems.append(f"PO number is also used by {', '.join(x['customer_name'] or 'an unnamed customer' for x in same)}")
            actions.append("Confirm which customer owns this PO and correct the other record.")
        if not cust.strip():
            problems.append("customer name is missing")
            actions.append("Fill in the customer name.")
        if not o["items"]:
            problems.append("it has no items")
        unknown = [it.get("sku") for it in o["items"] if it.get("inventory_item_id") not in inv_ids]
        badq = [it["sku"] for it in o["items"] if it["quantity"] <= 0]
        badsub = [it["sku"] for it in o["items"] if abs(it["subtotal"] - it["quantity"] * it["unit_price"]) > 0.01]
        for names, text in ((unknown, "item line points to an unknown inventory item"), (badq, "quantity is not above zero"),
                            (badsub, "subtotal does not equal quantity x unit price")):
            if names:
                problems.append(f"{text}: {', '.join(str(n) for n in names)}")
        if sh.get("etd_origin") and o["expected_delivery_date"] < sh["etd_origin"]:
            problems.append("expected delivery is earlier than departure")
        due_in = (o["expected_delivery_date"] - now).total_seconds() / 86400
        if sh and o["status"] == "Departed" and not sh.get("house_bill_of_lading") and 0 <= due_in <= HBL_WINDOW_DAYS:
            problems.append(f"container {sh.get('container_id', '')} is due in {due_in:.1f} days with no house bill of lading".replace("container  is", "the shipment is"))
            actions.append("Request the house bill of lading from the carrier; customs needs it.")
        if problems:
            found.append(_new("Data Quality", "Medium", ROLE_CS, f"Order {o['order_number']}: " + "; ".join(problems) + ".",
                              " ".join(actions) or "Correct the record, then run detection again.", order=o["_id"]))
    created = 0
    for e in found:
        if any(x["exception_type"] == e["exception_type"] and x["related_order_id"] == e["related_order_id"]
               and x["related_inventory_item_id"] == e["related_inventory_item_id"]
               and x["status"] != "Resolved" for x in STATE["exceptions"]):
            continue
        _alert(e, by_id("roles", e["responsible_role_id"])["role_name"] + " team", POLICY[e["priority"]])
        assert_valid("exceptions", e)
        STATE["exceptions"].append(e)
        created += 1
    return created


def visible(e, user):
    """view_exceptions is needed; the Operations Manager sees all, others only their own area."""
    if not can(user, "view_exceptions"):
        return False
    rn = role_name(user)
    return (rn == ROLE_OPS or (rn == ROLE_INV and e["related_inventory_item_id"] is not None)
            or (rn == ROLE_CS and e["related_order_id"] is not None))


def listing(user, status=None, etype=None, priority=None, active=False, mine=False):
    rows = [e for e in STATE["exceptions"] if visible(e, user)
            and (not status or e["status"] == status) and (not etype or e["exception_type"] == etype)
            and (not priority or e["priority"] == priority)
            and (not active or e["status"] != "Resolved")
            and (not mine or e["responsible_user_id"] == user["_id"])]
    return sorted(rows, key=lambda e: (e["status"] == "Resolved", RANK[e["priority"]], e["created_at"], e["_id"]))


def add_follow_up(e, actor, to, action_taken=None, notes="", owner_id=None):
    """Record a follow-up and move the exception to status `to` (the same status is a note-only follow-up)."""
    if not can(actor, "resolve_exceptions"):
        raise Forbidden("Your role cannot update exceptions.")
    if to not in STATUSES:
        raise RuleError(f"Unknown status: {to}.")
    if e["status"] == "Resolved":
        raise RuleError("This exception is resolved and cannot be changed.")
    if to != e["status"] and to not in NEXT[e["status"]]:
        raise RuleError(f"Cannot move from {e['status']} to {to}.")
    if ((to == "Assigned" and to != e["status"]) or owner_id) and role_name(actor) != ROLE_OPS:
        raise Forbidden("Only an Operations Manager can assign exceptions.")
    notes, changed = (notes or "").strip(), to != e["status"]
    if not changed and not notes:
        raise RuleError("Add a note describing the follow-up.")
    owner = by_id("users", owner_id) if owner_id else by_id("users", e["responsible_user_id"])
    if owner_id and (owner is None or not owner["is_active"] or not can(owner, "resolve_exceptions")):
        raise RuleError("That user cannot own exceptions.")
    if changed and to == "Escalated":
        owner = next(u for u in STATE["users"] if u["is_active"] and role_name(u) == ROLE_OPS)
    elif to in ("Assigned", "In Progress") and owner is None:
        raise RuleError("Choose a responsible user first.")
    if to == "Resolved" and not notes:
        raise RuleError("Add resolution notes before resolving.")
    if not action_taken:
        action_taken = ("Follow-up note" if not changed else f"Assigned to {owner['full_name']}" if to == "Assigned"
                        else "Work started" if to == "In Progress" else "Resolved" if to == "Resolved"
                        else f"Escalated to {owner['full_name']}")
    now = clock()
    e["follow_ups"].append({"action_taken": action_taken, "action_by": actor["_id"], "action_date": now,
                            "notes": notes, "status_after_action": to})
    e["status"], e["updated_at"] = to, now
    if owner:
        e["responsible_user_id"], e["responsible_role_id"] = owner["_id"], owner["role_id"]
    if changed and to == "Assigned":
        _alert(e, owner["full_name"], POLICY[e["priority"]])
    elif changed and to == "Escalated":
        _alert(e, owner["full_name"], ESCALATION)
    assert_valid("exceptions", e)


def dashboard_summary():
    """Shape of GET /api/dashboard/summary from the interface document."""
    orders, inv = STATE["orders"], STATE["inventory"]
    open_ex = [e for e in STATE["exceptions"] if e["status"] != "Resolved"]
    return {"total_active_orders": sum(1 for o in orders if o["status"] != "Complete"),
            "orders_by_status": {s: sum(1 for o in orders if o["status"] == s) for s in ORDER_STATUSES},
            "low_stock_count": sum(1 for i in inv if i["current_stock"] < i["minimum_stock_level"]),
            "open_exception_count": len(open_ex),
            "exceptions_by_type": {t: sum(1 for e in open_ex if e["exception_type"] == t) for t in TYPES},
            "inventory_summary": {"total_items": len(inv), "total_quantity": sum(i["current_stock"] for i in inv),
                                  "locations": sorted({i["location"] for i in inv if i.get("location")})}}


# ------------------------------------------------------------------ pages
BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Exception desk</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
</head><body class="container py-4">
<nav class="d-flex flex-wrap gap-3 align-items-center mb-3 border-bottom pb-2">
 <strong>Exception desk</strong><a href="{{ url_for('index') }}">Exceptions</a>
 <a href="{{ url_for('alerts') }}">Alerts</a><a href="{{ url_for('data') }}">Source data</a>
 <span class="ms-auto small text-muted">{{ me.full_name }} ({{ role_name }})</span>
 {% for u in users if u.username != 'system' %}<a class="small" href="{{ url_for('login', username=u.username) }}">{{ u.username }}</a>{% endfor %}
</nav>
{% if banner %}<div class="alert alert-danger py-2" role="status">In-app alert: {{ banner }} <a class="alert-link" href="{{ banner_url }}">Review</a></div>{% endif %}
{% for c, m in get_flashed_messages(with_categories=true) %}<div class="alert alert-{{ c }}">{{ m }}</div>{% endfor %}
{{ body|safe }}</body></html>"""

LIST = """
<div class="d-flex justify-content-between align-items-center mb-3"><h1 class="h3 mb-0">Exceptions</h1>
{% if can_run %}<form method="post" action="{{ url_for('run') }}"><button class="btn btn-primary">Run detection</button></form>{% endif %}</div>
<div class="row g-2 mb-3">{% for s in STATUSES %}<div class="col-6 col-md"><div class="border rounded p-2">
<div class="fs-4 fw-semibold">{{ counts[s] }}</div><div class="small text-muted">{{ s }}</div></div></div>{% endfor %}</div>
<form class="row g-2 mb-3"><div class="col-auto"><select name="status" class="form-select" aria-label="Status"><option value="">All statuses</option>
{% for s in STATUSES %}<option {{ 'selected' if s == sel_s }}>{{ s }}</option>{% endfor %}</select></div>
<div class="col-auto"><select name="type" class="form-select" aria-label="Type"><option value="">All types</option>
{% for t in TYPES %}<option {{ 'selected' if t == sel_t }}>{{ t }}</option>{% endfor %}</select></div>
<div class="col-auto"><select name="priority" class="form-select" aria-label="Priority"><option value="">All priorities</option>
{% for p in ('High', 'Medium', 'Low') %}<option {{ 'selected' if p == sel_p }}>{{ p }}</option>{% endfor %}</select></div>
<div class="col-auto"><button class="btn btn-outline-secondary">Filter</button></div></form>
{% if active or mine %}<p class="small">Showing: {{ sel_p or 'all' }} priority{{ ', not resolved' if active }}{{ ', assigned to you' if mine }}.
<a href="{{ url_for('index') }}">Show all exceptions</a></p>{% endif %}
{% if rows %}<div class="table-responsive"><table class="table table-hover align-middle"><thead><tr>
<th>Type</th><th>Related</th><th>Priority</th><th>Status</th><th>Responsible</th></tr></thead><tbody>
{% for e in rows %}<tr><td><a href="{{ url_for('detail', exc_id=e._id) }}">{{ e.exception_type }}</a></td>
<td>{{ related(e) }}</td>
<td><span class="badge text-bg-{{ {'High':'danger','Medium':'warning','Low':'secondary'}[e.priority] }}">{{ e.priority }}</span></td>
<td>{{ e.status }}</td><td>{{ uname(e.responsible_user_id) }}</td></tr>{% endfor %}
</tbody></table></div>
{% elif not can_view_any %}<p class="text-muted">This role manages accounts and has no access to exceptions. Switch to ops, inventory or service using the links at the top.</p>
{% else %}<p class="text-muted">No exceptions match this view.{% if can_run %} Click Run detection to check the records.{% endif %}</p>{% endif %}"""

DETAIL = """
<a class="small" href="{{ url_for('index') }}">Back to exceptions</a>
<h1 class="h3 mt-2">{{ e.exception_type }}: {{ related(e) }}</h1>
<p><span class="badge text-bg-{{ {'High':'danger','Medium':'warning','Low':'secondary'}[e.priority] }}">{{ e.priority }}</span>
<span class="badge text-bg-light border">{{ e.status }}</span>
<span class="text-muted ms-2">Responsible: {{ uname(e.responsible_user_id) }}</span></p>
<div class="border-start border-3 ps-3 mb-3"><p class="mb-1"><strong>What is affected.</strong> {{ e.description }}</p>
<p class="mb-0"><strong>Suggested action.</strong> {{ e.suggested_action }}</p></div>
{% if e.status != 'Resolved' %}<form method="post" action="{{ url_for('change', exc_id=e._id) }}" class="mb-4">
<label class="form-label" for="owner">Responsible user</label>
<select id="owner" name="owner" class="form-select mb-2"><option value="">Keep current</option>
{% for u in owners %}<option value="{{ u._id }}">{{ u.full_name }}</option>{% endfor %}</select>
<label class="form-label" for="note">Note (required to resolve)</label>
<textarea id="note" name="note" class="form-control mb-2" rows="2"></textarea>
{% for s in NEXT[e.status] %}<button class="btn btn-{{ 'outline-danger' if s == 'Escalated' else 'primary' }}" name="to" value="{{ s }}">{{ 'Escalate' if s == 'Escalated' else 'Mark ' ~ s.lower() }}</button> {% endfor %}
<button class="btn btn-outline-secondary" name="to" value="{{ e.status }}">Add note only</button>
</form>{% else %}<p class="text-muted">Resolved. No further changes.</p>{% endif %}
<h2 class="h5">Follow-up history</h2><ul class="list-group">
{% for f in e.follow_ups|reverse %}<li class="list-group-item"><span class="small text-muted">{{ fmt(f.action_date) }} | {{ uname(f.action_by) }}</span><br>
{{ f.action_taken }}{% if f.notes %}: {{ f.notes }}{% endif %} <span class="badge text-bg-light border">{{ f.status_after_action }}</span></li>{% endfor %}
<li class="list-group-item"><span class="small text-muted">{{ fmt(e.created_at) }} | System</span><br>Detected by rule check</li></ul>"""

ALERTS = """
<h1 class="h3">Alerts</h1>
<h2 class="h5 mt-4">Alert log</h2>
{% if log %}<table class="table table-sm"><thead><tr><th>Time</th><th>Exception</th><th>Priority</th><th>Message</th></tr></thead><tbody>
{% for e, f in log %}<tr><td>{{ fmt(f.action_date) }}</td><td><a href="{{ url_for('detail', exc_id=e._id) }}">{{ related(e) }}</a></td><td>{{ e.priority }}</td><td>{{ f.action_taken }}</td></tr>{% endfor %}
</tbody></table>{% else %}<p class="text-muted">No alerts yet.</p>{% endif %}"""

DATA_PAGE = """
<h1 class="h3">Source data (from mock_ship_DATA.xlsx)</h1>
<p class="text-muted">Change a value, then run detection to see how the rules react.</p>
<h2 class="h5">Inventory</h2><table class="table table-sm align-middle"><thead><tr><th>SKU</th><th>Item</th><th>Location</th><th>Minimum</th><th>On hand</th></tr></thead><tbody>
{% for i in inv %}<tr><td>{{ i.sku }}</td><td>{{ i.product_name }}</td><td>{{ i.location }}</td><td>{{ i.minimum_stock_level }}</td><td>
<form method="post" action="{{ url_for('set_stock') }}" class="d-flex gap-2"><input type="hidden" name="id" value="{{ i._id }}">
<input type="number" min="0" name="qty" value="{{ i.current_stock }}" class="form-control form-control-sm" style="width:90px" aria-label="Stock for {{ i.sku }}">
<button class="btn btn-sm btn-outline-secondary">Save</button></form></td></tr>{% endfor %}</tbody></table>
<h2 class="h5">Orders in transit ({{ shown|length }} of {{ total }}; the rest are still Pending)</h2>
<div class="table-responsive"><table class="table table-sm align-middle"><thead><tr><th>PO</th><th>Customer / status</th><th>Container</th><th>Delivery due</th><th>Item</th></tr></thead><tbody>
{% for o in shown %}<tr><td>{{ o.order_number }}</td><td>
<form method="post" action="{{ url_for('set_order') }}" class="d-flex gap-2"><input type="hidden" name="id" value="{{ o._id }}">
<input name="customer" value="{{ o.customer_name }}" class="form-control form-control-sm" style="width:150px" aria-label="Customer for {{ o.order_number }}">
<select name="status" class="form-select form-select-sm" style="width:150px" aria-label="Status for {{ o.order_number }}">
{% for s in ORDER_STATUSES %}<option {{ 'selected' if s == o.status }}>{{ s }}</option>{% endfor %}</select>
<button class="btn btn-sm btn-outline-secondary">Save</button></form></td>
<td>{{ (o.shipment or {}).get('container_id', '') }}</td><td>{{ o.expected_delivery_date.strftime('%d %b') }}</td><td>{% for it in o['items'] %}{{ it.quantity }} x {{ it.sku }}{% endfor %}</td></tr>{% endfor %}</tbody></table></div>
<form method="post" action="{{ url_for('reset') }}"><button class="btn btn-outline-danger btn-sm">Reset data</button></form>"""

app = Flask(__name__)
app.secret_key = "dev-only-change-me"


def me():
    user = next((u for u in STATE["users"] if u["username"] == session.get("user", "ops")), None)
    return user or STATE["users"][0]


def page(tpl, **ctx):
    user = me()
    high = [e for e in listing(user) if e["priority"] == "High" and e["status"] != "Resolved"]
    mine = [e for e in high if e["responsible_user_id"] == user["_id"]]
    banner = (f"{len(mine)} high-priority exception(s) assigned to you." if mine else
              f"{len(high)} high-priority exception(s) are open." if high else "")
    ctx = {**ctx, "banner_url": url_for("index", priority="High", active=1, **({"mine": 1} if mine else {})),
           "me": user, "role_name": role_name(user), "users": STATE["users"], "banner": banner, "uname": uname,
           "related": related, "fmt": fmt, "can_run": role_name(user) == ROLE_OPS, "TYPES": TYPES,
           "STATUSES": STATUSES, "NEXT": NEXT, "ORDER_STATUSES": ORDER_STATUSES,
           "can_view_any": can(user, "view_exceptions")}
    return render_template_string(BASE, body=render_template_string(tpl, **ctx), **ctx)


@app.route("/")
def index():
    user = me()
    s, t = request.args.get("status") or None, request.args.get("type") or None
    pr = request.args.get("priority") or None
    active, mine = request.args.get("active") == "1", request.args.get("mine") == "1"
    if s not in (None, *STATUSES) or t not in (None, *TYPES) or pr not in (None, *RANK):
        abort(400)
    counts = {x: sum(1 for e in listing(user) if e["status"] == x) for x in STATUSES}
    return page(LIST, rows=listing(user, s, t, pr, active, mine), counts=counts, sel_s=s, sel_t=t,
                sel_p=pr, active=active, mine=mine)


@app.route("/as/<username>")
def login(username):
    if username == "system" or not any(u["username"] == username for u in STATE["users"]):
        abort(404)
    session["user"] = username
    return redirect(url_for("index"))


@app.route("/run", methods=["POST"])
def run():
    if role_name(me()) != ROLE_OPS:
        abort(403)
    flash(f"Detection finished: {detect()} new exception(s).", "success")
    return redirect(url_for("index"))


def _get(exc_id):
    e = next((x for x in STATE["exceptions"] if x["_id"] == exc_id and visible(x, me())), None)
    if e is None:
        abort(404)
    return e


@app.route("/exceptions/<exc_id>")
def detail(exc_id):
    owners = [u for u in STATE["users"] if u["is_active"] and can(u, "resolve_exceptions")]
    return page(DETAIL, e=_get(exc_id), owners=owners)


@app.route("/exceptions/<exc_id>/change", methods=["POST"])
def change(exc_id):
    e = _get(exc_id)
    try:
        add_follow_up(e, me(), request.form.get("to", ""), None, request.form.get("note"), request.form.get("owner") or None)
        flash("Exception updated.", "success")
    except RuleError as err:
        flash(str(err), "danger")
    return redirect(url_for("detail", exc_id=exc_id))


@app.route("/alerts")
def alerts():
    log = sorted(((e, f) for e in listing(me()) for f in e["follow_ups"] if f["action_taken"].startswith(ALERT_PREFIX)),
                 key=lambda x: x[1]["action_date"], reverse=True)
    return page(ALERTS, log=log)


# ---- agreed interface (Schema v1 document, section 3.3)
def _iso(v):
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(v, dict):
        return {k: _iso(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_iso(x) for x in v]
    return v


def _api_error(message, status):
    response = jsonify({"error": message})
    response.status_code = status
    return response


@app.route("/api/exceptions")
def api_exceptions():
    user = me()
    if not can(user, "view_exceptions"):
        return _api_error("Your role cannot view exceptions.", 403)
    status, etype = request.args.get("status") or None, request.args.get("type") or None
    if status not in (None, *STATUSES) or etype not in (None, *TYPES):
        return _api_error("Unknown status or type.", 400)
    return jsonify(_iso(listing(user, status, etype)))


@app.route("/api/exceptions/<exc_id>/follow-ups", methods=["POST"])
def api_follow_up(exc_id):
    user, body = me(), request.get_json(silent=True) or {}
    missing = [k for k in ("action_taken", "action_by", "status_after_action") if not body.get(k)]
    if missing:
        return _api_error(f"Missing: {', '.join(missing)}.", 400)
    if body["action_by"] != user["_id"]:
        return _api_error("action_by must be the logged-in user.", 403)
    e = next((x for x in STATE["exceptions"] if x["_id"] == exc_id and visible(x, user)), None)
    if e is None:
        return _api_error("Exception not found.", 404)
    try:
        # responsible_user_id is an optional extra input (needed to assign); it is not in the agreed interface
        add_follow_up(e, user, body["status_after_action"], body["action_taken"], body.get("notes"),
                      body.get("responsible_user_id"))
    except Forbidden as err:
        return _api_error(str(err), 403)
    except RuleError as err:
        return _api_error(str(err), 400)
    return jsonify(_iso(e))


@app.route("/api/dashboard/summary")
def api_summary():
    return jsonify(dashboard_summary())


# ---- source data editing (demo only)
@app.route("/data")
def data():
    shown = sorted((o for o in STATE["orders"] if o["status"] != "Pending"), key=lambda o: o["expected_delivery_date"])
    return page(DATA_PAGE, inv=STATE["inventory"], shown=shown, total=len(STATE["orders"]))


@app.route("/data/stock", methods=["POST"])
def set_stock():
    item, qty = by_id("inventory", request.form.get("id")), request.form.get("qty", "")
    if item is None or not qty.isdigit():
        flash("Enter a whole number of units, 0 or more.", "danger")
    else:
        item["current_stock"], item["updated_at"] = int(qty), clock()
        flash(f"{item['sku']} stock set to {qty}.", "success")
    return redirect(url_for("data"))


@app.route("/data/order", methods=["POST"])
def set_order():
    o, status = by_id("orders", request.form.get("id")), request.form.get("status")
    if o is None or status not in ORDER_STATUSES:
        flash("Unknown order or status.", "danger")
    else:
        o["status"], o["customer_name"], o["updated_at"] = status, request.form.get("customer", "").strip(), clock()
        flash(f"{o['order_number']} updated.", "success")
    return redirect(url_for("data"))


@app.route("/reset", methods=["POST"])
def reset():
    seed()
    detect()
    flash("Mock data reset and detection re-run.", "success")
    return redirect(url_for("index"))


seed()
detect()        # start with exceptions already detected so every page has something to show

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    print(f"Loaded {len(STATE['orders'])} orders and {len(STATE['inventory'])} products from {XLSX}")
    print("Products:", ", ".join(i["product_name"] for i in STATE["inventory"]))
    print(f"Open http://127.0.0.1:{port}")
    app.run(port=port, debug=False)
