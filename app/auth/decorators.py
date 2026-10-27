"""Reusable access control for every module."""
from functools import wraps

from flask import redirect, render_template, session, url_for

from .. import db, roles


def current_user():
    """The logged-in user, with role_name added, or None."""
    user_id = session.get("user_id")
    if user_id is None:
        return None
    user = db.get_user(user_id)
    if user is None or not user.get("is_active", True):
        session.clear()
        return None
    role = db.get_role(user.get("role_id"))
    return {**user, "role_name": role.get("role_name") if role else None}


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
            if user.get("role_name") not in allowed_roles:
                return render_template("403.html"), 403
            return view(*args, **kwargs)
        return wrapped
    return decorator


def capability_required(capability):
    """Allow the view only for roles that hold the given capability."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                return redirect(url_for("auth.login"))
            if not roles.role_has_capability(user.get("role_name"), capability):
                return render_template("403.html"), 403
            return view(*args, **kwargs)
        return wrapped
    return decorator
