"""Test cho evaluation/evidence_metrics.py — số liệu tính tay, dữ liệu giả."""
from __future__ import annotations

import pytest

from career_rag.matching.schema import SkillEvidence
from evaluation.evidence_metrics import compute_metrics, evaluate_match_pairs, format_confusion


def test_macro_f1_matches_hand_calculation():
    gold = ["evidenced", "evidenced", "evidenced", "partial", "partial", "missing", "missing", "missing"]
    pred = ["evidenced", "evidenced", "partial", "partial", "missing", "missing", "missing", "evidenced"]
    m = compute_metrics(gold, pred)
    # Đúng: 2 evidenced + 1 partial + 2 missing = 5/8.
    assert m.accuracy == pytest.approx(5 / 8)
    # evidenced: P=2/3, R=2/3, F1=2/3
    # partial:   P=1/2, R=1/2, F1=1/2
    # missing:   P=2/3, R=2/3, F1=2/3
    assert m.per_label["evidenced"].f1 == pytest.approx(2 / 3)
    assert m.per_label["partial"].f1 == pytest.approx(1 / 2)
    assert m.per_label["missing"].f1 == pytest.approx(2 / 3)
    assert m.macro_f1 == pytest.approx((2 / 3 + 1 / 2 + 2 / 3) / 3)
    assert m.confusion["evidenced"] == {"evidenced": 2, "partial": 1, "missing": 0}
    assert m.confusion["missing"]["evidenced"] == 1
    assert "| evidenced | 2 | 1 | 0 |" in format_confusion(m)


def test_zero_division_gives_zero_and_absent_label_is_excluded():
    m = compute_metrics(["evidenced", "partial"], ["evidenced", "evidenced"])
    assert m.per_label["partial"].precision == 0.0
    assert m.per_label["partial"].f1 == 0.0
    assert m.macro_labels == ("evidenced", "partial")
    # evidenced: P=1/2, R=1, F1=2/3; partial: F1=0 → macro = 1/3
    assert m.macro_f1 == pytest.approx(1 / 3)


def test_invalid_inputs():
    with pytest.raises(ValueError):
        compute_metrics(["evidenced"], [])
    with pytest.raises(ValueError):
        compute_metrics(["đạt"], ["evidenced"])


def test_evaluate_match_pairs_aligns_by_pair_and_skill():
    gold = [
        {"cv_id": "backend_fresh", "jd_id": "backend_03", "labels": [
            {"canonical": "Python", "evidence": "evidenced", "quote": "x"},
            {"canonical": "Docker", "evidence": "partial", "quote": "y"},
            {"canonical": "Go", "evidence": "", "quote": ""},  # chưa gán
        ]},
    ]
    predictions = {("backend_fresh", "backend_03"): [
        SkillEvidence("Docker", "missing", quote_verified=False),
        SkillEvidence("Python", "evidenced", "x"),
        SkillEvidence("Go", "missing"),
        SkillEvidence("Rust", "missing"),
    ]}
    m = evaluate_match_pairs(gold, predictions)
    assert m.n == 2
    assert m.accuracy == pytest.approx(0.5)
    assert m.skipped_unlabeled == 1
    assert m.unverified_quotes == 1
    assert m.extra_predictions == ["backend_fresh × backend_03: Rust"]


def test_missing_prediction_is_an_error():
    gold = [{"cv_id": "a", "jd_id": "b", "labels": [{"canonical": "SQL", "evidence": "missing"}]}]
    with pytest.raises(ValueError):
        evaluate_match_pairs(gold, {})
