"""Test cho jd_requirements.py và skill_extractor.extract_jd_skills — JD giả hư cấu, mô hình giả.

Không mạng, không khóa API: bộ trích giả đọc dòng và trả JDSkillItem; riêng test của
extract_jd_skills thay llm.invoke_structured bằng bản giả.
"""
from __future__ import annotations

import re

import pytest

from career_rag import llm
from career_rag.errors import EmptyJDError, UnsupportedPositionError
from career_rag.extraction import skill_extractor
from career_rag.extraction.jd_requirements import (
    DESCRIPTION_ONLY_WARNING,
    NO_REQUIREMENT_SECTION_WARNING,
    NO_SECTIONS_WARNING,
    extract_requirements,
    find_choice_groups,
    has_softening,
    is_description_heading,
)
from career_rag.extraction.skill_extractor import (
    JD_PROMPT_VERSION,
    JDLine,
    JDSkillItem,
    JDSkillList,
    build_jd_prompt,
    extract_jd_skills,
)
from career_rag.matching.gap import build_gap_report
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.matching.schema import SkillEvidence

TAXONOMY = SkillTaxonomy.from_rows([
    {"canonical": "Python", "aliases": "Python 3", "position": "backend", "category": "language"},
    {"canonical": "Java", "aliases": "", "position": "backend", "category": "language"},
    {"canonical": "Go", "aliases": "Golang", "position": "backend", "category": "language"},
    {"canonical": "Django", "aliases": "", "position": "backend", "category": "framework"},
    {"canonical": "Flask", "aliases": "", "position": "backend", "category": "framework"},
    {"canonical": "FastAPI", "aliases": "", "position": "backend", "category": "framework"},
    {"canonical": "SQL", "aliases": "", "position": "backend;data_analyst", "category": "db"},
    {"canonical": "Docker", "aliases": "", "position": "backend", "category": "devops"},
    {"canonical": "Git", "aliases": "", "position": "backend", "category": "tool"},
    {"canonical": "giao tiếp", "aliases": "", "position": "backend", "category": "soft"},
    {"canonical": "Power BI", "aliases": "PowerBI", "position": "data_analyst", "category": "bi"},
])

VOCAB = ("Python 3", "Python", "Java", "Golang", "Go", "Django", "Flask", "FastAPI", "SQL",
         "Docker", "Git", "Power BI", "Kafka", "Rust", "Python/Django", "giao tiếp")
OTHER_KIND = {"giao tiếp"}


class FakeExtractor:
    """Mô hình giả: tìm từ trong VOCAB ở từng dòng; mức lấy theo `levels`, mặc định required."""

    def __init__(self, vocab=VOCAB, levels=None, extra=()):
        self.vocab = vocab
        self.levels = levels or {}
        self.extra = list(extra)
        self.calls: list[list[JDLine]] = []

    def __call__(self, lines):
        self.calls.append(list(lines))
        items = []
        for line in lines:
            found = []
            for term in self.vocab:
                for m in re.finditer(rf"(?<![\w/]){re.escape(term)}(?![\w/])", line.text):
                    found.append((m.start(), -len(term), term))
            end = -1
            for start, neg_len, term in sorted(found):
                if start >= end:
                    end = start - neg_len
                    items.append(JDSkillItem(
                        name=term, line=line.number, level=self.levels.get(term, "required"),
                        kind="other" if term in OTHER_KIND else "tool",
                    ))
        return items + self.extra


JD = """Backend Developer (Python)

MÔ TẢ CÔNG VIỆC:
- Xây dựng API bằng FastAPI
- Phối hợp, giao tiếp với nhóm sản phẩm

YÊU CẦU CÔNG VIỆC:
- Thành thạo Python 3 và SQL
- Có kinh nghiệm Django hoặc Flask
- Biết Docker là một lợi thế
- Sử dụng Kafka trong hệ thống thực tế

ƯU TIÊN:
- Biết Git, Python
- Từng làm với Java, Golang hoặc Rust

QUYỀN LỢI:
- Lương tháng 13, được học Power BI
"""


