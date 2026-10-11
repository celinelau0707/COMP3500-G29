"""Landing page. Placeholder until the dashboard module replaces it."""
from flask import Blueprint, render_template

from ..auth.decorators import login_required

bp = Blueprint("main", __name__, template_folder="templates")


@bp.route("/")
@login_required
def home():
    return render_template("main/home.html")
