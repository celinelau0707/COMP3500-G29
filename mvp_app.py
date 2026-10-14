"""Exception-management MVP. The mock data comes straight from mock_ship_DATA.xlsx.
    python mvp_app.py          then open http://127.0.0.1:5001
"""
import os
from datetime import datetime, time, timedelta
from functools import lru_cache

import pandas as pd
from flask import Flask, abort, flash, redirect, render_template_string, request, session, url_for

XLSX = os.environ.get("MOCK_XLSX") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "mock_ship_DATA.xlsx")
SHEET_REF_DATE = datetime(2025, 1, 10)    # the day in the spreadsheet that is treated as "today"
GRACE_HOURS = 24            # an order is delayed once it is this long past its expected arrival
HIGH_DELAY_DAYS = 7
HBL_WINDOW_DAYS = 3
TYPES = ("Low Inventory", "Delayed Order", "Data Quality")
STATUSES = ("Open", "Assigned", "In Progress", "Resolved", "Escalated")
NEXT = {"Open": ("Assigned", "Escalated"), "Assigned": ("In Progress", "Escalated"),
        "In Progress": ("Resolved", "Escalated"), "Escalated": ("Assigned", "In Progress"),
        "Resolved": ()}
ORDER_STATUSES = ("Pending", "Departed", "Customs On Hold", "Complete")
RANK = {"High": 0, "Medium": 1, "Low": 2}
POLICY = {"High": ("SMS alert", "In-app notification", "Push notification (Teams/Slack)"),
          "Medium": ("Email alert", "In-app notification"),
          "Low": ("Dashboard banner", "In-app notification")}
ESCALATION = ("SMS alert", "Push notification (Teams/Slack)", "In-app notification")
STATE = {}


def clock():
    """The current time. Tests replace this with a fixed time."""
    return datetime.now()


class RuleError(Exception):
    pass


STOCK = {"2MZWL9-REDS": (780, 500), "71XEEYP-YEW2X": (180, 400), "G862ELP-BLK1X": (320, 450),
         "TT26162445-DANL": (900, 450), "YP90Y0-BLMXXL": (520, 300)}
ROLES = [("role-ops", "Operations Manager", "Views everything and runs detection",
          ["exceptions.view.all", "exceptions.detect", "exceptions.assign", "exceptions.update"]),
         ("role-inv", "Inventory / Warehouse Staff", "Stock and inventory exceptions",
          ["exceptions.view.inventory", "exceptions.update"]),
         ("role-cs", "Customer Service Staff", "Order and delivery exceptions",
          ["exceptions.view.orders", "exceptions.update"]),
         ("role-adm", "System Administrator", "Accounts and access only", ["users.manage"])]
PEOPLE = [("u-ops", "ops", "Dana Cho", "role-ops"), ("u-inv", "inventory", "Kai Wong", "role-inv"),
          ("u-cs", "service", "Mina Lau", "role-cs"), ("u-adm", "admin", "Raj Patel", "role-adm")]


@lru_cache(maxsize=1)
def _sheet():
    if not os.path.exists(XLSX):
        raise SystemExit(f"Cannot find {XLSX}. Put mock_ship_DATA.xlsx next to mvp_app.py.")
    return pd.read_excel(XLSX)


def _ts(v):
    return None if pd.isna(v) else pd.Timestamp(v).to_pydatetime()


