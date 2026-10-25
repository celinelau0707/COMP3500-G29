"""Reusable access control for every module.

    from app.auth.decorators import current_user, login_required, role_required

    @bp.route("/inventory")
    @login_required
    @role_required("Inventory Staff", "Operations Manager")
    def view_inventory():
        user = current_user()
        ...
"""
from functools import wraps

from flask import redirect, render_template, session, url_for

from .. import db


def current_user():
    """The logged-in user, with role_name added, or None."""
    user_id = session.get("user_id")
    if user_id is None:
        return None
    user = db.get_user(user_id)
    if user is None or not user.get("is_active", True):
        session.clear()
        return None
    role = db.get_role(user["role_id"])
    return {**user, "role_name": role["role_name"] if role else None}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(*allowed_roles):
    """Allow the view only for the listed role names."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                return redirect(url_for("auth.login"))
            if user["role_name"] not in allowed_roles:
                return render_template("403.html"), 403
            return view(*args, **kwargs)
        return wrapped
    return decorator
