"""Local-only runner with MySQL auth, branches, and staff accounts."""
from src.app import create_app

app = create_app()
from src.repositories.mysql.mysql_auth_adapter import install_local_mysql_auth
from src.repositories.mysql.mysql_branch_adapter import install_local_mysql_branches
from src.repositories.mysql.mysql_user_adapter import install_local_mysql_users

install_local_mysql_auth(app)
install_local_mysql_branches(app)
install_local_mysql_users(app)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