def select_orders(orders, now):
    """Pick a small, demo-friendly subset of the spreadsheet rows. Rules (de-duplicated):
    A. delayed (>24 h late): up to 2 per SKU, the most-late one plus a priority-1 one
    A2. one priority-4 order late by 7 days or less, so the delays include a Medium priority
    B. a near-miss: late by less than 24 h, to show the grace period
    C. every order whose PO number is shared with another order (data quality)
    D. a departed container due within 3 days with no house bill of lading (data quality)
    E. 3 departed containers due in the next 8 days (they turn late when the clock moves forward)
    F. the 3 next containers to depart (Pending)
    G. top up so every SKU has at least 3 orders, preferring containers still on the water
    Finally, any customer still missing gets its earliest order."""
    due = lambda o: o["expected_delivery_date"]
    late_h = lambda o: (now - due(o)).total_seconds() / 3600
    sku = lambda o: o["items"][0]["sku"]
    chosen = {}

    def add(o):
        chosen.setdefault(o["_id"], o)

    overdue = sorted((o for o in orders if late_h(o) > GRACE_HOURS), key=lambda o: -late_h(o))
    for k in sorted({sku(o) for o in overdue}):
        mine = [o for o in overdue if sku(o) == k]
        add(mine[0])
        p1 = next((o for o in mine if o["container_priority"] == 1), None)
        if p1:
            add(p1)
        elif len(mine) > 1:
            add(mine[1])
    medium = [o for o in overdue if o["container_priority"] == 4 and late_h(o) <= HIGH_DELAY_DAYS * 24]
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
        if o["status"] == "Departed" and not o["house_bill_of_lading"] and 0 <= d <= HBL_WINDOW_DAYS:
            add(o)
    departed = sorted((o for o in orders if o["status"] == "Departed" and late_h(o) <= 0), key=due)
    for o in [o for o in departed if (due(o) - now).days < 8 and o["_id"] not in chosen][:3]:
        add(o)
    for o in sorted((o for o in orders if o["status"] == "Pending"), key=lambda o: o["etd_origin"])[:3]:
        add(o)
    for k in sorted({sku(o) for o in orders}):
        spare = sorted((o for o in orders if sku(o) == k and o["_id"] not in chosen),
                       key=lambda o: (not (o["status"] == "Departed" and late_h(o) <= 0), due(o)))
        have = sum(1 for o in chosen.values() if sku(o) == k)
        for o in spare[:max(0, 3 - have)]:
            add(o)
    for value in {o["customer_name"] for o in orders} - {o["customer_name"] for o in chosen.values()}:
        add(next(o for o in sorted(orders, key=due) if o["customer_name"] == value))
    keep = sorted(chosen.values(), key=lambda o: (o["expected_delivery_date"], o["order_number"]))
    for n, o in enumerate(keep, 1):
        o["_id"] = f"ord-{n:03d}"
    return keep


def load_workbook_data():
    """Build the Schema v1 collections from the spreadsheet."""
    df = _sheet().copy()
    df["sku"] = df["Concatenate mtl + size"]
    ref = clock()
    shift = datetime.combine(ref.date(), time()) - SHEET_REF_DATE      # whole days
    stamp = ref - timedelta(days=60)
    roles = [{"_id": i, "role_name": n, "description": d, "permissions": list(p)} for i, n, d, p in ROLES]
    users = [{"_id": i, "username": u, "password_hash": "not-used-in-mvp", "email": f"{u}@example.com",
              "full_name": f, "role_id": r, "is_active": True, "created_at": stamp, "updated_at": stamp}
             for i, u, f, r in PEOPLE]
    items, ids, names = [], {}, {}
    for n, (k, g) in enumerate(df.groupby("sku"), 1):
        cur, mn = STOCK[k]
        ids[k], names[k] = f"inv-{n:02d}", str(g["Material Description"].iloc[0]).split(" / ")[0].strip()
        items.append({"_id": ids[k], "sku": k, "product_name": names[k],
                      "unit_price": round(float(g["Tot in Transit Amt"].sum() / g["Tot qty in Transit in PC"].sum()), 2),
                      "minimum_stock_level": mn, "current_stock": cur, "location": "WBPR",
                      "created_at": stamp, "updated_at": stamp})
    orders = []
    for n, row in enumerate(df.to_dict("records"), 1):
        etd, qty = _ts(row["ETD origin"]) + shift, int(row["Tot qty in Transit in PC"])
        hold = "hold" in str(row["Customs clearance status"]).lower()
        created = _ts(row["Receipts list date"]) + shift
        orders.append({
            "_id": f"ord-{n:03d}", "order_number": row["Purchase order"], "customer_name": row["Customer name"],
            "status": "Customs On Hold" if hold else ("Departed" if etd <= ref else "Pending"),
            "created_by": "u-cs", "expected_delivery_date": _ts(row["ETA Warehouse"]) + shift,
            "items": [{"sku": row["sku"], "product_name": names[row["sku"]], "quantity": qty,
                       "unit_price": round(float(row["Tot in Transit Amt"]) / qty, 2)}],
            "created_at": created, "updated_at": created,
            "container_id": row["Container ID"], "vessel_name": row["Vessel Name"], "etd_origin": etd,
            "port_of_entry": row["Port of Entry"], "container_priority": int(row["Container priority"]),
            "house_bill_of_lading": None if pd.isna(row["House bill of lading"]) else row["House bill of lading"]})
    return {"roles": roles, "users": users, "inventory_items": items, "orders": select_orders(orders, ref)}


