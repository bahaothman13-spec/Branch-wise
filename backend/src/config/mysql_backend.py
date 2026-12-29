"""Validate the configured MySQL database without hardcoding host or schema."""
from sqlalchemy.engine import make_url


def require_mysql_backend(app):
    url = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if url.drivername != "mysql+mysqlconnector" or not url.database:
        raise ValueError("MySQL adapters require a configured MySQL database.")
    return url
