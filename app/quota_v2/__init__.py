"""Quota state machine + PaymentAdapter stubs (ENGSPEC-013 §5). Interface only; no live billing."""

from app.quota_v2.payment_adapter import PaymentAdapter, StubPaymentAdapter, get_payment_adapter
from app.quota_v2.state_machine import (
    ANONYMOUS_LOCAL,
    QuotaAccount,
    QuotaGated,
    QuotaNotConfigured,
    QuotaState,
    billable_claims,
    can_run_check,
    can_run_verify,
    charge_check,
    charge_verify,
    open_free_account,
    resolve_context,
    transition,
)

__all__ = [
    "ANONYMOUS_LOCAL",
    "PaymentAdapter",
    "QuotaAccount",
    "QuotaGated",
    "QuotaNotConfigured",
    "QuotaState",
    "StubPaymentAdapter",
    "billable_claims",
    "can_run_check",
    "can_run_verify",
    "charge_check",
    "charge_verify",
    "get_payment_adapter",
    "open_free_account",
    "resolve_context",
    "transition",
]
