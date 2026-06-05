"""Sovereign local data store (SQLite).

Kept local by design — the strategy brief's DPDP / data-minimisation posture
means user mail, calendar, health and spending data should not have to leave the
machine for the prototype to be useful.
"""
from .db import get_connection, init_db, transaction  # noqa: F401
from . import repository  # noqa: F401
