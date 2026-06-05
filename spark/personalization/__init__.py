"""Personalization: opt-in questionnaires, the user model, relevance scoring.

Framed as *preference modelling*, never diagnosis. The brief separates four
dimensions on purpose — goals, work style, time/energy, financial comfort with
volatility — and keeps the well-being module optional and easy to delete.
"""
from .questionnaires import INSTRUMENTS, score_instrument  # noqa: F401
from .profile import build_profile  # noqa: F401
from .relevance import relevance_score, rank_items  # noqa: F401
