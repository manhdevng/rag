"""Test cho career_rag/extraction/jd_rules.py: trích kỹ năng JD bằng luật, không gọi mạng.

JD trong test là ví dụ hư cấu.
"""
from __future__ import annotations

from career_rag.extraction import jd_rules
from career_rag.extraction.jd_requirements import extract_requirements
from career_rag.extraction.skill_extractor import (
    JD_SECTION_DESCRIPTION,
    JD_SECTION_PREFERRED,
    JD_SECTION_REQUIRED,
    JDLine,
)
from career_rag.matching.normalizer import SkillTaxonomy

TAXONOMY = SkillTaxonomy.from_rows([
    {"canonical": "Python", "aliases": "", "position": "backend", "category": "ngon_ngu_lap_trinh"},
    {"canonical": "Java", "aliases": "", "position": "backend", "category": "ngon_ngu_lap_trinh"},
    {"canonical": "JavaScript", "aliases": "JS", "position": "backend", "category": "ngon_ngu_lap_trinh"},
    {"canonical": "Spring", "aliases": "", "position": "backend", "category": "framework"},
    {"canonical": "Spring Boot", "aliases": "", "position": "backend", "category": "framework"},
    {"canonical": "PostgreSQL", "aliases": "Postgres", "position": "backend", "category": "cong_cu"},
    {"canonical": "MySQL", "aliases": "", "position": "backend", "category": "cong_cu"},
    {"canonical": "Docker", "aliases": "", "position": "backend", "category": "kien_thuc"},
    {"canonical": "Agile / Scrum", "aliases": "Agile;Scrum", "position": "backend", "category": "kien_thuc"},
    {"canonical": "Go", "aliases": "Golang", "position": "backend", "category": "ngon_ngu_lap_trinh"},
    {"canonical": "Power BI", "aliases": "", "position": "data_analyst", "category": "cong_cu"},
])


def extract(lines, position="backend", custom=False):
    return jd_rules.make_rule_extractor(TAXONOMY, position, custom)(lines)


def test_finds_canonical_and_alias_verbatim():
    items = extract([JDLine(1, JD_SECTION_REQUIRED, "Thành thạo Python và Postgres")])
    assert [(i.name, i.line, i.level) for i in items] == [
        ("Python", 1, "required"), ("Postgres", 1, "required"),
    ]


def test_whole_word_and_longest_match():
    items = extract([JDLine(1, JD_SECTION_REQUIRED, "Biết JavaScript, Spring Boot")])
    assert [i.name for i in items] == ["JavaScript", "Spring Boot"]  # không bắt 'Java', 'Spring'


def test_short_names_are_case_sensitive():
    items = extract([JDLine(1, JD_SECTION_REQUIRED, "Sẵn sàng go live sản phẩm; biết Go")])
    assert [i.name for i in items] == ["Go"]


def test_only_skills_of_the_position_unless_custom():
    line = [JDLine(1, JD_SECTION_REQUIRED, "Dùng Power BI và Python")]
    assert [i.name for i in extract(line)] == ["Python"]
    assert [i.name for i in extract(line, position="Vị trí khác", custom=True)] == ["Power BI", "Python"]


def test_preferred_section_and_kind_from_category():
    items = extract([
        JDLine(1, JD_SECTION_PREFERRED, "Docker"),
        JDLine(2, JD_SECTION_DESCRIPTION, "Xây dựng API bằng Spring Boot theo Scrum"),
    ])
    assert [(i.name, i.level, i.kind) for i in items] == [
        ("Docker", "preferred", "other"),
        ("Spring Boot", "required", "tool"),
        ("Scrum", "required", "other"),
    ]


def test_end_to_end_with_extract_requirements():
    jd = (
        "Mô tả công việc:\n- Xây dựng API bằng Spring Boot theo Scrum\n"
        "Yêu cầu:\n- Thành thạo Java; biết Docker là lợi thế\n- PostgreSQL hoặc MySQL\n"
        "Ưu tiên:\n- Biết Golang"
    )
    result = extract_requirements(
        jd, "backend", TAXONOMY, extractor=jd_rules.make_rule_extractor(TAXONOMY, "backend")
    )
    by_name = {r.canonical: r for r in result.requirements}
    # Mục mô tả chỉ nhận công cụ: Spring Boot có, Scrum (kiến thức) bị bỏ.
    assert "Spring Boot" in by_name and "Agile / Scrum" not in by_name
    # Luật từ giảm nhẹ theo mệnh đề: Java bắt buộc, Docker ưu tiên.
    assert by_name["Java"].level == "required"
    assert by_name["Docker"].level == "preferred"
    # Nhóm "chọn một" nhận ra như khi dùng mô hình.
    assert by_name["PostgreSQL"].group and by_name["PostgreSQL"].group == by_name["MySQL"].group
    assert by_name["Go"].level == "preferred"
    assert not result.dropped and not result.unmapped


def test_empty_lines_give_nothing():
    assert extract([]) == []
    assert extract([JDLine(1, JD_SECTION_REQUIRED, "Nhiệt tình, ham học hỏi")]) == []