def _by(result):
    return {r.canonical: r for r in result.requirements}


def test_one_call_levels_dedupe_and_unmapped():
    extractor = FakeExtractor()
    result = extract_requirements(JD, "backend", TAXONOMY, extractor=extractor)
    reqs = _by(result)

    assert len(extractor.calls) == 1  # một lần gọi cho cả JD
    sections = {line.section for line in extractor.calls[0]}
    assert sections == {"mô tả công việc", "yêu cầu", "ưu tiên"}
    assert not any("Power BI" in line.text for line in extractor.calls[0])  # quyền lợi bị bỏ

    assert reqs["Python"].level == "required" and reqs["Python"].raw == "Python 3"
    assert reqs["SQL"].level == "required"
    assert reqs["Docker"].level == "preferred"  # mô hình bỏ sót, luật từ giảm nhẹ thắng
    assert reqs["Git"].level == "preferred"
    assert reqs["FastAPI"].level == "required"  # công cụ nêu đích danh ở mục mô tả
    assert "giao tiếp" not in reqs  # kỹ năng mềm ở mục mô tả bị bỏ
    assert len(result.requirements) == len(reqs)

    unmapped = {item.raw: item.level for item in result.unmapped}
    assert unmapped == {"Kafka": "required", "Rust": "preferred"}
    assert any("Kafka" in warning for warning in result.warnings)


def test_per_skill_level_in_same_line():
    jd = "Yêu cầu:\n- Thành thạo Python, biết Docker là lợi thế\n- Git\n"
    # Mô hình phân biệt đúng: theo mô hình.
    result = extract_requirements(jd, "backend", TAXONOMY,
                                  extractor=FakeExtractor(levels={"Docker": "preferred"}))
    reqs = _by(result)
    assert reqs["Python"].level == "required" and reqs["Docker"].level == "preferred"
    # Mô hình đánh preferred cho dòng không có từ giảm nhẹ: luật thắng.
    result = extract_requirements(jd, "backend", TAXONOMY,
                                  extractor=FakeExtractor(levels={"Docker": "preferred", "Git": "preferred"}))
    assert _by(result)["Git"].level == "required"
    # Mô hình bỏ sót từ giảm nhẹ: cả mệnh đề thành preferred.
    result = extract_requirements(jd, "backend", TAXONOMY, extractor=FakeExtractor())
    reqs = _by(result)
    assert reqs["Python"].level == "preferred" and reqs["Docker"].level == "preferred"


def test_clause_split_by_semicolon_and_period():
    jd = "Yêu cầu:\n- Thành thạo Python; Docker là điểm cộng\n- Dùng Node.js tốt. Git là lợi thế\n"
    result = extract_requirements(jd, "backend", TAXONOMY, extractor=FakeExtractor())
    reqs = _by(result)
    assert reqs["Python"].level == "required"
    assert reqs["Docker"].level == "preferred"
    assert reqs["Git"].level == "preferred"


def test_hallucinated_names_are_dropped():
    extra = [JDSkillItem(name="Kubernetes", line=1, level="required", kind="tool"),
             JDSkillItem(name="Python", line=99, level="required", kind="tool")]
    result = extract_requirements("Yêu cầu:\n- Python\n", "backend", TAXONOMY,
                                  extractor=FakeExtractor(extra=extra))
    assert [r.canonical for r in result.requirements] == ["Python"]
    assert result.dropped == ("Kubernetes",)
    assert any("Kubernetes" in w for w in result.warnings)


