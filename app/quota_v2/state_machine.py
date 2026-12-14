"""Quota state machine (ENGSPEC-013 §5.1–§5.3). Pure functions over an immutable account; no storage, no I/O.

anonymous_local is the self-host / no-account context: L0, essay upload, tips, honesty and /api/score are
never metered or gated, and Check/Verify run unlimited. It has no outgoing transitions, so no billing event
can ever move a local user into a paywalled state.

Hosted states meter two separate counters under one account envelope:
- check_runs: one per Check request that completed synthesis.
- verify_claims: one per factual claim given a four-state label. 非事實主張 and ambiguous_stop are free.

Error policy (fail-closed, no charge): a request that raises, is rejected before synthesis, or is gated
consumes nothing. Callers charge only after a completed report, via charge_check / charge_verify.
Verify is gated on remaining > 0 before it runs; if the report then holds more factual claims than remain,
the counter is clamped at 0 and the overflow is not billed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum

from app.quota_v2 import config
from app.verify_v2.schemas import FOUR_STATES


class QuotaState(str, Enum):
    ANONYMOUS_LOCAL = "anonymous_local"
    FREE_QUOTA = "free_quota"
    FREE_EXHAUSTED = "free_exhausted"
    PAID_ACTIVE = "paid_active"
    PAID_GRACE = "paid_grace"
    PAID_LAPSED = "paid_lapsed"
    PAYMENT_PENDING = "payment_pending"


class QuotaError(Exception):
    pass


class QuotaNotConfigured(QuotaError):
    """A hosted cap is still TBD (None); hosted metering stays off instead of guessing a number."""


class QuotaGated(QuotaError):
    pass


class InvalidTransition(QuotaError):
    pass


METERED_STATES: frozenset[QuotaState] = frozenset(
    {QuotaState.FREE_QUOTA, QuotaState.PAYMENT_PENDING, QuotaState.PAID_ACTIVE, QuotaState.PAID_GRACE}
)

# payment_abandoned and entitlement_active resolve their target from counters / caps in transition().
TRANSITIONS: dict[tuple[QuotaState, str], QuotaState | None] = {
    (QuotaState.FREE_QUOTA, "counters_exhausted"): QuotaState.FREE_EXHAUSTED,
    (QuotaState.FREE_QUOTA, "payment_link_created"): QuotaState.PAYMENT_PENDING,
    (QuotaState.FREE_EXHAUSTED, "payment_link_created"): QuotaState.PAYMENT_PENDING,
    (QuotaState.PAYMENT_PENDING, "entitlement_active"): QuotaState.PAID_ACTIVE,
    (QuotaState.PAYMENT_PENDING, "payment_abandoned"): None,
    (QuotaState.PAID_ACTIVE, "entitlement_grace"): QuotaState.PAID_GRACE,
    (QuotaState.PAID_ACTIVE, "entitlement_lapsed"): QuotaState.PAID_LAPSED,
    (QuotaState.PAID_GRACE, "entitlement_active"): QuotaState.PAID_ACTIVE,
    (QuotaState.PAID_GRACE, "entitlement_lapsed"): QuotaState.PAID_LAPSED,
    (QuotaState.PAID_LAPSED, "payment_link_created"): QuotaState.PAYMENT_PENDING,
    (QuotaState.PAID_LAPSED, "entitlement_active"): QuotaState.PAID_ACTIVE,
}


@dataclass(frozen=True)
class QuotaAccount:
    state: QuotaState
    account_id: str | None = None
    check_runs: int | None = None
    verify_claims: int | None = None

    def __post_init__(self) -> None:
        if self.state is QuotaState.ANONYMOUS_LOCAL:
            if self.account_id is not None or self.check_runs is not None or self.verify_claims is not None:
                raise ValueError("anonymous_local carries no account or counters")
            return
        if not self.account_id:
            raise ValueError("hosted states need an account_id")
        for name in ("check_runs", "verify_claims"):
            value = getattr(self, name)
            if not isinstance(value, int) or value < 0:
                raise ValueError(f"hosted {name} must be a non-negative int")

    @property
    def is_local(self) -> bool:
        return self.state is QuotaState.ANONYMOUS_LOCAL

    def export(self) -> dict[str, object]:
        return {
            "quota_state": self.state.value,
            "check_runs_remaining": self.check_runs,
            "verify_claims_remaining": self.verify_claims,
        }


ANONYMOUS_LOCAL = QuotaAccount(QuotaState.ANONYMOUS_LOCAL)


def resolve_context(envelope: Mapping[str, object] | None = None) -> QuotaAccount:
    """Default request context is anonymous_local; only an explicit test account envelope is hosted."""
    if not envelope:
        return ANONYMOUS_LOCAL
    state = QuotaState(str(envelope["state"]))
    if state is QuotaState.ANONYMOUS_LOCAL:
        return ANONYMOUS_LOCAL
    return QuotaAccount(
        state,
        str(envelope["account_id"]),
        envelope.get("check_runs"),  # type: ignore[arg-type]
        envelope.get("verify_claims"),  # type: ignore[arg-type]
    )


def _require_cap(value: int | None, name: str) -> int:
    if value is None:
        raise QuotaNotConfigured(f"{name} is TBD with price")
    return value


def open_free_account(account_id: str, *, check_runs: int | None = None, verify_claims: int | None = None) -> QuotaAccount:
    checks = _require_cap(check_runs if check_runs is not None else config.CHECK_RUNS_FREE_CAP, "CHECK_RUNS_FREE_CAP")
    claims = _require_cap(
        verify_claims if verify_claims is not None else config.VERIFY_CLAIMS_FREE_CAP, "VERIFY_CLAIMS_FREE_CAP"
    )
    state = QuotaState.FREE_QUOTA if checks or claims else QuotaState.FREE_EXHAUSTED
    return QuotaAccount(state, account_id, checks, claims)


def transition(
    account: QuotaAccount,
    event: str,
    *,
    check_runs: int | None = None,
    verify_claims: int | None = None,
) -> QuotaAccount:
    """Apply one entitlement event. Caps for entitlement_active come from kwargs or the paid config."""
    key = (account.state, event)
    if key not in TRANSITIONS:
        raise InvalidTransition(f"{account.state.value} --{event}--> not allowed")
    target = TRANSITIONS[key]
    if event == "payment_abandoned":
        target = QuotaState.FREE_QUOTA if account.check_runs or account.verify_claims else QuotaState.FREE_EXHAUSTED
        return replace(account, state=target)
    if event == "entitlement_active" and account.state is not QuotaState.PAID_GRACE:
        checks = _require_cap(check_runs if check_runs is not None else config.CHECK_RUNS_PAID_CAP, "CHECK_RUNS_PAID_CAP")
        claims = _require_cap(
            verify_claims if verify_claims is not None else config.VERIFY_CLAIMS_PAID_CAP, "VERIFY_CLAIMS_PAID_CAP"
        )
        return replace(account, state=QuotaState.PAID_ACTIVE, check_runs=checks, verify_claims=claims)
    assert target is not None
    return replace(account, state=target)


def can_run_check(account: QuotaAccount) -> bool:
    if account.is_local:
        return True
    return account.state in METERED_STATES and (account.check_runs or 0) > 0


def can_run_verify(account: QuotaAccount) -> bool:
    if account.is_local:
        return True
    return account.state in METERED_STATES and (account.verify_claims or 0) > 0


def billable_claims(verify_report: Mapping[str, object]) -> int:
    claims = verify_report.get("claims")
    if not isinstance(claims, list):
        return 0
    return sum(1 for claim in claims if isinstance(claim, Mapping) and claim.get("label") in FOUR_STATES)


def _settle(account: QuotaAccount) -> QuotaAccount:
    if account.state is QuotaState.FREE_QUOTA and account.check_runs == 0 and account.verify_claims == 0:
        return transition(account, "counters_exhausted")
    return account


def charge_check(account: QuotaAccount, *, completed: bool) -> QuotaAccount:
    if account.is_local or not completed:
        return account
    if not can_run_check(account):
        raise QuotaGated("check_runs")
    return _settle(replace(account, check_runs=(account.check_runs or 0) - 1))


def charge_verify(account: QuotaAccount, verify_report: Mapping[str, object]) -> QuotaAccount:
    if account.is_local:
        return account
    used = billable_claims(verify_report)
    if used == 0:
        return account
    if not can_run_verify(account):
        raise QuotaGated("verify_claims")
    return _settle(replace(account, verify_claims=max(0, (account.verify_claims or 0) - used)))
