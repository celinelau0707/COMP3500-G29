"""Run ONLY the orders module on its own, for development and screenshots.

    python demo_orders.py

Web page:  http://127.0.0.1:5000/orders/
JSON API:  http://127.0.0.1:5000/api/orders

Data source:
  * No MONGO_URI in .env  -> mock data in memory (resets on restart)
  * MONGO_URI in .env     -> the real MongoDB database
The real main app (app factory) registers the same blueprints and calls
init_mongo_storage(db) in the same way.
"""
import os
import sys

from flask import Flask

from app.orders import init_mongo_storage, orders_bp, orders_pages_bp

try:
    from dotenv import load_dotenv
    load_dotenv()          # reads the git-ignored .env file
except ImportError:
    pass

app = Flask(__name__)
app.register_blueprint(orders_bp, url_prefix="/api/orders")
app.register_blueprint(orders_pages_bp, url_prefix="/orders")


def connect_database():
    uri = os.getenv("MONGO_URI")
    db_name = os.getenv("MONGO_DB_NAME", "Schema")

    if not uri:
        print("*** MONGO_URI is not set: using MOCK DATA in memory. ***")
        return

    from pymongo import MongoClient

    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
    except Exception as error:       # wrong password, IP not allowed, no internet...
        sys.exit(f"Could not connect to MongoDB ({error.__class__.__name__}). "
                 "Check MONGO_URI in .env and the Atlas network access list.")

    init_mongo_storage(client[db_name])
    print(f"*** Connected to MongoDB database '{db_name}'. ***")


if __name__ == "__main__":
    connect_database()
    app.run(debug=True, use_reloader=False)
