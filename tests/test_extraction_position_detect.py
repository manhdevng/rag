"""Test nhận diện vị trí từ JD (career_rag/extraction/position_detect.py).

Không mạng, không khóa API: mô hình là hàm `classify` giả hoặc llm.invoke_structured giả.
Danh mục là bảng nhỏ hư cấu; mã vị trí "vi_tri_a", "vi_tri_b" cố ý không trùng vị trí thật để
kiểm tra code không viết cứng tên vị trí nào.
"""
from __future__ import annotations

import pytest

from career_rag import config, errors, llm
from career_rag.extraction import position_detect as pd
from career_rag.extraction.position_detect import PositionDraft, detect_position
from career_rag.matching.normalizer import SkillTaxonomy

TAXONOMY = SkillTaxonomy.from_rows([
    {"canonical": "Python", "aliases": "", "position": "vi_tri_a"},
    {"canonical": "FastAPI", "aliases": "", "position": "vi_tri_a"},
    {"canonical": "Docker", "aliases": "", "position": "vi_tri_a"},
    {"canonical": "SQL", "aliases": "", "position": "vi_tri_a;vi_tri_b"},
    {"canonical": "Power BI", "aliases": "PowerBI", "position": "vi_tri_b"},
    {"canonical": "Excel", "aliases": "", "position": "vi_tri_b"},
])
JD_A = "Lập trình viên dịch vụ\nYêu cầu:\n- Python, FastAPI, Docker và SQL"
JD_OTHER = "Kỹ sư kiểm thử phần mềm\nYêu cầu:\n- Viết test case, dùng Selenium và SQL"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("không được gọi mô hình thật")

    monkeypatch.setattr(llm, "get_chat_model", fail)
    monkeypatch.setattr(config, "LLM_PROVIDER", "google")
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "khoa-gia")


def test_clear_match_returns_catalog_code():
    seen = {}

    def classify(prompt):
        seen["prompt"] = prompt
        return PositionDraft(position_code="vi_tri_a", is_clear_match=True, job_title="Lập trình viên dịch vụ")

    detection = detect_position(JD_A, TAXONOMY, classify=classify)
    assert detection.code == "vi_tri_a" and detection.is_catalog
    assert detection.position == "vi_tri_a" and detection.method == pd.METHOD_LLM
    # Danh sách vị trí trong prompt lấy từ danh mục.
    assert "- vi_tri_a: kỹ năng tiêu biểu: Docker, FastAPI, Python, SQL" in seen["prompt"]
    assert "- vi_tri_b:" in seen["prompt"]


def test_unclear_or_unknown_code_is_custom_position():
    for draft in (
        PositionDraft(position_code="vi_tri_a", is_clear_match=False, job_title="Kỹ sư kiểm thử phần mềm"),
        PositionDraft(position_code="ma_khong_co", is_clear_match=True, job_title="Kỹ sư kiểm thử phần mềm"),
        PositionDraft(position_code="", is_clear_match=False, job_title="Kỹ sư kiểm thử phần mềm"),
    ):
        detection = detect_position(JD_OTHER, TAXONOMY, classify=lambda prompt, d=draft: d)
        assert detection.code is None and not detection.is_catalog
        assert detection.title == "Kỹ sư kiểm thử phần mềm"
        assert detection.position == "Kỹ sư kiểm thử phần mềm"


def test_title_hint_from_link_preferred():
    detection = detect_position(
        JD_OTHER, TAXONOMY, title_hint="QA Engineer - Công ty Hư Cấu A",
        classify=lambda prompt: PositionDraft(job_title="Kỹ sư kiểm thử phần mềm"),
    )
    assert detection.title == "QA Engineer - Công ty Hư Cấu A"


def test_invented_title_not_used():
    detection = detect_position(
        JD_OTHER, TAXONOMY, classify=lambda prompt: PositionDraft(job_title="Giám đốc công nghệ"),
    )
    assert detection.title == "Kỹ sư kiểm thử phần mềm"  # dòng đầu của JD, không phải tên bịa


