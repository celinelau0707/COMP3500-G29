from datetime import datetime
from flask import Flask, render_template, abort
from dashboard_mvp import get_dashboard_data

app = Flask(__name__)

@app.route("/")
def home():
    return dashboard()

@app.route("/dashboard")
def dashboard():
    data = get_dashboard_data()
    return render_template(
        "dashboard.html",
        data=data,
        last_refreshed=datetime.now().strftime(
            "%d %b %Y %I:%M %p"
        ),
        current_user_name="Chris Wong",
        current_user_role="Operations Manager")

@app.route("/exceptions/<exception_type>")
def exceptions_page(exception_type):
    allowed_types = {
        "delayed_order",
        "low_inventory",
        "data_quality"
    }

    if exception_type not in allowed_types:
        abort(404)

    # Temporary placeholder until the exception page is integrated.
    return (
        f"Exception page: "
        f"{exception_type.replace('_',' ').title()}"
    )

if __name__ == "__main__":
    app.run(debug=True)

