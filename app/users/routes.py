"""Administrator account management routes."""
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)
from werkzeug.security import generate_password_hash

from .. import db
from ..auth.decorators import current_user, role_required

bp = Blueprint("users", __name__, url_prefix="/admin/users", template_folder="templates")

ADMINISTRATOR = "System Administrator"
MIN_PASSWORD_LENGTH = 8


def filter_users(users, roles, query):
    """Return the accounts matching a search term.

    Matches the username, full name, email address or role name, so the
    administrator can find an account without knowing its exact username.
    """
    needle = (query or "").strip().lower()
    if not needle:
        return users

    role_names = {role["_id"]: role.get("role_name", "") for role in roles}
    return [
        user for user in users
        if needle in user.get("username", "").lower()
        or needle in user.get("full_name", "").lower()
        or needle in user.get("email", "").lower()
        or needle in role_names.get(user.get("role_id"), "").lower()
    ]


@bp.route("/")
@role_required(ADMINISTRATOR)
def list_users():
    query = request.args.get("q", "").strip()
    roles = db.list_roles()
    users = filter_users(db.list_users(), roles, query)
    return render_template("users/list.html", users=users, roles=roles, query=query,
                           active_page="users")


@bp.route("/new", methods=["GET", "POST"])
@role_required(ADMINISTRATOR)
def create_user():
    roles = db.list_roles()
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        full_name = request.form.get("full_name", "").strip()
        password = request.form.get("password", "")
        role_id = request.form.get("role_id", "")
        role = db.get_role(role_id) if role_id else None

        if not all([username, email, full_name, password, role_id]):
            flash("All fields are required.", "danger")
        elif len(password) < MIN_PASSWORD_LENGTH:
            flash(f"The password must be at least {MIN_PASSWORD_LENGTH} characters.", "danger")
        elif role is None:
            flash("The selected role is invalid.", "danger")
        elif db.find_user_by_username(username):
            flash("That username is already taken.", "danger")
        else:
            db.create_user(
                username=username,
                email=email,
                full_name=full_name,
                password_hash=generate_password_hash(password),
                role_id=role["_id"],
            )
            actor = current_user()
            db.log_audit(
                "user_created",
                actor_user_id=actor.get("_id"),
                actor_name=actor.get("full_name"),
                details={"username": username, "role_id": role["_id"]},
            )
            flash(f"Account created for {username}.", "success")
            return redirect(url_for("users.list_users"))

    return render_template("users/form.html", user=None, roles=roles, active_page="users")


@bp.route("/<user_id>/edit", methods=["GET", "POST"])
@role_required(ADMINISTRATOR)
def edit_user(user_id):
    user = db.get_user(user_id)
    if user is None:
        abort(404)

    roles = db.list_roles()
    if request.method == "POST":
        role = db.get_role(request.form.get("role_id", ""))
        if role is None:
            flash("The selected role is invalid.", "danger")
            return render_template("users/form.html", user=user, roles=roles, active_page="users")
        db.update_user(
            user_id,
            email=request.form.get("email", "").strip(),
            full_name=request.form.get("full_name", "").strip(),
            role_id=role["_id"],
            is_active=request.form.get("is_active") == "on",
        )
        actor = current_user()
        db.log_audit(
            "user_updated",
            actor_user_id=actor.get("_id"),
            actor_name=actor.get("full_name"),
            details={"username": user["username"], "is_active": request.form.get("is_active") == "on"},
        )
        flash("Account updated.", "success")
        return redirect(url_for("users.list_users"))

    return render_template("users/form.html", user=user, roles=roles, active_page="users")


@bp.route("/<user_id>/password", methods=["GET", "POST"])
@role_required(ADMINISTRATOR)
def set_password(user_id):
    """Set or reset another user's password."""
    user = db.get_user(user_id)
    if user is None:
        abort(404)

    if request.method == "POST":
        new_password = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")

        if len(new_password) < MIN_PASSWORD_LENGTH:
            flash(f"The password must be at least {MIN_PASSWORD_LENGTH} characters.", "danger")
        elif new_password != confirm:
            flash("The two passwords do not match.", "danger")
        else:
            db.update_user(user_id, password_hash=generate_password_hash(new_password))
            actor = current_user()
            db.log_audit(
                "user_password_set",
                actor_user_id=actor.get("_id"),
                actor_name=actor.get("full_name"),
                details={"username": user["username"]},
            )
            flash(f"Password set for {user['username']}.", "success")
            return redirect(url_for("users.list_users"))

    return render_template("users/password.html", user=user, active_page="users")
