"""Wire existing MySQL repositories and feature routes into a fresh API app.

Adapters retain their development restrictions until production persistence and
shared login rate limiting have been validated. This module never creates tables.
"""
from src.repositories.mysql.mysql_auth_adapter import install_local_mysql_auth
from src.repositories.mysql.mysql_branch_adapter import install_local_mysql_branches
from src.repositories.mysql.mysql_user_adapter import install_local_mysql_users
from src.repositories.mysql.mysql_business_adapter import install_local_mysql_business_settings
from src.repositories.mysql.mysql_catalog_adapter import install_local_mysql_catalog
from src.api.mysql.mysql_commerce_routes import commerce_bp
from src.repositories.mysql.mysql_operations_adapter import install_local_mysql_operations
from src.api.mysql.mysql_transfer_routes import transfers_bp
from src.api.mysql.mysql_analytics_routes import analytics_bp
from src.api.mysql.mysql_ai_reports_routes import ai_reports_bp


def install_integrated_mysql(app):
    """Install adapters in dependency order without creating schema."""
    install_local_mysql_auth(app)
    install_local_mysql_branches(app)
    install_local_mysql_users(app)
    install_local_mysql_business_settings(app)
    install_local_mysql_catalog(app)
    app.register_blueprint(commerce_bp)
    install_local_mysql_operations(app)
    app.register_blueprint(transfers_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(ai_reports_bp)
    return app

