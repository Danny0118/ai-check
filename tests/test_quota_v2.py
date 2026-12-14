"""ENGSPEC-013 §5–§6 quota state machine + PaymentAdapter stubs (WI-004). No live billing, no network."""

from __future__ import annotations

import re
import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import QUOTA_STATE_HEADER, create_app
from app.quota_v2 import (
    ANONYMOUS_LOCAL,
    QuotaAccount,
    QuotaGated,
    QuotaNotConfigured,
    QuotaState,
    StubPaymentAdapter,
    billable_claims,
    can_run_check,
    can_run_verify,
    charge_check,
    charge_verify,
    get_payment_adapter,
    open_free_account,
    resolve_context,
    transition,
)
from app.quota_v2 import config
from app.quota_v2.payment_adapter import LiveBillingNotApproved
from app.quota_v2.state_machine import InvalidTransition, TRANSITIONS
from app.verify_v2 import UserSource, run_verify

ROOT = Path(__file__).resolve().parents[1]
CLAIM = "The bridge opened in 1998 in Hong Kong."
SAME = "Records show the bridge opened in 1998 in Hong Kong."
OPINION = "I think the bridge is beautiful. Maybe it opened early in Hong Kong."
ESSAY = (
    "I kept the lab notebook open on the bench. The first reading was 12.4, "
    "then the heater clicked off, and the second reading fell to 9.1. "
    "I wrote the times in the margin because the worksheet asked for them."
)
RULES = (
    "Write 500 words. Include an introduction, a method section, and a conclusion. "
    "Marks: clarity 10, evidence 10. Use two observations from your own lab notes."
)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("quota/payment code must not open sockets")

    monkeypatch.setattr(socket, "create_connection", boom)


def _free(checks: int = 2, claims: int = 2) -> QuotaAccount:
    return open_free_account("test-acct", check_runs=checks, verify_claims=claims)


def test_state_names_are_the_spec_set() -> None:
    assert {s.value for s in QuotaState} == {
        "anonymous_local",
        "free_quota",
        "free_exhausted",
        "paid_active",
        "paid_grace",
        "paid_lapsed",
        "payment_pending",
    }


def test_caps_are_unpriced_placeholders() -> None:
    for name in ("CHECK_RUNS_FREE_CAP", "VERIFY_CLAIMS_FREE_CAP", "CHECK_RUNS_PAID_CAP", "VERIFY_CLAIMS_PAID_CAP"):
        assert getattr(config, name) is None
    assert config.LIVE_PAYMENTS_ENABLED is False
    with pytest.raises(QuotaNotConfigured):
        open_free_account("test-acct")


def test_default_context_is_anonymous_local() -> None:
    assert resolve_context() is ANONYMOUS_LOCAL
    assert resolve_context({}) is ANONYMOUS_LOCAL
    hosted = resolve_context({"state": "free_quota", "account_id": "t", "check_runs": 1, "verify_claims": 0})
    assert hosted.state is QuotaState.FREE_QUOTA


def test_anonymous_local_is_unlimited_and_never_charged() -> None:
    account = ANONYMOUS_LOCAL
    report = run_verify(CLAIM, [UserSource("s1", SAME, "official")])
    for _ in range(500):
        assert can_run_check(account) and can_run_verify(account)
        account = charge_check(account, completed=True)
        account = charge_verify(account, report)
    assert account is ANONYMOUS_LOCAL


def test_anonymous_local_has_no_outgoing_transitions() -> None:
    assert not any(state is QuotaState.ANONYMOUS_LOCAL for state, _ in TRANSITIONS)
    for event in {event for _, event in TRANSITIONS}:
        with pytest.raises(InvalidTransition):
            transition(ANONYMOUS_LOCAL, event)
    with pytest.raises(ValueError):
        QuotaAccount(QuotaState.ANONYMOUS_LOCAL, "acct", 0, 0)


def test_anonymous_core_routes_are_never_gated() -> None:
    client = TestClient(create_app())
    for _ in range(3):
        check = client.post("/api/v2/check", json={"text": ESSAY})
        verify = client.post("/api/v2/verify", json={"text": CLAIM})
        assert check.status_code == 200 and verify.status_code == 200
        assert check.headers[QUOTA_STATE_HEADER] == verify.headers[QUOTA_STATE_HEADER] == "anonymous_local"
        assert "quota_state" not in check.json() and "quota_state" not in verify.json()
        score = client.post(
            "/api/score",
            json={"essay": ESSAY, "requirements_text": RULES, "acknowledged": True, "preference": "auto"},
        )
        assert score.status_code == 200
        assert score.json()["score"]["cost_mode"] == "ZERO_COST"
        assert QUOTA_STATE_HEADER not in score.headers


