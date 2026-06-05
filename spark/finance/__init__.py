"""Finance math — planning and scenario tools only.

Every public function here is illustrative. Projections assume a fixed rate and
are NOT predictions; market returns are not fixed or predictable. The compliance
layer attaches the appropriate disclaimer to anything these produce.
"""
from .calculators import (  # noqa: F401
    sip_future_value,
    swp_projection,
    lumpsum_future_value,
    bond_current_yield,
    bond_ytm_approx,
    goal_required_sip,
    spending_runway,
)