def seed():
    raw = load_workbook_data()
    STATE.update(roles=raw["roles"], users=raw["users"], inventory=raw["inventory_items"],
                 orders=raw["orders"], exceptions=[], seq=0)


def by_id(coll, _id):
    return next((d for d in STATE[coll] if d["_id"] == _id), None)


def perms(user):
    return set(by_id("roles", user["role_id"])["permissions"])


def uname(uid):
    u = by_id("users", uid) if uid else None
    return u["full_name"] if u else "Unassigned"


def related(e):
    if e["related_order_id"]:
        return by_id("orders", e["related_order_id"])["order_number"]
    return by_id("inventory", e["related_inventory_item_id"])["sku"]


# ------------------------------------------------------------------ rules
def _late_hours(o):
    return (clock() - o["expected_delivery_date"]).total_seconds() / 3600


def _is_late(o):
    return o["status"] != "Complete" and _late_hours(o) > GRACE_HOURS


def _alert(e, to, channels):
    e["follow_ups"].append({"at": clock(), "by_user_id": None, "type": "alert",
                            "from_status": e["status"], "to_status": e["status"],
                            "note": f"Alert sent (simulated) via {', '.join(channels)} to {to}."})


def _new(etype, prio, role_id, impact, action, order=None, item=None):
    now = clock()
    return {"exception_type": etype, "related_order_id": order, "related_inventory_item_id": item,
            "priority": prio, "status": "Open", "responsible_user_id": None, "responsible_role_id": role_id,
            "suggested_action": action, "created_at": now, "updated_at": now,
            "follow_ups": [{"at": now, "by_user_id": None, "type": "detected", "from_status": None,
                            "to_status": "Open", "note": impact}]}


def detect():
    """Run every rule, store new exceptions, queue alerts. Returns the number created."""
    now, orders, found = clock(), STATE["orders"], []
    skus = {i["sku"] for i in STATE["inventory"]}
    inbound = {}
    for o in orders:
        if o["status"] != "Complete":
            for it in o["items"]:
                inbound.setdefault(it["sku"], []).append(o)
    for i in STATE["inventory"]:
        cur, mn = i["current_stock"], i["minimum_stock_level"]
        if cur >= mn:
            continue
        ib = inbound.get(i["sku"], [])
        units = sum(it["quantity"] for o in ib for it in o["items"] if it["sku"] == i["sku"])
        late = [o for o in ib if _is_late(o)]
        shown = ", ".join(f"{o['order_number']} ({o['container_id']})" for o in late[:3])
        more = f" and {len(late) - 3} more" if len(late) > 3 else ""
        impact = (f"{i['product_name']} ({i['sku']}) has {cur} units against a minimum of {mn}. "
                  f"{len(ib)} inbound order(s) carry {units} units; "
                  + (f"{len(late)} already overdue: {shown}{more}." if late else "none are overdue."))
        action = f"Restock at least {mn - cur} units."
        if late:
            action += " Chase the overdue containers first."
        found.append(_new("Low Inventory", "High" if cur <= mn / 2 or late else "Medium", "role-inv",
                          impact, action, item=i["_id"]))
    for o in orders:
        line = o["items"][0] if o["items"] else None
        if _is_late(o):
            days = _late_hours(o) / 24
            item = next((i for i in STATE["inventory"] if line and i["sku"] == line["sku"]), None)
            low = item and item["current_stock"] < item["minimum_stock_level"]
            what = f"{line['quantity']} x {line['sku']}" if line else "no items"
            impact = (f"Order {o['order_number']} for {o['customer_name'] or 'an unnamed customer'} "
                      f"(container {o['container_id']}, {what}) is {days:.1f} days past its expected "
                      f"warehouse arrival on {o['expected_delivery_date']:%d %b}. "
                      + (f"{line['sku']} is already below its minimum stock." if low else "Stock for this item is not yet below minimum."))
            action = ("Contact the customs broker and give the customer a new date."
                      if o["status"] == "Customs On Hold" else
                      f"Ask the carrier where {o['vessel_name']} is and give {o['customer_name'] or 'the customer'} a new arrival date.")
            found.append(_new("Delayed Order", "High" if o["container_priority"] == 1 or days > HIGH_DELAY_DAYS
                              else "Medium", "role-cs", impact, action, order=o["_id"]))
        problems, actions = [], []
        same = [x for x in orders if x["order_number"] == o["order_number"] and x["_id"] != o["_id"]]
        if same:
            problems.append(f"PO number is also used by {', '.join(x['customer_name'] or 'an unnamed customer' for x in same)}")
            actions.append("Confirm which customer owns this PO and correct the other record.")
        if not (o["customer_name"] or "").strip():
            problems.append("customer name is missing")
            actions.append("Fill in the customer name.")
        if not o["items"]:
            problems.append("it has no items")
        bad = [it["sku"] for it in o["items"] if it["sku"] not in skus or it["quantity"] <= 0]
        if bad:
            problems.append(f"item line is invalid or SKU unknown: {', '.join(bad)}")
        if o["expected_delivery_date"] < o["etd_origin"]:
            problems.append("expected arrival is earlier than departure")
        due_in = (o["expected_delivery_date"] - now).total_seconds() / 86400
        if o["status"] == "Departed" and not o["house_bill_of_lading"] and 0 <= due_in <= HBL_WINDOW_DAYS:
            problems.append(f"container {o['container_id']} is due in {due_in:.1f} days with no house bill of lading")
            actions.append("Request the house bill of lading from the carrier; customs needs it.")
        if problems:
            found.append(_new("Data Quality", "Medium", "role-cs", f"Order {o['order_number']}: "
                              + "; ".join(problems) + ".", " ".join(actions) or "Correct the record, then run detection again.",
                              order=o["_id"]))
    created = 0
    for e in found:
        if any(x["exception_type"] == e["exception_type"] and x["related_order_id"] == e["related_order_id"]
               and x["related_inventory_item_id"] == e["related_inventory_item_id"]
               and x["status"] != "Resolved" for x in STATE["exceptions"]):
            continue
        STATE["seq"] += 1
        e["_id"] = f"ex-{STATE['seq']:03d}"
        _alert(e, by_id("roles", e["responsible_role_id"])["role_name"] + " team", POLICY[e["priority"]])
        STATE["exceptions"].append(e)
        created += 1
    return created