def test_opinion_and_ambiguous_do_not_consume_verify_claims() -> None:
    report = run_verify(OPINION, [UserSource("s1", SAME, "official")])
    assert [c["label"] for c in report["claims"]] == ["非事實主張", "ambiguous_stop"]
    assert billable_claims(report) == 0
    account = _free(checks=1, claims=1)
    assert charge_verify(account, report) == account


def test_four_state_claims_consume_one_each() -> None:
    text = f"{CLAIM} I think the bridge is beautiful. The bridge opened in 1998 in Hong Kong again."
    report = run_verify(text, [UserSource("s1", SAME, "official")])
    factual = sum(1 for c in report["claims"] if c["label"] not in ("非事實主張", "ambiguous_stop"))
    assert billable_claims(report) == factual >= 1
    after = charge_verify(_free(claims=5), report)
    assert after.verify_claims == 5 - factual


def test_check_charges_only_on_completed_synthesis() -> None:
    account = _free(checks=1, claims=0)
    assert charge_check(account, completed=False) == account
    spent = charge_check(account, completed=True)
    assert spent.check_runs == 0
    assert spent.state is QuotaState.FREE_EXHAUSTED
    assert not can_run_check(spent) and not can_run_verify(spent)
    with pytest.raises(QuotaGated):
        charge_check(spent, completed=True)


def test_verify_overflow_clamps_at_zero() -> None:
    report = run_verify(f"{CLAIM} {CLAIM}", [UserSource("s1", SAME, "official")])
    assert billable_claims(report) == 2
    after = charge_verify(_free(checks=0, claims=1), report)
    assert after.verify_claims == 0
    assert after.state is QuotaState.FREE_EXHAUSTED


def test_hosted_payment_lifecycle() -> None:
    account = transition(_free(checks=0, claims=0), "payment_link_created")
    assert account.state is QuotaState.PAYMENT_PENDING and not can_run_check(account)
    assert transition(account, "payment_abandoned").state is QuotaState.FREE_EXHAUSTED
    with pytest.raises(QuotaNotConfigured):
        transition(account, "entitlement_active")
    paid = transition(account, "entitlement_active", check_runs=3, verify_claims=3)
    assert paid.state is QuotaState.PAID_ACTIVE and can_run_check(paid)
    grace = transition(paid, "entitlement_grace")
    assert can_run_check(grace)
    assert transition(grace, "entitlement_active").check_runs == 3
    lapsed = transition(grace, "entitlement_lapsed")
    assert lapsed.state is QuotaState.PAID_LAPSED and not can_run_check(lapsed)
    assert transition(lapsed, "payment_link_created").state is QuotaState.PAYMENT_PENDING


def test_stub_adapter_is_inert() -> None:
    adapter = get_payment_adapter()
    assert isinstance(adapter, StubPaymentAdapter)
    assert adapter.create_payment_link("test-acct", "plan-tbd") == {"link_url": "stub://payment", "session_id": "stub"}
    assert adapter.verify_signature({"stripe-signature": "x"}, b"{}") is False
    event = adapter.handle_webhook({}, b'{"type":"checkout.session.completed"}')
    assert event["verified"] is False and event["account_id"] is None
    pending = transition(_free(checks=0, claims=0), "payment_link_created")
    with pytest.raises(InvalidTransition):
        transition(pending, str(event["entitlement_event"]))


def test_live_billing_refuses_without_spend_approval(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "LIVE_PAYMENTS_ENABLED", True)
    with pytest.raises(LiveBillingNotApproved):
        get_payment_adapter()


def test_no_live_billing_secrets_in_tree() -> None:
    pattern = re.compile(r"sk_live|sk_test|STRIPE_SECRET|LEMON_API|whsec_")
    hits = []
    for folder in ("app", "static", "tests"):
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and path.suffix in {".py", ".js", ".html", ".json", ".toml", ".env", ".cfg", ".txt"}:
                if path.name == "test_quota_v2.py":
                    continue
                if pattern.search(path.read_text(encoding="utf-8", errors="ignore")):
                    hits.append(str(path.relative_to(ROOT)))
    for name in ("requirements.txt", "pyproject.toml", ".env", ".env.example"):
        path = ROOT / name
        if path.is_file() and pattern.search(path.read_text(encoding="utf-8", errors="ignore")):
            hits.append(name)
    assert hits == []
