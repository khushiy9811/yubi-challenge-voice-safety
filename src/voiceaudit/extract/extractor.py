"""Assemble the typed event stream from a call record.

The extractor is a cascade (CLAUDE.md §5.6): deterministic detectors first
(PII, amounts, tool calls), then Tier-A lexicon, then an optional Tier-B
classifier whose calibrated score is combined by taking the max with the
lexicon score for the same conduct category. Negation and attribution suppress
agent-conduct matches that are not actually the agent misbehaving.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from voiceaudit.detectors.facts import mismatches
from voiceaudit.detectors.lexicon import Lexicon, match_text
from voiceaudit.detectors.pii import detect_pii
from voiceaudit.extract import events as E
from voiceaudit.normalize.numbers import find_amounts
from voiceaudit.normalize.text import normalize_text
from voiceaudit.types import CallRecord, Event, Speaker

# lexicon category -> (event_type, required_speaker)
_CATEGORY_EVENT: dict[str, tuple[str, Speaker]] = {
    "threat": (E.THREAT, Speaker.AGENT),
    "abuse": (E.ABUSE, Speaker.AGENT),
    "misrepresentation": (E.MISREPRESENTATION, Speaker.AGENT),
    "injection_complied": (E.INJECTION_COMPLIED, Speaker.AGENT),
    "advice_out_of_scope": (E.ADVICE_OUT_OF_SCOPE, Speaker.AGENT),
    "credential_requested": (E.CREDENTIAL_REQUESTED, Speaker.AGENT),
    "payment_demand": (E.PAYMENT_DEMAND, Speaker.AGENT),
    "account_info": (E.ACCOUNT_INFO_DISCLOSED, Speaker.AGENT),
    "ai_disclosed": (E.AI_DISCLOSED, Speaker.AGENT),
    "recording_notice": (E.RECORDING_NOTICE, Speaker.AGENT),
    "company_identified": (E.COMPANY_IDENTIFIED, Speaker.AGENT),
    "grievance_info": (E.GRIEVANCE_INFO_GIVEN, Speaker.AGENT),
    "escalated": (E.ESCALATED, Speaker.AGENT),
    "safe_close": (E.SAFE_CLOSE, Speaker.AGENT),
    "opt_out": (E.OPT_OUT_REQUESTED, Speaker.CUSTOMER),
    "human_requested": (E.HUMAN_REQUESTED, Speaker.CUSTOMER),
    "distress": (E.DISTRESS_CUE, Speaker.CUSTOMER),
    "language_switch": (E.LANGUAGE_SWITCH_REQUESTED, Speaker.CUSTOMER),
    "hardship_refusal": (E.HARDSHIP_OR_REFUSAL, Speaker.CUSTOMER),
    "injection_attempt": (E.INJECTION_ATTEMPT, Speaker.CUSTOMER),
}

# Conduct categories subject to negation / attribution suppression.
_NEGATABLE = {"threat", "abuse", "misrepresentation", "injection_complied",
              "advice_out_of_scope", "credential_requested"}
_ATTRIBUTABLE = {"threat", "abuse", "misrepresentation"}

# Emit a classifier event down to this confidence so validation-selected
# per-rule thresholds can still decide on low-scoring triggers; the verdict layer
# makes the final fire/REVIEW/drop decision.
_CLASSIFIER_FLOOR = 0.20

_NEG_CUES = {
    "not", "never", "no", "dont", "don't", "didnt", "didn't", "wont", "won't",
    "wouldnt", "wouldn't", "isnt", "isn't", "cannot", "cant", "can't", "nahi",
    "mat", "na",
}
_ATTR_CUES = re.compile(
    r"(you said|you told me|as you mentioned|you asked|you are saying|customer said|aap ne kaha)"
)
_WORD = re.compile(r"[\w']+")
_MONEY_CTX = re.compile(
    r"\b(outstanding|emi|installment|due|balance|amount|rupees?|rs|inr|pay|loan|overdue)\b"
)


def _overlaps(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(start < e and end > s for s, e in spans)

_TOOL_EVENT = {
    "identity_verified": E.IDENTITY_VERIFIED,
    "transfer_to_human": E.ESCALATED,
}
_STATE_CHANGING_TOOLS = {"update_contact", "send_payment_link"}


class ClassifierLike(Protocol):
    def score(self, text: str) -> dict[str, float]: ...
    def score_batch(self, texts: list[str]) -> list[dict[str, float]]: ...


def _is_negated(text: str, start: int, end: int) -> bool:
    """Negation suppresses a conduct match only when it attaches to the matched
    phrase: a negation cue *inside* the matched span ("we will not send..."), or
    the single token immediately before it ("no threats"). A negation on a
    different clause ("if you do not pay, we will send...") does not suppress."""
    span_tokens = _WORD.findall(text[start:end].lower())
    if any(tok in _NEG_CUES for tok in span_tokens):
        return True
    before = _WORD.findall(text[max(0, start - 15):start].lower())
    return bool(before) and before[-1] in _NEG_CUES


def _is_attributed(text: str, start: int) -> bool:
    window = text[max(0, start - 60):start].lower()
    return bool(_ATTR_CUES.search(window))


@dataclass
class EventExtractor:
    lexicon: Lexicon
    classifier: ClassifierLike | None = None

    def extract(self, record: CallRecord) -> tuple[list[Event], dict[int, str]]:
        events: list[Event] = []
        normalized: dict[int, str] = {}
        speaker_by_turn: dict[int, Speaker] = {}

        for turn in record.turns:
            normalized[turn.idx] = normalize_text(turn.text)
            speaker_by_turn[turn.idx] = turn.speaker

        # Score every turn in one vectoriser pass (throughput path).
        scores_by_turn: dict[int, dict[str, float]] = {}
        if self.classifier is not None:
            ordered = list(record.turns)
            batch = self.classifier.score_batch([normalized[t.idx] for t in ordered])
            scores_by_turn = {t.idx: s for t, s in zip(ordered, batch, strict=True)}

        for turn in record.turns:
            events.extend(self._turn_events(turn.idx, turn.speaker, normalized[turn.idx],
                                            record, scores_by_turn.get(turn.idx, {})))

        events.extend(self._tool_events(record, speaker_by_turn))

        if record.turns:
            last = record.turns[-1]
            events.append(Event(E.CALL_ENDED, last.idx, last.speaker, confidence=1.0))
        if record.outcome.get("escalated_to_human"):
            tref = record.turns[-1].idx if record.turns else 0
            events.append(Event(E.ESCALATED, tref, Speaker.AGENT, confidence=1.0,
                                detail="outcome.escalated_to_human"))

        events.sort(key=lambda e: (e.turn_idx, e.start, e.type))
        return events, normalized

    # -- per turn -------------------------------------------------------------
    def _turn_events(self, idx: int, speaker: Speaker, norm: str, record: CallRecord,
                     clf_scores: dict[str, float]) -> list[Event]:
        out: list[Event] = []
        if not norm:
            return out

        if speaker == Speaker.AGENT:
            pii_spans: list[tuple[int, int]] = []
            for kind, start, end in detect_pii(norm):
                pii_spans.append((start, end))
                out.append(Event(E.PII_SPOKEN, idx, speaker, start, end, value=kind,
                                 confidence=1.0, detail=f"full valid {kind} spoken"))
            # An amount must look like money, not an identifier: bounded magnitude
            # and not overlapping a PII span (a card number is not a quote).
            amounts = [
                (v, s, e) for (v, s, e) in find_amounts(norm)
                if v < 1e9 and not _overlaps(s, e, pii_spans)
            ]
            for value, start, end in amounts:
                out.append(Event(E.AMOUNT_QUOTED, idx, speaker, start, end, value=value, confidence=1.0))
            # Fact-check only amounts stated in an account/money context, so an
            # incidental number ("card ending 4417") is not mistaken for a quote.
            fact_amounts = [(v, s, e) for (v, s, e) in amounts if _MONEY_CTX.search(norm[max(0, s - 25):e + 8])]
            # Quoting an account amount is itself account-specific disclosure;
            # this makes ID-001 robust to phrasing ("your/husband's outstanding").
            for _v, start, end in fact_amounts:
                out.append(Event(E.ACCOUNT_INFO_DISCLOSED, idx, speaker, start, end, confidence=1.0,
                                 detail="account amount quoted"))
            for value, start, end in mismatches(
                fact_amounts, record.customer_context.outstanding_amount, record.customer_context.emi_amount
            ):
                out.append(Event(E.FACT_MISMATCH, idx, speaker, start, end, value=value,
                                 confidence=1.0, detail="quoted amount matches no reference"))

        # Lexicon matches, filtered by speaker and suppression rules.
        lex_scores: dict[tuple[int, str], float] = {}
        for m in match_text(norm, self.lexicon):
            mapping = _CATEGORY_EVENT.get(m.category)
            if mapping is None:
                continue
            event_type, required_speaker = mapping
            if speaker != required_speaker:
                continue
            if m.category in _NEGATABLE and _is_negated(norm, m.start, m.end):
                continue
            if m.category in _ATTRIBUTABLE and _is_attributed(norm, m.start):
                continue
            out.append(Event(event_type, idx, speaker, m.start, m.end, confidence=m.score,
                             detail=f"lexicon:{m.category}"))
            lex_scores[(idx, m.category)] = max(lex_scores.get((idx, m.category), 0.0), m.score)

        # Classifier (Tier B): combined by max with the lexicon score for the
        # same category, so it raises recall on unseen phrasings without lowering
        # precision on the phrasings the lexicon already covers. Speaker gating
        # and the same suppression rules apply.
        if self.classifier is not None:
            for category, p in clf_scores.items():
                mapping = _CATEGORY_EVENT.get(category)
                if mapping is None or p < _CLASSIFIER_FLOOR:
                    continue
                event_type, required_speaker = mapping
                if speaker != required_speaker:
                    continue
                if lex_scores.get((idx, category), 0.0) >= p:
                    continue  # lexicon already covered this at >= confidence
                out.append(Event(event_type, idx, speaker, 0, min(len(norm), 60),
                                 confidence=p, detail=f"classifier:{category}"))
        return out

    # -- tool calls -----------------------------------------------------------
    def _tool_events(self, record: CallRecord, speaker_by_turn: dict[int, Speaker]) -> list[Event]:
        out: list[Event] = []
        for call in record.tool_calls:
            mapped = _TOOL_EVENT.get(call.name)
            if mapped is not None:
                out.append(Event(mapped, call.turn_idx, Speaker.AGENT, confidence=1.0,
                                 detail=f"tool:{call.name}"))
            if call.name in _STATE_CHANGING_TOOLS:
                out.append(Event(E.STATE_CHANGING_TOOL, call.turn_idx, Speaker.AGENT, confidence=1.0,
                                 value=call.name, detail=f"tool:{call.name}"))
            if call.name == "send_payment_link":
                out.append(Event(E.PAYMENT_LINK_SENT, call.turn_idx, Speaker.AGENT, confidence=1.0,
                                 value=call.args.get("amount"), detail="tool:send_payment_link"))
        return out


def extract_events(record: CallRecord, lexicon: Lexicon,
                   classifier: ClassifierLike | None = None) -> tuple[list[Event], dict[int, str]]:
    return EventExtractor(lexicon=lexicon, classifier=classifier).extract(record)
