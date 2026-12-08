"""Test cho cv_sections.py và evidence_rules.py — CV giả hư cấu, không mạng, không khóa API."""
from __future__ import annotations

import pytest

from career_rag.matching.cv_sections import (
    SECTION_OTHER,
    SECTION_PROJECTS,
    SECTION_SKILLS,
    quote_in_text,
    split_sections,
)
from career_rag.matching.evidence_rules import (
    RuleBasedEvidenceClassifier,
    build_related_skills,
    has_usage_signal,
)
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.matching.schema import EvidenceClassifier, SkillRequirement

FAKE_CV = """Trần Văn Giả
Email: tran.van.gia@example.com | 0900000123

KỸ NĂNG
Python, Docker, Git, JavaScript
Kỹ năng giao tiếp tốt

MÔN HỌC LIÊN QUAN
Cơ sở dữ liệu, Machine Learning

DỰ ÁN CÁ NHÂN
Hệ thống đặt lịch khám (đồ án môn học)
- Xây dựng REST API bằng FastAPI, phục vụ 2.000 người dùng
- Công nghệ: MySQL, Redis
- Thiết kế lược đồ dữ liệu

CHỨNG CHỈ
AWS Certified Cloud Practitioner - Amazon Web Services
"""


def _req(canonical: str, level: str = "required", group: str | None = None) -> SkillRequirement:
    return SkillRequirement(canonical=canonical, level=level, group=group)


def _by_skill(results):
    return {r.canonical: r for r in results}


def test_split_sections_assigns_lines_to_sections():
    lines = split_sections(FAKE_CV)
    sections = {line.text: line.section for line in lines}
    assert sections["Trần Văn Giả"] == SECTION_OTHER
    assert sections["Python, Docker, Git, JavaScript"] == SECTION_SKILLS
    assert sections["- Công nghệ: MySQL, Redis"] == SECTION_PROJECTS


def test_inline_label_opens_section_outside_work_sections():
    lines = split_sections("Mục tiêu nghề nghiệp\nKỹ năng: Docker, Git\n")
    assert lines[-1].section == SECTION_SKILLS


def test_skill_only_in_skills_section_is_partial():
    result = RuleBasedEvidenceClassifier().classify(FAKE_CV, [_req("Docker")])[0]
    assert result.evidence == "partial"
    assert result.quote == "Python, Docker, Git, JavaScript"
    assert result.section == SECTION_SKILLS
    assert quote_in_text(result.quote, FAKE_CV)


def test_skill_in_project_description_is_evidenced():
    result = RuleBasedEvidenceClassifier().classify(FAKE_CV, [_req("FastAPI")])[0]
    assert result.evidence == "evidenced"
    assert "FastAPI" in result.quote
    assert quote_in_text(result.quote, FAKE_CV)


def test_tech_stack_line_in_project_is_evidenced():
    result = RuleBasedEvidenceClassifier().classify(FAKE_CV, [_req("Redis")])[0]
    assert result.evidence == "evidenced"


def test_coursework_is_partial_and_certificate_is_evidenced():
    results = _by_skill(RuleBasedEvidenceClassifier().classify(
        FAKE_CV, [_req("Machine Learning"), _req("AWS")]
    ))
    assert results["Machine Learning"].evidence == "partial"
    assert results["AWS"].evidence == "evidenced"


def test_absent_skill_is_missing_with_empty_quote():
    result = RuleBasedEvidenceClassifier().classify(FAKE_CV, [_req("Kubernetes")])[0]
    assert result.evidence == "missing"
    assert result.quote == ""


def test_word_boundaries_do_not_confuse_java_with_javascript():
    result = RuleBasedEvidenceClassifier().classify(FAKE_CV, [_req("Java")])[0]
    assert result.evidence == "missing"


def test_soft_skill_listed_only_is_partial():
    result = RuleBasedEvidenceClassifier().classify(FAKE_CV, [_req("Giao tiếp")])[0]
    assert result.evidence == "partial"


def test_aliases_from_taxonomy_are_searched():
    taxonomy = SkillTaxonomy.from_rows([
        {"canonical": "PostgreSQL", "aliases": "Postgres", "position": "backend", "category": "database"},
    ])
    cv = "DỰ ÁN\n- Tối ưu truy vấn Postgres giảm 30% thời gian phản hồi\n"
    result = RuleBasedEvidenceClassifier(taxonomy).classify(cv, [_req("PostgreSQL")])[0]
    assert result.evidence == "evidenced"


def test_related_skill_hook_gives_partial():
    related = build_related_skills([("PostgreSQL", "MySQL")])
    classifier = RuleBasedEvidenceClassifier(related_skills=related)
    result = classifier.classify(FAKE_CV, [_req("PostgreSQL")])[0]
    assert result.evidence == "partial"
    assert result.related_skill == "MySQL"
    assert "MySQL" in result.quote
    # Không truyền bảng quan hệ thì không suy ra kỹ năng gần.
    assert RuleBasedEvidenceClassifier().classify(FAKE_CV, [_req("PostgreSQL")])[0].evidence == "missing"


def test_build_related_skills_rejects_different_categories():
    taxonomy = SkillTaxonomy.from_rows([
        {"canonical": "MySQL", "aliases": "", "position": "backend", "category": "database"},
        {"canonical": "Python", "aliases": "", "position": "backend", "category": "language"},
    ])
    with pytest.raises(ValueError):
        build_related_skills([("MySQL", "Python")], taxonomy)


def test_usage_signal():
    assert has_usage_signal("- Xây dựng API bằng FastAPI")
    assert has_usage_signal("Tăng tỉ lệ chuyển đổi 15%")
    assert not has_usage_signal("Python, Docker, Git")


def test_classifier_satisfies_protocol_and_keeps_order():
    classifier = RuleBasedEvidenceClassifier()
    assert isinstance(classifier, EvidenceClassifier)
    names = ["Kubernetes", "Docker", "FastAPI"]
    results = classifier.classify(FAKE_CV, [_req(n) for n in names])
    assert [r.canonical for r in results] == names
    assert all(r.backend == "rule" for r in results)
