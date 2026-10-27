"""Inventory management module"""
import os
import secrets
from datetime import datetime, timezone

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from pymongo import MongoClient
from dotenv import load_dotenv

from ..auth.decorators import capability_required

load_dotenv()

bp = Blueprint("inventory", __name__, template_folder="templates")

client = MongoClient(
    os.getenv("MONGO_URI"),
    serverSelectionTimeoutMS=8000,
    tlsAllowInvalidCertificates=True,
)
db = client[os.getenv("MONGO_DB_NAME", "Schema")]
inventory = db["inventory"]


def all_items():
    items = list(inventory.find())
    for item in items:
        item["low_stock"] = item["current_stock"] < item["minimum_stock_level"]
    return items


@bp.route("/inventory/")
@capability_required("view_inventory")
def list_items():
    # Retrieve search query and filter status from URL parameters
    search_query = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "all")

    # Fetch all items from database
    raw_items = list(inventory.find())
    filtered_items = []

    total_items = len(raw_items)
    total_stock=0
    low_stock_count=0
    out_of_stock_count=0


    for item in raw_items:
        stock = int(item.get("current_stock",0))
        min_stock = int(item.get("minimum_stock_level",0))

        # Determine stock condition flags
        item["is_out_of_stock"] = (stock == 0)
        item["is_low_stock"] = (0 < stock <= min_stock)

        total_stock += stock
        if item ["is_out_of_stock"]:
            out_of_stock_count +=1
        elif item ["is_low_stock"]:
            low_stock_count+=1

        # Apply SKU search filter
        if search_query and search_query.lower() not in item.get("sku", "").lower():
            continue

        # Apply stock status filter
        if status_filter == "low_stock" and not item["is_low_stock"]:
            continue
        elif status_filter == "out_of_stock" and not item["is_out_of_stock"]:
            continue

        filtered_items.append(item)
        
    return render_template("inventory/list.html", 
                           items=filtered_items,
                           search_query=search_query,
                           status_filter=status_filter, 
                           active_page='inventory',
                           total_items=total_items,
                           total_stock=total_stock,
                           low_stock_count=low_stock_count,
                           out_of_stock_count=out_of_stock_count) 
                            


@bp.route("/inventory/add", methods=["GET", "POST"])
@capability_required("view_inventory")
def add_item():
    if request.method == "POST":
        try:
            sku_input = request.form["sku"].strip().upper()
            existing_item = inventory.find_one({"sku": {"$regex": f"^{sku_input}$", "$options": "i"}})
            if existing_item:
                flash(f"Error: SKU '{sku_input}' already exists!", "danger")
                return redirect(url_for("inventory.add_item"))
                
            now = datetime.now().isoformat()
            inventory.insert_one({
                "_id": secrets.token_hex(12),
                "sku": sku_input, 
                "product_name": request.form["product_name"],
                "current_stock": int(request.form["current_stock"]),
                "minimum_stock_level": int(request.form["minimum_stock_level"]),
                "location": request.form.get("location", ""),
                "created_at": now,
                "updated_at": now,
            })
            flash("Item added successfully", "success")
            return redirect(url_for("inventory.list_items"))
        except ValueError:
            flash("Please enter valid number for stock", "danger")
            return redirect(url_for("inventory.add_item"))
            
    return render_template("inventory/form.html", item=None)
        

@bp.route("/inventory/update/<item_id>", methods=["GET", "POST"])
@capability_required("view_inventory")
def update_item(item_id):
    item = inventory.find_one({"_id": item_id})
    if not item:
        flash("Item not found", "danger")
        return redirect(url_for("inventory.list_items"))
        
    if request.method == "POST":
        try:
            sku_input = request.form["sku"].strip().upper()
            
            existing_item = inventory.find_one({"sku": {"$regex": f"^{sku_input}$", "$options": "i"}, "_id": {"$ne": item_id}})
            if existing_item:
                flash(f"Error: SKU '{sku_input}' is already used by another item!", "danger")
                return redirect(url_for("inventory.update_item", item_id=item_id))
                
            inventory.update_one(
                {"_id": item_id},
                {"$set": {
                    "sku": sku_input,
                    "product_name": request.form["product_name"],
                    "current_stock": int(request.form["current_stock"]),
                    "minimum_stock_level": int(request.form["minimum_stock_level"]),
                    "location": request.form.get("location", ""),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }},
            )
            flash("Item updated", "success")
            return redirect(url_for("inventory.list_items"))
        except ValueError:
            flash("Please enter valid number of stock", "danger")
            return redirect(url_for("inventory.update_item", item_id=item_id))
            
    return render_template("inventory/form.html", item=item)
@bp.route("/inventory/delete/<item_id>", methods=["POST"])
@capability_required("view_inventory")
def delete_item (item_id):
    result=inventory.delete_one({"_id": item_id})
    if result.deleted_count>0:
        flash("Deleted successfully","success")
    else:
        flash("Item not found","danger")
    return redirect(url_for("inventory.list_items"))
@bp.route("/inventory/api",methods=["GET"])
@capability_required("view_inventory")
def inventory_api():
    items=list(inventory.find())
    for item in items:
        item["_id"]=str(item["_id"])
        item["low_stock"]=int (item.get("current_stock",0))<int(item.get("minimum_stock_level",0))
    return jsonify({
        "status":"success",
        "data":items
    })
