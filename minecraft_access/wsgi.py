"""Entry point for gunicorn: minecraft_access.wsgi:app"""
from . import create_app

app = create_app()
