"""Data access for users and roles.

Requires MONGO_URI (and optionally MONGO_DB_NAME) in the project `.env`.
"""
import os
import re
import secrets
from datetime import datetime, timezone
from urllib.parse import quote_plus

from dotenv import load_dotenv
from pymongo import MongoClient, ReturnDocument

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "")
MONGO_USERNAME = os.getenv("MONGO_USERNAME", "")
MONGO_PASSWORD = os.getenv("MONGO_PASSWORD", "")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "Schema")

_client = None
_database = None


def _connection_string():
    """Fill the MONGO_URI placeholders with the Atlas credentials."""
    if not MONGO_URI:
        raise RuntimeError("MONGO_URI is not set in your .env file.")
    return MONGO_URI % (quote_plus(MONGO_USERNAME), quote_plus(MONGO_PASSWORD))


def _db():
    """Create and cache the MongoDB database handle on first use."""
    global _client, _database
    if _client is None:
        _client = MongoClient(
            _connection_string(),
            serverSelectionTimeoutMS=8000,
            # Allow self-signed certificates.
            tlsAllowInvalidCertificates=True,
        )
        _database = _client[MONGO_DB_NAME]
    return _database


def _collection(name):
    return _db()[name]


def now_iso():
    return datetime.now(timezone.utc).isoformat()


# ------------------------------------------------------------------ roles

def list_roles():
    return list(_collection("roles").find())


def get_role(role_id):
    return _collection("roles").find_one({"_id": role_id})


# ------------------------------------------------------------------ users

def list_users():
    return list(_collection("users").find())


def get_user(user_id):
    return _collection("users").find_one({"_id": user_id})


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
    allowed = ("email", "full_name", "role_id", "is_active", "password_hash")
    update = {
        field: changes[field]
        for field in allowed
        if changes.get(field) is not None
    }
    if update:
        update["updated_at"] = now_iso()
        return _collection("users").find_one_and_update(
            {"_id": user_id},
            {"$set": update},
            return_document=ReturnDocument.AFTER,
        )
    return get_user(user_id)
