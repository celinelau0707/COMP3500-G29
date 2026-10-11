"""Create sample roles and users so the login system can be built before
the MongoDB database is ready.

The project's Database Dependency Rule allows mock/sample data at this
stage. Run once from the project root:  python scripts/seed_data.py

Re-running it resets data/users.json and data/roles.json.
"""
import json
import os

from werkzeug.security import generate_password_hash

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

# Development-only password shared by all four sample accounts.
DEV_PASSWORD = "Password123"


def new_id(seed):
    """24-character hex string, the same shape as a MongoDB ObjectId."""
    return f"{seed:024x}"


ROLES = [
    {
        "_id": new_id(1),
        "role_name": "System Administrator",
        "description": "Manages user accounts, roles and access.",
        "permissions": ["manage_users"],
    },
    {
        "_id": new_id(2),
        "role_name": "Operations Manager",
        "description": "Views and monitors all major functions.",
        "permissions": ["view_inventory", "manage_orders", "view_exceptions"],
    },
    {
        "_id": new_id(3),
        "role_name": "Inventory Staff",
        "description": "Adds and updates stock, views inventory.",
        "permissions": ["view_inventory", "update_stock"],
    },
    {
        "_id": new_id(4),
        "role_name": "Customer Service Staff",
        "description": "Creates, updates and tracks orders.",
        "permissions": ["view_orders", "manage_orders"],
    },
]

ACCOUNTS = [
    ("admin", "admin@example.com", "Admin User", ROLES[0]["_id"]),
    ("ops", "ops@example.com", "Operations Manager", ROLES[1]["_id"]),
    ("inventory", "inventory@example.com", "Warehouse Staff", ROLES[2]["_id"]),
    ("service", "service@example.com", "Customer Service Staff", ROLES[3]["_id"]),
]


def main():
    os.makedirs(DATA_DIR, exist_ok=True)

    with open(os.path.join(DATA_DIR, "roles.json"), "w", encoding="utf-8") as handle:
        json.dump(ROLES, handle, indent=2)

    users = []
    for index, (username, email, full_name, role_id) in enumerate(ACCOUNTS, start=100):
        users.append({
            "_id": new_id(index),
            "username": username,
            "email": email,
            "full_name": full_name,
            "password_hash": generate_password_hash(DEV_PASSWORD),
            "role_id": role_id,
            "is_active": True,
            "created_at": "2026-10-10T00:00:00Z",
            "updated_at": "2026-10-10T00:00:00Z",
        })

    with open(os.path.join(DATA_DIR, "users.json"), "w", encoding="utf-8") as handle:
        json.dump(users, handle, indent=2)

    print(f"Wrote {len(users)} users and {len(ROLES)} roles to {DATA_DIR}")
    print(f"Development password for every account: {DEV_PASSWORD}")


if __name__ == "__main__":
    main()
