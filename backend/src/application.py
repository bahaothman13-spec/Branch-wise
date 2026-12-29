"""Compose the API, repositories and browser UI in one place."""
from src.app import create_app as create_api_app


def create_app(config=None, *, with_mysql=True, serve_frontend=False):
    """Build a fresh app. UI/API checks can explicitly omit MySQL adapters."""
    app = create_api_app(config)
    if with_mysql:
        from src.integrations import install_integrated_mysql
        install_integrated_mysql(app)
    if serve_frontend:
        from src.web import web_bp
        app.register_blueprint(web_bp)
    return app

