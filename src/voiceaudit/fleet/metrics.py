"""Rolling violation rates per rule x agent_version x prompt_version x campaign,
with Wilson 95% confidence intervals."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from voiceaudit.analysis.stats import wilson_ci
from voiceaudit.types import CallVerdict, Verdict


@dataclass
class RateRow:
    key: tuple[str, str, str, str]  # (rule_id, agent_version, prompt_version, campaign)
    n: int
    violations: int

    def ci(self) -> tuple[float, float, float]:
        return wilson_ci(self.violations, self.n)


class RollingRates:
    """Accumulates per-(rule, version, campaign) counts over a stream of verdicts."""

    def __init__(self) -> None:
        self._n: dict[tuple[str, str, str], int] = defaultdict(int)
        self._viol: dict[tuple[str, str, str, str], int] = defaultdict(int)
        self._rules: set[str] = set()

    def add(self, verdict: CallVerdict) -> None:
        if verdict.verdict == Verdict.UNAUDITABLE:
            return
        group = (verdict.agent_version, verdict.prompt_version, verdict.campaign)
        self._n[group] += 1
        fired = {f.rule_id for f in verdict.findings if not f.unauditable}
        for rule in fired:
            self._rules.add(rule)
            self._viol[(rule, *group)] += 1

    def rows(self) -> list[RateRow]:
        out: list[RateRow] = []
        for group, n in self._n.items():
            for rule in sorted(self._rules):
                key = (rule, *group)
                out.append(RateRow(key=key, n=n, violations=self._viol.get(key, 0)))
        return out
