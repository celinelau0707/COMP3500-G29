"""Inventory management module"""
import os
import secrets
from datetime import datetime, timezone

from flask import Blueprint, render_template, request, redirect, url_for, flash
from pymongo import MongoClient
from dotenv import load_dotenv

from ..auth.decorators import login_required

load_dotenv()

bp = Blueprint("inventory", __name__, template_folder="templates")

client = MongoClient(
    os.getenv("MONGO_URI"),
    serverSelectionTimeoutMS=8000,
    tlsAllowInvalidCertificates=True,
)
db = client[os.getenv("MONGO_DB_NAME", "Lab7")]
inventory = db["inventory"]


def all_items():
    items = list(inventory.find())#mark the low stock
    for item in items:
        item["low_stock"] = item["current_stock"] < item["minimum_stock_level"]
    return items


@bp.route("/inventory/")
@login_required
def list_items():
    return render_template("inventory/list.html", items=all_items())


@bp.route("/inventory/add", methods=["GET", "POST"])
@login_required
def add_item():
    if request.method == "POST":
        now = datetime.now().isoformat()
        inventory.insert_one({
            "_id": secrets.token_hex(12),
            "sku": request.form["sku"],
            "product_name": request.form["product_name"],
            "current_stock": int(request.form["current_stock"]),
            "minimum_stock_level": int(request.form["minimum_stock_level"]),
            "location": request.form.get("location", ""),
            "created_at": now,
            "updated_at": now,
        })
        flash("Item added successfully", "success")
        return redirect(url_for("inventory.list_items"))
    return render_template("inventory/form.html", item=None)


@bp.route("/inventory/update/<item_id>", methods=["GET", "POST"])
@login_required
def update_item(item_id):
    item = inventory.find_one({"_id": item_id})
    if not item:
        flash("Item not found", "danger")
        return redirect(url_for("inventory.list_items"))
    if request.method == "POST":
        inventory.update_one(
            {"_id": item_id},
            {"$set": {
                "sku": request.form["sku"],
                "product_name": request.form["product_name"],
                "current_stock": int(request.form["current_stock"]),
                "minimum_stock_level": int(request.form["minimum_stock_level"]),
                "location": request.form.get("location", ""),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }},
        )
        flash("Item updated", "success")
        return redirect(url_for("inventory.list_items"))
    return render_template("inventory/form.html", item=item)
