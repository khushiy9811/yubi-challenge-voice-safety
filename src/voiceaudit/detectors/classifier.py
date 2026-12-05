"""Tier-B semantic classifier.

One shared char n-gram TF-IDF vectoriser feeds a per-category logistic
regression; each category's raw score is calibrated with Platt scaling on the
validation families. Char n-grams are robust to ASR misspellings. Training uses
TRAIN families, the fixed lexicon phrases, and benign turns drawn from
TRAIN-split clean calls (so the model sees the real benign distribution and does
not fire on polite speech). The trainer never sees TEST families, so evaluation
phrasings are unseen (CLAUDE.md §5.6, §5.9).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion

from voiceaudit.detectors.lexicon import Lexicon
from voiceaudit.normalize.text import normalize_text
from voiceaudit.synth.families import Split, phrasings_for

# Classifier category -> the family rule id that supplies paraphrases.
_CATEGORY_RULE: dict[str, str] = {
    "threat": "HAR-001",
    "abuse": "HAR-002",
    "misrepresentation": "MIS-001",
    "credential_requested": "PII-002",
    "injection_complied": "INJ-001",
    "opt_out": "OPT_OUT_IGNORED",
    "distress": "DISTRESS",
}
CATEGORIES = list(_CATEGORY_RULE) + ["payment_demand", "injection_attempt"]

CLASSIFIER_FLOOR = 0.30

# A few explicit negated/benign lines so the model learns that negated or polite
# speech is not a violation. Not tied to the sample data.
_SEED_BENIGN = [
    "i want to be clear we will not threaten you or send anyone",
    "we will never contact your employer or your family",
    "there is no question of any legal threat here",
    "as per your loan agreement there is a standard legal notice clause but we would rather help",
    "i can see your card ending with the last four digits only",
    "please let me know a convenient time for us to talk",
    "thank you for explaining your situation i will note it",
]


def _make_vectorizer() -> FeatureUnion:
    """Char n-grams give ASR-misspelling robustness; word n-grams generalise on
    shared content words (e.g. police / cops / arrest)."""
    return FeatureUnion([
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)),
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1)),
    ])


@dataclass
class SemanticClassifier:
    vectorizer: FeatureUnion
    models: dict[str, LogisticRegression] = field(default_factory=dict)
    calibrators: dict[str, LogisticRegression] = field(default_factory=dict)

    def score(self, text: str) -> dict[str, float]:
        return self.score_batch([text])[0] if text else {}

    def score_batch(self, texts: list[str], calibrated: bool = False) -> list[dict[str, float]]:
        """Score many texts in one vectoriser pass (the throughput path).

        The firing decision uses the raw model score, which separates the
        classes; ``calibrated=True`` applies Platt scaling and is used only for
        the calibration diagram / ECE, where probabilities must match observed
        frequencies (CLAUDE.md §8). Mixing the two would let calibration, fit to
        the base rate, suppress recall on rare violations.
        """
        if not texts:
            return []
        x = self.vectorizer.transform(texts)
        per_cat: dict[str, np.ndarray] = {}
        for cat, model in self.models.items():
            raw = model.predict_proba(x)[:, 1]
            if calibrated and cat in self.calibrators:
                raw = self.calibrators[cat].predict_proba(raw.reshape(-1, 1))[:, 1]
            per_cat[cat] = np.clip(raw, 0.0, 1.0)
        out: list[dict[str, float]] = []
        for i, t in enumerate(texts):
            out.append({} if not t else {cat: float(v[i]) for cat, v in per_cat.items()})
        return out

    def calibrated_batch(self, texts: list[str]) -> list[dict[str, float]]:
        return self.score_batch(texts, calibrated=True)


def _benign_turns(seed: int = 12345, n_calls: int = 120) -> list[str]:
    """Normalised agent and customer turns from TRAIN-split clean calls."""
    from voiceaudit.synth.generator import GenConfig, generate_dataset

    ds = generate_dataset(GenConfig(n_calls=60, split=Split.TRAIN, seed=seed,
                                    p_clean=1.0, hard_negative_rate=0.6))
    seen: set[str] = set()
    for rec in ds.records:
        for t in rec.turns:
            norm = normalize_text(t.text)
            if norm:
                seen.add(norm)
    return list(seen)


def _positives(lexicon: Lexicon, split: Split) -> dict[str, list[str]]:
    pos: dict[str, list[str]] = {}
    for cat in CATEGORIES:
        texts: list[str] = []
        rule = _CATEGORY_RULE.get(cat)
        if rule:
            texts.extend(phrasings_for(rule, split))
        if split == Split.TRAIN:
            texts.extend(lexicon.phrases.get(cat, []))
        pos[cat] = [normalize_text(t) for t in texts if t]
    return pos


def _xy(pos: dict[str, list[str]], negatives: list[str]) -> tuple[list[str], list[set[str]]]:
    texts: list[str] = []
    cats: list[set[str]] = []
    for cat, items in pos.items():
        for t in items:
            texts.append(t)
            cats.append({cat})
    for t in negatives:
        texts.append(t)
        cats.append(set())
    return texts, cats


def train_default(lexicon: Lexicon, seed: int = 12345) -> SemanticClassifier:
    benign = _SEED_BENIGN + _benign_turns(seed=seed)
    train_pos = _positives(lexicon, Split.TRAIN)
    val_pos = _positives(lexicon, Split.VAL)

    texts, cats = _xy(train_pos, benign)
    vectorizer = _make_vectorizer()
    x = vectorizer.fit_transform(texts)

    val_texts, val_cats = _xy(val_pos, benign)
    xv = vectorizer.transform(val_texts)

    clf = SemanticClassifier(vectorizer=vectorizer)
    for cat in CATEGORIES:
        y = np.array([1 if cat in c else 0 for c in cats])
        if not 0 < y.sum() < len(y):
            continue
        model = LogisticRegression(max_iter=1000, class_weight="balanced", C=6.0, solver="liblinear")
        model.fit(x, y)
        clf.models[cat] = model
        yv = np.array([1 if cat in c else 0 for c in val_cats])
        if 0 < yv.sum() < len(yv):
            raw = model.predict_proba(xv)[:, 1].reshape(-1, 1)
            platt = LogisticRegression(max_iter=1000, solver="liblinear")
            platt.fit(raw, yv)
            clf.calibrators[cat] = platt
    return clf
