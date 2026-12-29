"""Render entry point: gunicorn wsgi:app --bind 0.0.0.0:$PORT."""
from src.application import create_app

app = create_app()
