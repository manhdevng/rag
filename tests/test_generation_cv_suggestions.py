"""Test gợi ý sửa CV (career_rag/generation/cv_suggestions.py) và chỉ số 7.

Không mạng, không khóa API: llm.invoke_structured bị thay bằng bản giả. CV và bảng khoảng
cách là dữ liệu giả tự dựng (thông tin liên hệ hư cấu), không đọc data/.
"""
from __future__ import annotations

import pytest

from career_rag import llm
from career_rag.extraction.cv_redaction import redact_contact_lines
from career_rag.generation import cv_suggestions as cs
from career_rag.generation.cv_suggestions import (
    CVSuggestionDraft,
    EditDraft,
    new_entities,
    new_numbers,
    suggest_cv_edits,
)
from career_rag.matching.gap import build_gap_report
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.matching.schema import SkillEvidence, SkillRequirement
from evaluation.generation_metrics import evaluate_cv_suggestions

CV = """Nguyễn Văn Mẫu
Email: mau.nguyen@example.com | SĐT: 0900 000 001
Hà Nội

KỸ NĂNG
Python, SQL, Git, Docker

DỰ ÁN
Ứng dụng quản lý thư viện (2023)
- Viết API bằng Python và FastAPI cho 200 người dùng
- Tham gia nhóm 4 người làm giao diện
"""

LINE_API = "Viết API bằng Python và FastAPI cho 200 người dùng"
LINE_TEAM = "Tham gia nhóm 4 người làm giao diện"


def _gap():
    spec = [
        ("Python", "required", "evidenced", "Viết API bằng Python"),
        ("FastAPI", "required", "evidenced", "FastAPI"),
        ("Docker", "preferred", "partial", "Docker"),
        ("Kubernetes", "preferred", "missing", ""),
        ("PostgreSQL", "required", "missing", ""),
    ]
    requirements = [SkillRequirement(c, lvl) for c, lvl, _, _ in spec]
    evidences = [SkillEvidence(c, ev, quote=q) for c, _, ev, q in spec]
    return build_gap_report(requirements, evidences)


def _fake_llm(monkeypatch, edits, summary=""):
    seen = {"calls": 0, "prompt": ""}

    def fake(prompt, schema, namespace, **kwargs):
        assert schema is CVSuggestionDraft
        seen["calls"] += 1
        seen["prompt"] = prompt
        seen["personal"] = kwargs.get("personal", False)
        return CVSuggestionDraft(summary=summary, edits=edits)

    monkeypatch.setattr(llm, "invoke_structured", fake)
    return seen


def _edit(original, suggested, skill=""):
    return EditDraft(original=original, suggested=suggested, reason="Khớp JD hơn", target_skill=skill)


def test_valid_rewrite_kept_with_section(monkeypatch):
    seen = _fake_llm(monkeypatch, [_edit(LINE_API, "Xây dựng API bằng Python và FastAPI phục vụ 200 người dùng", "fastapi")])
    result = suggest_cv_edits(CV, _gap(), "backend")
    assert seen["personal"] is True  # prompt chứa CV: không ghi cache đĩa
    assert len(result.edits) == 1
    edit = result.edits[0]
    assert edit.section == "projects"
    assert edit.target_skill == "FastAPI"
    assert result.rejected == () and result.kept_violations == ()
    assert result.sources == () and result.message == cs.NO_SOURCES_MESSAGE
    assert result.metadata["prompt_version"] == cs.PROMPT_VERSION


def test_original_not_in_cv_rejected(monkeypatch):
    _fake_llm(monkeypatch, [_edit("Phát triển hệ thống thanh toán", "Phát triển hệ thống thanh toán an toàn")])
    result = suggest_cv_edits(CV, _gap(), "backend")
    assert result.edits == ()
    assert result.rejected[0].reasons == (cs.REASON_ORIGINAL_NOT_IN_CV,)
    assert not result.rejected[0].is_fabrication
    assert result.message == cs.ALL_REJECTED_MESSAGE


def test_unconfirmed_skill_rejected_and_counted(monkeypatch):
    _fake_llm(monkeypatch, [
        _edit(LINE_API, "Viết API bằng Python, FastAPI và PostgreSQL cho 200 người dùng"),
        _edit(LINE_TEAM, "Phối hợp nhóm 4 người làm giao diện"),
    ])
    result = suggest_cv_edits(CV, _gap(), "backend")
    assert [e.original for e in result.edits] == [LINE_TEAM]
    rejected = result.rejected[0]
    assert cs.REASON_UNCONFIRMED_SKILL in rejected.reasons
    assert any("PostgreSQL" in d for d in rejected.details)
    assert result.n_raw_unconfirmed_skills == 1

    metrics = evaluate_cv_suggestions([result])
    assert metrics.n_raw_edits == 2 and metrics.n_kept_edits == 1
    assert metrics.unconfirmed_skill_rate_before == 0.5
    assert metrics.fabrication_rate_after == 0.0
    assert metrics.reason_counts == {cs.REASON_UNCONFIRMED_SKILL: 1}


