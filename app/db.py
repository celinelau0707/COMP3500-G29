"""Data access for users and roles.

Temporary JSON-backed store so the login module can be built before the
database is ready (allowed by the project's Database Dependency Rule).

Will need to be rewrite once MongoDB Schema and Connection done.
"""
import json
import os
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")


def _path(filename):
    return os.path.join(DATA_DIR, filename)


def _load(filename):
    with open(_path(filename), "r", encoding="utf-8") as handle:
        return json.load(handle)


def _save(filename, records):
    with open(_path(filename), "w", encoding="utf-8") as handle:
        json.dump(records, handle, indent=2)


def now_iso():
    return datetime.now(timezone.utc).isoformat()


# ------------------------------------------------------------------ roles

def list_roles():
    return _load("roles.json")


def get_role(role_id):
    for role in list_roles():
        if role["_id"] == role_id:
            return role
    return None


# ------------------------------------------------------------------ users

def list_users():
    return _load("users.json")


def get_user(user_id):
    for user in list_users():
        if user["_id"] == user_id:
            return user
    return None


def find_user_by_username(username):
    wanted = (username or "").strip().lower()
    for user in list_users():
        if user["username"].lower() == wanted:
            return user
    return None


def create_user(username, email, full_name, password_hash, role_id, is_active=True):
    users = list_users()
    user = {
        "_id": os.urandom(12).hex(),          # same shape as an ObjectId
        "username": username,
        "email": email,
        "full_name": full_name,
        "password_hash": password_hash,
        "role_id": role_id,
        "is_active": is_active,
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    users.append(user)
    _save("users.json", users)
    return user


def update_user(user_id, **changes):
    """Update the allowed fields of one user and return the updated record."""
    users = list_users()
    updated = None
    allowed = ("email", "full_name", "role_id", "is_active", "password_hash")
    for user in users:
        if user["_id"] == user_id:
            for field in allowed:
                if changes.get(field) is not None:
                    user[field] = changes[field]
            user["updated_at"] = now_iso()
            updated = user
    _save("users.json", users)
    return updated
