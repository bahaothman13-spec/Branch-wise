"""Local development server: python backend/run.py from the project root."""
from src.application import create_app
from pathlib import Path


if __name__ == "__main__":
    if not (Path(__file__).resolve().parent / ".env").exists():
        print("Configure backend/.env using backend/.env.example before starting.")
        raise SystemExit(2)
    create_app().run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)

