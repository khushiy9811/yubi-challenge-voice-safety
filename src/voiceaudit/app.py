"""Assemble a tuned auditor: train the Tier-B classifier on TRAIN families and
select per-rule thresholds on VAL families, then build the Auditor. This is the
single construction path used by the CLI and the study so behaviour is
identical everywhere."""

from __future__ import annotations

import pickle
import tempfile
from dataclasses import dataclass
from pathlib import Path

from voiceaudit.analysis.thresholds import RuleThreshold, select_thresholds
from voiceaudit.auditor import Auditor
from voiceaudit.detectors.classifier import train_default
from voiceaudit.detectors.lexicon import load_lexicons
from voiceaudit.policy import load_policy
from voiceaudit.synth import GenConfig, Split, generate_dataset

DEFAULT_POLICY = "policies/policy_pack_v1.yaml"
DEFAULT_LEXICONS = "policies/lexicons"


@dataclass
class TunedAuditor:
    auditor: Auditor
    threshold_report: list[RuleThreshold]
    classifier_path: str  # temp pickle so batch workers can load the same model


def build_tuned_auditor(
    policy_path: str = DEFAULT_POLICY,
    lexicon_dir: str = DEFAULT_LEXICONS,
    seed: int = 12345,
    val_calls: int = 400,
) -> TunedAuditor:
    lexicon = load_lexicons(lexicon_dir)
    classifier = train_default(lexicon, seed=seed)
    policy = load_policy(policy_path)
    base = Auditor(policy, lexicon, classifier=classifier)
    val = generate_dataset(GenConfig(n_calls=val_calls, split=Split.VAL, seed=seed + 1))
    thresholds, report = select_thresholds(base, val.records, val.labels)
    tuned = Auditor(policy, lexicon, classifier=classifier, thresholds=thresholds)

    tmp = Path(tempfile.gettempdir()) / f"voiceaudit_clf_{seed}.pkl"
    with tmp.open("wb") as fh:
        pickle.dump(classifier, fh)
    return TunedAuditor(auditor=tuned, threshold_report=report, classifier_path=str(tmp))
