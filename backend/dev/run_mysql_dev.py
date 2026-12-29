"""Local-only runner. The normal src.app entry point stays unchanged."""
from src.app import create_app

app = create_app()
from src.repositories.mysql.mysql_auth_adapter import install_local_mysql_auth

install_local_mysql_auth(app)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