def visible(e, user):
    p = perms(user)
    return ("exceptions.view.all" in p
            or ("exceptions.view.inventory" in p and e["related_inventory_item_id"] is not None)
            or ("exceptions.view.orders" in p and e["related_order_id"] is not None))


def listing(user, status=None, etype=None, priority=None, active=False, mine=False):
    rows = [e for e in STATE["exceptions"] if visible(e, user)
            and (not status or e["status"] == status) and (not etype or e["exception_type"] == etype)
            and (not priority or e["priority"] == priority)
            and (not active or e["status"] != "Resolved")
            and (not mine or e["responsible_user_id"] == user["_id"])]
    return sorted(rows, key=lambda e: (e["status"] == "Resolved", RANK[e["priority"]], e["_id"]))


def transition(e, to, actor, owner_id=None, note=""):
    p = perms(actor)
    if to not in NEXT[e["status"]]:
        raise RuleError(f"Cannot move from {e['status']} to {to}.")
    if "exceptions.update" not in p or (to == "Assigned" and "exceptions.assign" not in p):
        raise RuleError("Your role cannot make this change." if to != "Assigned"
                        else "Only an Operations Manager can assign exceptions.")
    note = (note or "").strip()
    owner = by_id("users", owner_id) if owner_id else by_id("users", e["responsible_user_id"])
    if owner_id and (owner is None or not owner["is_active"] or "exceptions.update" not in perms(owner)):
        raise RuleError("That user cannot own exceptions.")
    if to == "Escalated":
        owner = next(u for u in STATE["users"] if u["is_active"] and "exceptions.assign" in perms(u))
    elif to in ("Assigned", "In Progress") and owner is None:
        raise RuleError("Choose a responsible user first.")
    if to == "Resolved" and not note:
        raise RuleError("Add resolution notes before resolving.")
    now = clock()
    e["follow_ups"].append({"at": now, "by_user_id": actor["_id"], "type": "status_change",
                            "from_status": e["status"], "to_status": to,
                            "responsible_user_id": owner["_id"] if owner else None, "note": note})
    e["status"], e["updated_at"] = to, now
    if owner:
        e["responsible_user_id"], e["responsible_role_id"] = owner["_id"], owner["role_id"]
    if to == "Assigned":
        _alert(e, owner["full_name"], POLICY[e["priority"]])
    elif to == "Escalated":
        _alert(e, owner["full_name"], ESCALATION)