def test_confirmed_skill_allowed(monkeypatch):
    _fake_llm(monkeypatch, [_edit(LINE_API, "Viết API bằng Python, FastAPI và PostgreSQL cho 200 người dùng")])
    result = suggest_cv_edits(CV, _gap(), "backend", confirmed_skills=["postgresql"])
    assert len(result.edits) == 1
    hint = next(h for h in result.hints if h.skill == "PostgreSQL")
    assert hint.confirmed


def test_confirmed_skill_normalized_through_taxonomy(monkeypatch):
    taxonomy = SkillTaxonomy.from_rows([
        {"canonical": "PostgreSQL", "aliases": "Postgres", "position": "backend"},
        {"canonical": "Redis", "aliases": "", "position": "backend"},
    ])
    _fake_llm(monkeypatch, [
        _edit(LINE_API, "Viết API bằng Python, FastAPI và Postgres cho 200 người dùng"),
        _edit(LINE_TEAM, "Tham gia nhóm 4 người làm giao diện, dùng Redis"),
    ])
    result = suggest_cv_edits(CV, _gap(), "backend", confirmed_skills=["Postgres"], taxonomy=taxonomy)
    assert [e.original for e in result.edits] == [LINE_API]
    # Redis chỉ có trong danh mục (không có trong JD) vẫn bị bắt.
    assert cs.REASON_UNCONFIRMED_SKILL in result.rejected[0].reasons


def test_skill_moved_from_skill_list_into_project_rejected_by_default(monkeypatch):
    edits = [_edit(LINE_TEAM, "Tham gia nhóm 4 người làm giao diện, đóng gói bằng Docker")]
    _fake_llm(monkeypatch, edits)
    strict = suggest_cv_edits(CV, _gap(), "backend")
    assert strict.rejected[0].reasons == (cs.REASON_SKILL_NOT_IN_ORIGINAL,)
    _fake_llm(monkeypatch, edits)
    loose = suggest_cv_edits(CV, _gap(), "backend", skill_scope=cs.SKILL_SCOPE_CV)
    assert len(loose.edits) == 1


def test_new_numbers_and_entities_blocked_but_placeholders_allowed(monkeypatch):
    _fake_llm(monkeypatch, [
        _edit(LINE_TEAM, "Dẫn dắt nhóm 4 người làm giao diện trong 6 tháng"),
        _edit(LINE_TEAM.replace("4", "4"), "Tham gia nhóm 4 người làm giao diện tại Công ty Viettel"),
        _edit(LINE_API, "Viết API bằng Python và FastAPI cho 200 người dùng, giảm [X]% thời gian phản hồi"),
    ])
    result = suggest_cv_edits(CV, _gap(), "backend")
    reasons = [r.reasons for r in result.rejected]
    # "Dẫn dắt" từ "Tham gia" còn bị bắt thêm là phóng đại vai trò (prompt v2).
    assert (cs.REASON_NEW_NUMBER, cs.REASON_STRONGER_CLAIM) in reasons
    assert any(cs.REASON_NEW_ENTITY in r for r in reasons)
    assert [e.original for e in result.edits] == [LINE_API]


def test_heuristics_directly():
    assert new_numbers("cho 2.000 người dùng", "phục vụ 2000 người dùng") == []
    assert new_numbers("cho 200 người", "cho 200 người, tăng 30%") == ["30"]
    assert new_entities("Làm việc tại FPT Software", "Làm việc", "CV không có") == ["FPT", "Software"]
    assert new_entities("Xây dựng API", "Viết API", "Viết API") == []


def test_unchanged_and_duplicate_rejected(monkeypatch):
    _fake_llm(monkeypatch, [
        _edit(LINE_TEAM, LINE_TEAM),
        _edit(LINE_API, "Xây dựng API bằng Python và FastAPI cho 200 người dùng"),
        _edit(LINE_API, "Phát triển API bằng Python và FastAPI cho 200 người dùng"),
    ])
    result = suggest_cv_edits(CV, _gap(), "backend")
    assert len(result.edits) == 1
    assert [r.reasons for r in result.rejected] == [(cs.REASON_UNCHANGED,), (cs.REASON_DUPLICATE,)]
    assert evaluate_cv_suggestions([result]).n_raw_fabrications == 0


def test_contact_lines_not_in_prompt(monkeypatch):
    seen = _fake_llm(monkeypatch, [])
    result = suggest_cv_edits(CV, _gap(), "backend")
    prompt = seen["prompt"]
    for secret in ("mau.nguyen@example.com", "0900 000 001", "Nguyễn Văn Mẫu", "Hà Nội"):
        assert secret not in prompt
    assert LINE_API in prompt
    assert result.metadata["n_redacted_lines"] == 3
    # Quote trỏ vào dòng liên hệ không bao giờ được giữ.
    _fake_llm(monkeypatch, [_edit("Email: mau.nguyen@example.com", "Email: mau@example.com")])
    assert suggest_cv_edits(CV, _gap(), "backend").edits == ()


