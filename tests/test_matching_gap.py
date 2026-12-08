"""Test cho schema.py và gap.py — công thức mức độ phù hợp tính tay."""
from __future__ import annotations

import pytest

from career_rag.matching.gap import EVIDENCE_CREDITS, LEVEL_WEIGHTS, build_gap_report
from career_rag.matching.schema import SkillEvidence, SkillRequirement
from evaluation import gold_schema


def _ev(canonical: str, evidence: str) -> SkillEvidence:
    quote = "" if evidence == "missing" else f"Trích dẫn về {canonical}"
    return SkillEvidence(canonical, evidence, quote)


def test_gold_schema_reuses_label_constants():
    assert gold_schema.EVIDENCE == {"evidenced", "partial", "missing"}
    assert gold_schema.LEVELS == {"required", "preferred"}


def test_schema_validation():
    with pytest.raises(ValueError):
        SkillRequirement("Python", "bat_buoc")
    with pytest.raises(ValueError):
        SkillEvidence("Python", "evidenced", "")  # thiếu quote
    with pytest.raises(ValueError):
        SkillEvidence("Python", "missing", "có quote")
    req = SkillRequirement.from_dict({"canonical": "Go", "raw": "Golang", "level": "preferred", "group": "g1"})
    assert req.group == "g1"


def test_fit_score_formula_by_hand():
    assert LEVEL_WEIGHTS == {"required": 2.0, "preferred": 1.0}
    assert EVIDENCE_CREDITS == {"evidenced": 1.0, "partial": 0.5, "missing": 0.0}
    requirements = [
        SkillRequirement("Python", "required"),
        SkillRequirement("SQL", "required"),
        SkillRequirement("Docker", "preferred"),
        SkillRequirement("Kubernetes", "preferred"),
    ]
    evidences = [_ev("Python", "evidenced"), _ev("SQL", "partial"),
                 _ev("Docker", "partial"), _ev("Kubernetes", "missing")]
    report = build_gap_report(requirements, evidences)
    # (2*1 + 2*0.5 + 1*0.5 + 1*0) / (2+2+1+1) = 3.5 / 6
    assert report.earned_points == pytest.approx(3.5)
    assert report.max_points == pytest.approx(6.0)
    assert report.fit_score == pytest.approx(3.5 / 6)
    assert [item.points for item in report.items] == [2.0, 1.0, 0.5, 0.0]
    assert sum(item.points for item in report.items) == pytest.approx(report.earned_points)
    assert report.items[1].gap_points == pytest.approx(1.0)
    assert report.counts()["required"] == {"evidenced": 1, "partial": 1, "missing": 0}
    assert [i.requirement.canonical for i in report.items_by(level="preferred", evidence="missing")] == ["Kubernetes"]
    rows = report.to_rows()
    assert rows[0]["Mức yêu cầu"] == "Bắt buộc"
    assert rows[3]["Minh chứng"] == "Chưa thấy trong CV"


def test_group_counts_once_using_best_member():
    requirements = [
        SkillRequirement("Python", "required"),
        SkillRequirement("Go", "preferred", group="g1"),
        SkillRequirement("Java", "preferred", group="g1"),
    ]
    evidences = [_ev("Python", "missing"), _ev("Go", "partial"), _ev("Java", "evidenced")]
    report = build_gap_report(requirements, evidences)
    # Python: 2*0; nhóm g1 (trọng số 1) theo Java: 1*1 → 1/3
    assert report.fit_score == pytest.approx(1 / 3)
    go, java = report.items[1], report.items[2]
    assert not go.counted and go.points == 0.0 and "Java" in go.note
    assert java.counted and java.points == 1.0


def test_no_requirements_gives_no_score_and_message():
    report = build_gap_report([], [])
    assert report.fit_score is None
    assert report.message


def test_missing_classification_is_an_error():
    with pytest.raises(ValueError):
        build_gap_report([SkillRequirement("Python", "required")], [])
