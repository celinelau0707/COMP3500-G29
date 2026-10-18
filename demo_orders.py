"""Run ONLY the orders module on its own, for development and screenshots.

    python demo_orders.py

Web page:  http://127.0.0.1:5000/orders/
JSON API:  http://127.0.0.1:5000/api/orders
The real app (app.py / app factory) registers the two blueprints the same way.
"""
from flask import Flask
from app.orders import orders_bp, orders_pages_bp

app = Flask(__name__)
app.register_blueprint(orders_bp, url_prefix="/api/orders")
app.register_blueprint(orders_pages_bp, url_prefix="/orders")

if __name__ == "__main__":
    app.run(debug=True)