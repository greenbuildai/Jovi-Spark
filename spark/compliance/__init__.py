"""Compliance: guardrails (disclaimers, risk bucketing) + privacy (consent/audit/erasure)."""
from .guardrails import (  # noqa: F401
    finance_disclaimer,
    health_disclaimer,
    classify_finance_action,
    requires_approval,
)
from .privacy import (  # noqa: F401
    consent_state,
    record_consent,
    guarded_read,
    erase_category,
    privacy_notice,
)