def test_choice_groups_and_gap_counts_group_once():
    result = extract_requirements(JD, "backend", TAXONOMY, extractor=FakeExtractor())
    reqs = _by(result)
    assert reqs["Django"].group is not None and reqs["Django"].group == reqs["Flask"].group
    assert reqs["Java"].group == reqs["Go"].group and reqs["Java"].group != reqs["Django"].group
    assert reqs["Go"].raw == "Golang"
    assert any("Rust" in w and "chọn một" in w for w in result.warnings)
    for name in ("Python", "SQL", "Docker", "Git", "FastAPI"):
        assert reqs[name].group is None

    evidences = [
        SkillEvidence(r.canonical, "evidenced", f"dùng {r.canonical}")
        if r.canonical in ("Django", "Python") else SkillEvidence(r.canonical, "missing")
        for r in result.requirements
    ]
    report = build_gap_report(result.requirements, evidences)
    # Đơn vị bắt buộc: FastAPI, Python, SQL, {Django|Flask}; ưu tiên: Docker, Git, {Java|Go}.
    assert report.max_points == pytest.approx(2 * 4 + 1 * 3)
    assert report.earned_points == pytest.approx(4.0)


def test_standalone_beats_group_and_small_group_dissolves():
    jd = "Yêu cầu:\n- Python\n- Python hoặc Java\n"
    reqs = _by(extract_requirements(jd, "backend", TAXONOMY, extractor=FakeExtractor()))
    assert reqs["Python"].group is None
    assert reqs["Java"].group is None and reqs["Java"].level == "required"


def test_slash_raw_is_split_only_when_all_parts_map():
    result = extract_requirements("Yêu cầu:\n- Python/Django\n", "backend", TAXONOMY,
                                  extractor=FakeExtractor(vocab=("Python/Django",)))
    assert [r.canonical for r in result.requirements] == ["Python", "Django"]

    def kafka(lines):
        return [JDSkillItem(name="Python/Kafka", line=1, level="required", kind="tool")]

    result = extract_requirements("Yêu cầu:\n- Python/Kafka\n", "backend", TAXONOMY, extractor=kafka)
    assert result.requirements == ()
    assert [u.raw for u in result.unmapped] == ["Python/Kafka"]


def test_position_restricts_normalization():
    result = extract_requirements("Yêu cầu:\n- SQL, Power BI, Docker\n", "data_analyst", TAXONOMY,
                                  extractor=FakeExtractor())
    assert [r.canonical for r in result.requirements] == ["SQL", "Power BI"]
    assert [u.raw for u in result.unmapped] == ["Docker"]


def test_section_fallbacks():
    jd = "Cần người biết Python và SQL.\nBiết Docker là điểm cộng."
    result = extract_requirements(jd, "backend", TAXONOMY, extractor=FakeExtractor())
    assert _by(result)["Python"].level == "required" and _by(result)["Docker"].level == "preferred"
    assert NO_SECTIONS_WARNING in result.warnings

    jd = "Mô tả công việc:\n- Phát triển API bằng FastAPI\nQuyền lợi:\n- Lương tốt, học Docker\n"
    result = extract_requirements(jd, "backend", TAXONOMY, extractor=FakeExtractor())
    assert [r.canonical for r in result.requirements] == ["FastAPI"]
    assert DESCRIPTION_ONLY_WARNING in result.warnings

    extractor = FakeExtractor()
    result = extract_requirements("Quyền lợi:\n- Lương tốt\nVề công ty:\n- Fintech\n", "backend",
                                  TAXONOMY, extractor=extractor)
    assert result.requirements == () and result.warnings == (NO_REQUIREMENT_SECTION_WARNING,)
    assert extractor.calls == []


def test_input_errors_are_friendly_and_skip_extractor():
    extractor = FakeExtractor()
    with pytest.raises(EmptyJDError, match="trống"):
        extract_requirements("   \n", "backend", TAXONOMY, extractor=extractor)
    with pytest.raises(UnsupportedPositionError, match="backend, data_analyst"):
        extract_requirements(JD, "frontend", TAXONOMY, extractor=extractor)
    assert extractor.calls == []


