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

        if user is None or not user["is_active"]:
            flash("Invalid username or password.")
        elif not check_password_hash(user["password_hash"], password):
            flash("Invalid username or password.")
        else:
            role = db.get_role(user["role_id"])
            session.clear()
            session["user_id"] = user["_id"]
            session["full_name"] = user["full_name"]
            session["role_name"] = role["role_name"]
            return redirect(url_for("main.home"))

    return render_template("auth/login.html")


@bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect(url_for("auth.login"))
