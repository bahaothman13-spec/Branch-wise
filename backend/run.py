"""Local development server: python backend/run.py from the project root."""
from src.application import create_app
import os


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")),
                     debug=False, use_reloader=False)

