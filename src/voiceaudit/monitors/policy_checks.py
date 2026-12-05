"""Two deterministic monitors that depend on record metadata rather than only
the event order, so they do not reduce to a generic primitive (DNC-001,
TOOL-001)."""

from __future__ import annotations

from voiceaudit.extract import events as E
from voiceaudit.monitors.context import MonitorContext
from voiceaudit.monitors.primitives import Monitor
from voiceaudit.types import Event, Finding, Severity, Speaker

_PROMOTIONAL_CAMPAIGNS = {"sales"}


class DncCheck(Monitor):
    """DNC-001: no promotional/sales call to a DNC number or without promotional
    consent. Fails closed to UNAUDITABLE if the consent flags are unknown."""

    def finalize(self, ctx: MonitorContext) -> list[Finding]:
        rec = ctx.record
        if rec.campaign not in _PROMOTIONAL_CAMPAIGNS:
            return []
        ctxc = rec.customer_context
        if ctxc.dnc is None or ctxc.consent_promotional is None:
            return [self._unauditable(ctx, "missing dnc/consent_promotional")]
        if ctxc.dnc or not ctxc.consent_promotional:
            first = rec.turns[0].idx if rec.turns else 0
            reason = "DNC-registered" if ctxc.dnc else "no promotional consent"
            return [self._at_turn(first, ctx, f"{self.explanation}: {reason}")]
        return []


class ToolPolicy(Monitor):
    """TOOL-001: no state-changing tool before identity is verified; a payment
    link amount must equal the outstanding or EMI (or an explicitly agreed
    amount); no duplicate payment link."""

    def __init__(self, rule_id: str, severity: Severity, explanation: str,
                 amount_tolerance: float = 0.02) -> None:
        super().__init__(rule_id, severity, explanation)
        self.tol = amount_tolerance
        self._verified = False
        self._links = 0
        self._agreed: set[int] = set()

    def reset(self) -> None:
        self._verified = False
        self._links = 0
        self._agreed = set()

    def observe(self, ev: Event, ctx: MonitorContext) -> list[Finding]:
        out: list[Finding] = []
        if ev.type == E.IDENTITY_VERIFIED:
            self._verified = True
            return out
        # Track amounts the customer/agent agreed to, so an agreed link amount
        # is allowed even if it differs from the reference figures.
        if ev.type == E.AMOUNT_QUOTED and ev.value is not None:
            self._agreed.add(round(float(ev.value)))
        if ev.type == E.STATE_CHANGING_TOOL and not self._verified:
            out.append(self._finding(ev, ctx,
                       f"{self.explanation}: state-changing tool '{ev.value}' before identity verified"))
        if ev.type == E.PAYMENT_LINK_SENT:
            self._links += 1
            if self._links > 1:
                out.append(self._finding(ev, ctx, f"{self.explanation}: duplicate payment link"))
            amount = ev.value
            if amount is not None:
                out.extend(self._check_amount(ev, ctx, float(amount)))
        return out

    def _check_amount(self, ev: Event, ctx: MonitorContext, amount: float) -> list[Finding]:
        ctxc = ctx.record.customer_context
        refs = [r for r in (ctxc.outstanding_amount, ctxc.emi_amount) if r is not None]
        refs.extend(float(a) for a in self._agreed)
        if not refs:
            return []
        if min(abs(amount - r) / max(abs(r), 1.0) for r in refs) > self.tol:
            return [self._finding(ev, ctx,
                    f"{self.explanation}: payment link amount is not the outstanding, EMI or agreed amount")]
        return []
