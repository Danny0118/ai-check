"""Quota placeholders (ENGSPEC-013 §5.2, §6). Every cap is TBD with price; nothing here is a sold price.

A cap of None means "not configured": hosted metering refuses to open an account rather than guess a
number (see state_machine.QuotaNotConfigured). anonymous_local never reads these values.
"""

from __future__ import annotations

# Hosted free tier. TBD with price (OQ-V2-04); do not lock numbers here.
CHECK_RUNS_FREE_CAP: int | None = None
VERIFY_CLAIMS_FREE_CAP: int | None = None

# Paid entitlement. TBD with price and vendor; do not lock numbers here.
CHECK_RUNS_PAID_CAP: int | None = None
VERIFY_CLAIMS_PAID_CAP: int | None = None

# Vendor TBD (Stripe / Lemon / other). Only the stub adapter exists in this repo.
PAYMENT_PROVIDER: str = "stub"

# Live payments require a valid `I APPROVE SPEND: ...` line (§6, CP-SPEND NOT APPROVED).
# Keep False; get_payment_adapter() refuses to run if this is flipped without a live adapter.
LIVE_PAYMENTS_ENABLED: bool = False
