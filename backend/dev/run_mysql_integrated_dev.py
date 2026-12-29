"""Compatibility command for the local API-only MySQL server."""
from src.integrations import install_integrated_mysql
from src.app import create_app

if __name__ == '__main__':
    install_integrated_mysql(create_app()).run(
        host='127.0.0.1', port=5000, debug=False, use_reloader=False
    )