def test_helpers():
    assert has_softening("Biết Docker là lợi thế")
    assert has_softening("Experience with Go is a plus")
    assert not has_softening("Thành thạo Python")
    assert is_description_heading("Mô tả công việc")
    assert is_description_heading("Responsibilities")
    assert not is_description_heading("Quyền lợi")
    assert not is_description_heading("Địa điểm công việc")
    assert find_choice_groups("Java, Go hoặc Python", ["Java", "Go", "Python"]) == [["Java", "Go", "Python"]]
    assert find_choice_groups("Python hoặc Java, có kinh nghiệm SQL", ["Python", "Java", "SQL"]) == [["Python", "Java"]]
    assert find_choice_groups("Python, SQL và Docker", ["Python", "SQL", "Docker"]) == []
    assert find_choice_groups("Python và/hoặc Java", ["Python", "Java"]) == []
    assert find_choice_groups("A1 hoặc B1 hoặc C1", ["A1", "B1", "C1"]) == [["A1", "B1", "C1"]]


def test_extract_jd_skills_one_cached_call_on_disk(monkeypatch):
    calls = []

    def fake(prompt, schema, namespace, **kwargs):
        calls.append((prompt, schema, namespace, kwargs))
        return JDSkillList(items=[JDSkillItem(name="Python", line=1, level="required", kind="tool")])

    monkeypatch.setattr(llm, "invoke_structured", fake)
    lines = [JDLine(1, "yêu cầu", "Thành thạo Python")]
    assert [item.name for item in extract_jd_skills(lines)] == ["Python"]
    assert extract_jd_skills([]) == []
    assert len(calls) == 1
    prompt, schema, namespace, kwargs = calls[0]
    assert schema is JDSkillList and namespace == skill_extractor.JD_CACHE_NAMESPACE
    assert not kwargs.get("personal", False)  # JD không phải dữ liệu cá nhân
    assert prompt.startswith(f"[{JD_PROMPT_VERSION}]")
    assert "1. [yêu cầu] Thành thạo Python" in build_jd_prompt(lines)


# --- Hồi quy: nhóm "chọn một" sau ';' và khi mục mô tả nhắc riêng một thành viên ---------

_GROUP_TAXONOMY = SkillTaxonomy.from_rows([
    {"canonical": c, "aliases": "", "position": "backend", "category": "x"}
    for c in ("Python", "SQL", "PostgreSQL", "MySQL", "Redis", "CI/CD", "Docker")
])
_GROUP_VOCAB = ("Python", "SQL", "PostgreSQL", "MySQL", "Redis", "CI/CD", "Docker")
_GROUP_JD = """Backend (mẫu viết tay)

Mô tả công việc
- Làm việc với cơ sở dữ liệu PostgreSQL, viết truy vấn.

Yêu cầu
- Nắm vững Python.
- Biết SQL; sử dụng PostgreSQL hoặc MySQL.

Ưu tiên
- Có kinh nghiệm với Redis.
- Hiểu biết cơ bản về CI/CD.
"""


def test_plain_headings_give_preferred_and_choice_group_after_semicolon():
    result = extract_requirements(
        _GROUP_JD, "backend", _GROUP_TAXONOMY, extractor=FakeExtractor(vocab=_GROUP_VOCAB)
    )
    by = _by(result)
    assert NO_SECTIONS_WARNING not in result.warnings
    assert by["Redis"].level == "preferred"
    assert by["CI/CD"].level == "preferred"
    assert by["SQL"].level == "required" and by["SQL"].group is None
    # Mệnh đề sau ';' xét riêng: SQL không vào nhóm; PostgreSQL/MySQL là một nhóm, dù mục
    # mô tả có nhắc riêng PostgreSQL.
    assert by["PostgreSQL"].group is not None
    assert by["PostgreSQL"].group == by["MySQL"].group
    assert by["PostgreSQL"].level == by["MySQL"].level == "required"


def test_find_choice_groups_semicolon_breaks_chain():
    line = "Biết SQL; sử dụng PostgreSQL hoặc MySQL."
    assert find_choice_groups(line, ["SQL", "PostgreSQL", "MySQL"]) == [["PostgreSQL", "MySQL"]]