def test_title_falls_back_to_default_when_jd_has_no_short_first_line():
    jd = "Yêu cầu:\n- Selenium"
    detection = detect_position(jd, TAXONOMY, classify=lambda prompt: PositionDraft())
    assert detection.title == pd.DEFAULT_CUSTOM_TITLE


def test_default_classifier_goes_through_llm_with_cache_namespace(monkeypatch):
    calls = []

    def fake(prompt, schema, namespace):
        calls.append((schema, namespace))
        return PositionDraft(position_code="vi_tri_b", is_clear_match=True)

    monkeypatch.setattr(llm, "invoke_structured", fake)
    detection = detect_position("Chuyên viên báo cáo\n- Excel, Power BI, SQL", TAXONOMY)
    assert detection.code == "vi_tri_b"
    assert calls == [(PositionDraft, pd.CACHE_NAMESPACE)]


def test_model_failure_falls_back_to_rules():
    detection = detect_position(JD_A, TAXONOMY)  # get_chat_model báo lỗi
    assert detection.method == pd.METHOD_RULES
    assert detection.code == "vi_tri_a"  # 4 kỹ năng của vi_tri_a, 1 của vi_tri_b
    assert "RuntimeError" in detection.note


def test_missing_key_falls_back_to_rules_without_calling_model(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "")
    monkeypatch.setattr(llm, "invoke_structured", lambda *a, **k: pytest.fail("không được gọi mô hình"))
    detection = detect_position(JD_OTHER, TAXONOMY)
    assert detection.method == pd.METHOD_RULES
    assert detection.code is None  # chỉ 1 kỹ năng của danh mục: không đủ rõ
    assert detection.title == "Kỹ sư kiểm thử phần mềm"
    assert "khóa API" in detection.note


def test_rules_need_clear_lead():
    assert pd.detect_by_rules("Python, FastAPI, Docker", TAXONOMY) == "vi_tri_a"
    assert pd.detect_by_rules("Python, FastAPI, Excel, PowerBI", TAXONOMY) is None  # 2 vs 2
    assert pd.detect_by_rules("Excel, PowerBI, SQL", TAXONOMY) == "vi_tri_b"  # 3 kỹ năng, 2 riêng vs 0


def test_shared_skills_do_not_decide_position():
    rows = [
        {"canonical": "Python", "aliases": "", "position": "vi_tri_a"},
        {"canonical": "Docker", "aliases": "", "position": "vi_tri_a"},
        {"canonical": "Excel", "aliases": "", "position": "vi_tri_b"},
        {"canonical": "Power BI", "aliases": "", "position": "vi_tri_b"},
        {"canonical": "SQL", "aliases": "", "position": "vi_tri_a;vi_tri_b"},
        {"canonical": "Giao tiếp", "aliases": "", "position": "vi_tri_a;vi_tri_b"},
        {"canonical": "Làm việc nhóm", "aliases": "", "position": "vi_tri_a;vi_tri_b"},
    ]
    taxonomy = SkillTaxonomy.from_rows(rows)
    shared = "SQL, giao tiếp, làm việc nhóm"
    # Kỹ năng chung không làm lu mờ vị trí rõ ràng (đếm gộp sẽ là 5 vs 3, không đủ gấp đôi).
    assert pd.detect_by_rules(f"Excel, Power BI, {shared}", taxonomy) == "vi_tri_b"
    # Chỉ có kỹ năng chung, hoặc thêm đúng một kỹ năng riêng, thì chưa đủ rõ.
    assert pd.detect_by_rules(shared, taxonomy) is None
    assert pd.detect_by_rules(f"Excel, {shared}", taxonomy) is None


def test_empty_jd_rejected():
    with pytest.raises(errors.EmptyJDError):
        detect_position("   ", TAXONOMY, classify=lambda prompt: PositionDraft())
