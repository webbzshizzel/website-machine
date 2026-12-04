"""Startpunt voor de hosting (Passenger / 'Setup Python App' in DirectAdmin of cPanel)."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from app import app as application  # noqa: E402