# ------------------------------------------------------------------ pages
BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Exception desk</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
</head><body class="container py-4">
<nav class="d-flex flex-wrap gap-3 align-items-center mb-3 border-bottom pb-2">
 <strong>Exception desk</strong><a href="{{ url_for('index') }}">Exceptions</a>
 <a href="{{ url_for('alerts') }}">Alerts</a><a href="{{ url_for('data') }}">Source data</a>
 <span class="ms-auto small text-muted">{{ me.full_name }} ({{ role_name }})</span>
 {% for u in users %}<a class="small" href="{{ url_for('login', username=u.username) }}">{{ u.username }}</a>{% endfor %}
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
<div class="border-start border-3 ps-3 mb-3"><p class="mb-1"><strong>What is affected.</strong> {{ e.follow_ups[0].note }}</p>
<p class="mb-0"><strong>Suggested action.</strong> {{ e.suggested_action }}</p></div>
{% if NEXT[e.status] %}<form method="post" action="{{ url_for('change', exc_id=e._id) }}" class="mb-4">
<label class="form-label" for="owner">Responsible user</label>
<select id="owner" name="owner" class="form-select mb-2"><option value="">Keep current</option>
{% for u in owners %}<option value="{{ u._id }}">{{ u.full_name }}</option>{% endfor %}</select>
<label class="form-label" for="note">Note (required to resolve)</label>
<textarea id="note" name="note" class="form-control mb-2" rows="2"></textarea>
{% for s in NEXT[e.status] %}<button class="btn btn-{{ 'outline-danger' if s == 'Escalated' else 'primary' }}" name="to" value="{{ s }}">{{ 'Escalate' if s == 'Escalated' else 'Mark ' ~ s.lower() }}</button> {% endfor %}
</form>{% else %}<p class="text-muted">Resolved. No further changes.</p>{% endif %}
<h2 class="h5">Follow-up history</h2><ul class="list-group">{% for f in e.follow_ups|reverse %}
<li class="list-group-item"><span class="small text-muted">{{ f.at.strftime('%d %b %Y %H:%M') }} | {{ uname(f.by_user_id) if f.by_user_id else 'System' }}</span><br>
{% if f.type == 'alert' %}{{ f.note }}{% elif f.type == 'detected' %}Detected by rule check{% else %}{{ f.from_status }} to {{ f.to_status }}{% if f.note %}: {{ f.note }}{% endif %}{% endif %}</li>{% endfor %}</ul>"""

ALERTS = """
<h1 class="h3">Alerts </h1>
<p class="text-muted">Alerts are recorded in each exception's follow-up history</p>
<h2 class="h5 mt-4">Alert log</h2>
{% if log %}<table class="table table-sm"><thead><tr><th>Time</th><th>Exception</th><th>Priority</th><th>Message</th></tr></thead><tbody>
{% for at, e, f in log %}<tr><td>{{ at.strftime('%d %b %H:%M') }}</td><td><a href="{{ url_for('detail', exc_id=e._id) }}">{{ related(e) }}</a></td><td>{{ e.priority }}</td><td>{{ f.note }}</td></tr>{% endfor %}
</tbody></table>{% else %}<p class="text-muted">No alerts yet.</p>{% endif %}"""

DATA_PAGE = """
<h1 class="h3">Source data (from mock_ship_DATA.xlsx)</h1>
<p class="text-muted">Change a value, then run detection to see how the rules react.</p>
<h2 class="h5">Inventory</h2><table class="table table-sm align-middle"><thead><tr><th>SKU</th><th>Item</th><th>Minimum</th><th>On hand</th></tr></thead><tbody>
{% for i in inv %}<tr><td>{{ i.sku }}</td><td>{{ i.product_name }}</td><td>{{ i.minimum_stock_level }}</td><td>
<form method="post" action="{{ url_for('set_stock') }}" class="d-flex gap-2"><input type="hidden" name="id" value="{{ i._id }}">
<input type="number" min="0" name="qty" value="{{ i.current_stock }}" class="form-control form-control-sm" style="width:90px" aria-label="Stock for {{ i.sku }}">
<button class="btn btn-sm btn-outline-secondary">Save</button></form></td></tr>{% endfor %}</tbody></table>
<h2 class="h5">Orders in transit ({{ shown|length }} of {{ total }}; the rest are still Pending)</h2>
<div class="table-responsive"><table class="table table-sm align-middle"><thead><tr><th>PO</th><th>Customer / status</th><th>Container</th><th>Arrival due</th><th>Item</th></tr></thead><tbody>
{% for o in shown %}<tr><td>{{ o.order_number }}</td><td>
<form method="post" action="{{ url_for('set_order') }}" class="d-flex gap-2"><input type="hidden" name="id" value="{{ o._id }}">
<input name="customer" value="{{ o.customer_name }}" class="form-control form-control-sm" style="width:150px" aria-label="Customer for {{ o.order_number }}">
<select name="status" class="form-select form-select-sm" style="width:150px" aria-label="Status for {{ o.order_number }}">
{% for s in ORDER_STATUSES %}<option {{ 'selected' if s == o.status }}>{{ s }}</option>{% endfor %}</select>
<button class="btn btn-sm btn-outline-secondary">Save</button></form></td>
<td>{{ o.container_id }}</td><td>{{ o.expected_delivery_date.strftime('%d %b') }}</td><td>{% for it in o['items'] %}{{ it.quantity }} x {{ it.sku }}{% endfor %}</td></tr>{% endfor %}</tbody></table></div>
<form method="post" action="{{ url_for('reset') }}"><button class="btn btn-outline-danger btn-sm">Reset data</button></form>"""

app = Flask(__name__)
app.secret_key = "dev-only-change-me"


def me():
    user = next((u for u in STATE["users"] if u["username"] == session.get("user", "ops")), None)
    return user or STATE["users"][0]


def page(tpl, **ctx):
    user = me()
    p = perms(user)
    high = [e for e in listing(user) if e["priority"] == "High" and e["status"] not in ("Resolved",)]
    mine = [e for e in high if e["responsible_user_id"] == user["_id"]]
    banner = (f"{len(mine)} high-priority exception(s) assigned to you." if mine else
              f"{len(high)} high-priority exception(s) are open." if high else "")
    banner_url = url_for("index", priority="High", active=1, **({"mine": 1} if mine else {}))
    ctx = {**ctx, "banner_url": banner_url, "me": user, "role_name": by_id("roles", user["role_id"])["role_name"],
           "users": STATE["users"], "banner": banner, "uname": uname, "related": related,
           "can_run": "exceptions.detect" in p, "TYPES": TYPES, "STATUSES": STATUSES, "NEXT": NEXT,
           "ORDER_STATUSES": ORDER_STATUSES,
           "can_view_any": any(k.startswith("exceptions.view") for k in p)}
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
    if not any(u["username"] == username for u in STATE["users"]):
        abort(404)
    session["user"] = username
    return redirect(url_for("index"))


@app.route("/run", methods=["POST"])
def run():
    if "exceptions.detect" not in perms(me()):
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
    owners = [u for u in STATE["users"] if u["is_active"] and "exceptions.update" in perms(u)]
    return page(DETAIL, e=_get(exc_id), owners=owners)


@app.route("/exceptions/<exc_id>/change", methods=["POST"])
def change(exc_id):
    e = _get(exc_id)
    try:
        transition(e, request.form.get("to", ""), me(), request.form.get("owner") or None, request.form.get("note"))
        flash("Exception updated.", "success")
    except RuleError as err:
        flash(str(err), "danger")
    return redirect(url_for("detail", exc_id=exc_id))


@app.route("/alerts")
def alerts():
    user = me()
    log = sorted(((f["at"], e, f) for e in listing(user) for f in e["follow_ups"] if f["type"] == "alert"),
                 key=lambda x: x[0], reverse=True)
    return page(ALERTS, log=log)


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
    port = int(os.environ.get("PORT", 5001))      # 5001, so an old copy still running on 5000 cannot be mistaken for this one
    print(f"Loaded {len(STATE['orders'])} orders and {len(STATE['inventory'])} products from {XLSX}")
    print("Products:", ", ".join(i["product_name"] for i in STATE["inventory"]))
    print(f"Open http://127.0.0.1:{port}")
    app.run(port=port, debug=False)
