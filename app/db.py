"""Shared MongoDB connection and user/role data access.

One cached MongoDB client is used by the whole application. The connection is
created lazily so importing this module (or any module that imports it) does
not require the database to be reachable until the first query.
"""
import os
import re
import secrets
from datetime import datetime, timezone

from bson import ObjectId
from dotenv import load_dotenv
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import PyMongoError

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "").strip()
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "Schema")

_client = None
_database = None


def _db():
    """Create and cache the MongoDB database handle on first use."""
    global _client, _database
    if _client is None:
        if not MONGO_URI:
            raise RuntimeError("MONGO_URI is not set in your .env file.")
        _client = MongoClient(
            MONGO_URI,
            serverSelectionTimeoutMS=8000,
            tlsAllowInvalidCertificates=True,
        )
        _database = _client[MONGO_DB_NAME]
    return _database


def ping():
    """Ping the database and return the server response."""
    return _db().client.admin.command("ping")


def _collection(name):
    return _db()[name]


def _as_object_id(value):
    """Return value unchanged unless it is a string that parses as ObjectId."""
    if isinstance(value, str):
        try:
            return ObjectId(value)
        except Exception:
            pass
    return value


def now_iso():
    return datetime.now(timezone.utc).isoformat()


# ------------------------------------------------------------------ roles

def list_roles():
    return list(_collection("roles").find())


def get_role(role_id):
    for candidate in (role_id, _as_object_id(role_id)):
        role = _collection("roles").find_one({"_id": candidate})
        if role is not None:
            return role
    return None


# ------------------------------------------------------------------ users

def list_users():
    return list(_collection("users").find())


def get_user(user_id):
    for candidate in (user_id, _as_object_id(user_id)):
        user = _collection("users").find_one({"_id": candidate})
        if user is not None:
            return user
    return None


def find_user_by_username(username):
    wanted = (username or "").strip()
    if not wanted:
        return None
    pattern = "^" + re.escape(wanted) + "$"
    return _collection("users").find_one(
        {"username": {"$regex": pattern, "$options": "i"}}
    )


def create_user(username, email, full_name, password_hash, role_id, is_active=True):
    user = {
        "_id": secrets.token_hex(12),  # 24-character hex string
        "username": username,
        "email": email,
        "full_name": full_name,
        "password_hash": password_hash,
        "role_id": role_id,
        "is_active": is_active,
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    _collection("users").insert_one(user)
    return user


def update_user(user_id, **changes):
    """Update the allowed fields of one user and return the updated record."""
    user = get_user(user_id)
    if user is None:
        return None

    allowed = ("email", "full_name", "role_id", "is_active", "password_hash")
    update = {
        field: changes[field]
        for field in allowed
        if changes.get(field) is not None
    }
    if update:
        update["updated_at"] = now_iso()
        return _collection("users").find_one_and_update(
            {"_id": user["_id"]},
            {"$set": update},
            return_document=ReturnDocument.AFTER,
        )
    return user


def log_audit(event, actor_user_id=None, actor_name=None, details=None):
    """Append one entry to the audit trail.

    This is best-effort by design: authentication and business routes should
    keep working even if writing the audit record fails.
    """
    try:
        _collection("audit_logs").insert_one({
            "event": event,
            "actor_user_id": actor_user_id,
            "actor_name": actor_name,
            "details": details or {},
            "created_at": now_iso(),
        })
    except PyMongoError:
        pass


# Database handle reused across the app (inventory, orders, dashboard, ...).
db = _db()
