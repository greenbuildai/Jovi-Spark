"""Vercel ASGI entry point.

Vercel's Python runtime looks for an ASGI/WSGI ``app`` at api/index.py.
We simply import the fully-configured FastAPI application.
"""
import sys
import os

# ensure the repo root is on the path so `spark.*` imports resolve
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from spark.api.app import app  # noqa: F401  — Vercel picks up the name "app"