def test_redact_personal_block_and_inline_contacts():
    text = "THÔNG TIN CÁ NHÂN\nHọ tên: A\nNgày sinh: 01/01/2003\nKỸ NĂNG\nPython\nLiên lạc 0900000002\n"
    redacted = redact_contact_lines(text)
    assert redacted.text == "KỸ NĂNG\nPython"
    assert redacted.n_removed == 4


def test_missing_skills_not_in_prompt_and_hints_ordered(monkeypatch):
    seen = _fake_llm(monkeypatch, [])
    result = suggest_cv_edits(CV, _gap(), "backend")
    assert "Kubernetes" not in seen["prompt"] and "PostgreSQL" not in seen["prompt"]
    assert [h.skill for h in result.hints] == ["PostgreSQL", "Docker", "Kubernetes"]
    assert "Nếu bạn đã có" in result.hints[0].text


def test_summary_with_unconfirmed_skill_dropped(monkeypatch):
    _fake_llm(monkeypatch, [], summary="CV nên nêu kinh nghiệm Kubernetes.")
    result = suggest_cv_edits(CV, _gap(), "backend")
    assert result.summary == "" and result.metadata["summary_dropped"]


def test_no_requirements_skips_llm(monkeypatch):
    seen = _fake_llm(monkeypatch, [])
    result = suggest_cv_edits(CV, build_gap_report([], []), "backend")
    assert seen["calls"] == 0 and result.message == cs.NO_REQUIREMENTS_MESSAGE


def test_invalid_inputs():
    with pytest.raises(ValueError):
        suggest_cv_edits("   ", _gap(), "backend")
    with pytest.raises(ValueError):
        suggest_cv_edits(CV, _gap(), "backend", skill_scope="khác")


# --- Hồi quy: mục của câu gốc trải hai dòng PDF; phóng đại vai trò ----------------------

CV_WRAPPED = """KINH NGHIỆM
Thực tập Backend
• Viết API đăng nhập bằng Python và kiểm tra các trường
hợp lỗi đầu vào.
DỰ ÁN
• Viết unit test cho chức năng đặt hàng; nhóm ba người
cùng chạy thử.
"""


def test_section_found_when_original_spans_pdf_line_break():
    assert cs._section_of(
        "• Viết API đăng nhập bằng Python và kiểm tra các trường "
        "hợp lỗi đầu vào.", CV_WRAPPED,
    ) == "experience"
    assert cs._section_of(
        "Viết unit test cho chức năng đặt hàng; nhóm ba người "
        "cùng chạy thử.", CV_WRAPPED,
    ) == "projects"
    assert cs._section_of("Câu không có trong CV", CV_WRAPPED) == "other"


def test_stronger_claim_rejected_and_counted_as_fabrication(monkeypatch):
    original = "Viết truy vấn SQL cho báo cáo đơn hàng"
    cv = f"KINH NGHIỆM\n- {original}\n- {LINE_API}\n"
    _fake_llm(monkeypatch, [
        _edit(original, "Tối ưu và viết truy vấn SQL cho báo cáo đơn hàng"),
        _edit(LINE_API, "Xây dựng API bằng Python và FastAPI phục vụ 200 người dùng"),
    ])
    result = suggest_cv_edits(cv, _gap(), "backend")
    assert [e.original for e in result.edits] == [LINE_API]
    assert result.edits[0].section == "experience"
    assert result.rejected[0].reasons == (cs.REASON_STRONGER_CLAIM,)
    assert result.rejected[0].is_fabrication
    assert cs.REASON_STRONGER_CLAIM in cs.FABRICATION_REASONS


def test_stronger_claims_heuristic():
    assert cs.stronger_claims("Viết truy vấn SQL", "Tối ưu hóa truy vấn SQL") == ["tối ưu hóa"]
    assert cs.stronger_claims("Tối ưu truy vấn", "Tối ưu và viết truy vấn") == []
    assert cs.stronger_claims("Tham gia nhóm", "Dẫn dắt nhóm") == ["dẫn dắt"]
    # Chỗ trống [...] không tính; từ đồng nghĩa cùng mức không bị bắt.
    assert cs.stronger_claims("Viết API", "Xây dựng API, [tối ưu nếu đúng]") == []
    assert cs.stronger_claims("Phát triển API", "Xây dựng và phát triển API") == []


def test_prompt_v2_forbids_stronger_verbs():
    prompt = cs.build_prompt("KINH NGHIỆM\n- Viết API", _gap(), "backend", (), 3)
    assert cs.PROMPT_VERSION == "cv-suggestions-v2" and "[cv-suggestions-v2]" in prompt
    assert "tối ưu" in prompt and "chịu trách nhiệm chính" in prompt
