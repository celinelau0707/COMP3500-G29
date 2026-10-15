"""Run ONLY the orders module on its own, for development and screenshots.

    python demo_orders.py

Then open http://127.0.0.1:5000/orders/manage
The real app (app.py / app factory) will register orders_bp the same way.
"""
from flask import Flask
from app.orders import orders_bp

app = Flask(__name__)
app.register_blueprint(orders_bp, url_prefix="/orders")

if __name__ == "__main__":
    app.run(debug=True)