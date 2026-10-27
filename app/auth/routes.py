"""Login and logout routes."""
from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash

from .. import db

bp = Blueprint("auth", __name__, template_folder="templates")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = db.find_user_by_username(username)

        if user is None or not user.get("is_active"):
            flash("Invalid username or password.", "danger")
        elif not check_password_hash(user.get("password_hash", ""), password):
            flash("Invalid username or password.", "danger")
        else:
            role = db.get_role(user.get("role_id"))
            session.clear()
            session["user_id"] = str(user["_id"])
            session["full_name"] = user.get("full_name", "")
            session["role_name"] = role.get("role_name") if role else "Unknown"
            return redirect(url_for("dashboard"))

    return render_template("auth/login.html")


@bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
