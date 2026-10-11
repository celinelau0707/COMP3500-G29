from flask import Flask


def create_app():
    """
    Shared file. Adding a module means adding one import and one
    register_blueprint line here.
    """
    app = Flask(__name__)
    app.config.from_object("config.Config")

    from .auth.decorators import current_user
    from .auth.routes import bp as auth_bp
    from .main.routes import bp as main_bp
    from .users.routes import bp as users_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)

    @app.context_processor
    def inject_access_helpers():
        """Make the logged-in user and a role check available to templates.

        In a template:
            {{ current_user['full_name'] }}
            {% if has_role('System Administrator') %} ... {% endif %}

        This mirrors role_required() on the Python side, so templates and
        routes agree about who sees what.
        """
        user = current_user()

        def has_role(*roles):
            return user is not None and user["role_name"] in roles

        return {"current_user": user, "has_role": has_role}

    return app
