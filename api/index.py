"""Vercel Serverless Function entrypoint for LaneSure Claims Desk AI Assistant."""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_APP_DIR = os.path.join(_ROOT, "app")
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

os.environ.setdefault("DATA_DIR", os.path.join(_ROOT, "data"))
os.environ.setdefault("CACHE_DIR", os.path.join(_APP_DIR, ".cache"))

from app import app  # noqa: E402, F401
