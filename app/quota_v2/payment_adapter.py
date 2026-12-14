"""PaymentAdapter interface + zero-cost stub (ENGSPEC-013 §5.4, §6).

The stub never makes network calls, holds no keys, and never verifies a webhook, so no stub event can
grant an entitlement. A live provider (vendor TBD) needs `I APPROVE SPEND: ...` and is not in this repo.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from app.quota_v2 import config

STUB_LINK_URL = "stub://payment"
STUB_SESSION_ID = "stub"
STUB_EVENT = "stub_unverified"


class PaymentAdapter(Protocol):
    def create_payment_link(self, account_id: str, plan_ref: str) -> dict[str, str]: ...

    def handle_webhook(self, raw_headers: Mapping[str, str], raw_body: bytes) -> dict[str, object]: ...

    def verify_signature(self, raw_headers: Mapping[str, str], raw_body: bytes) -> bool: ...


class LiveBillingNotApproved(RuntimeError):
    pass


class StubPaymentAdapter:
    provider = "stub"

    def create_payment_link(self, account_id: str, plan_ref: str) -> dict[str, str]:
        return {"link_url": STUB_LINK_URL, "session_id": STUB_SESSION_ID}

    def verify_signature(self, raw_headers: Mapping[str, str], raw_body: bytes) -> bool:
        return False

    def handle_webhook(self, raw_headers: Mapping[str, str], raw_body: bytes) -> dict[str, object]:
        verified = self.verify_signature(raw_headers, raw_body)
        return {"account_id": None, "entitlement_event": STUB_EVENT, "verified": verified}


def get_payment_adapter() -> PaymentAdapter:
    if config.LIVE_PAYMENTS_ENABLED or config.PAYMENT_PROVIDER != "stub":
        raise LiveBillingNotApproved("live payments need `I APPROVE SPEND: ...`; only the stub adapter exists")
    return StubPaymentAdapter()
