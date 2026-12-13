"""Test câu hỏi phỏng vấn bám CV (việc 1) và nhãn nội bộ needs_work (việc 2b).

Không mạng, không khóa API: llm.invoke_structured bị thay bằng bản giả. CV là ví dụ hư cấu
(Trần Văn Hư Cấu, dự án hư cấu, example.com), không chép CV thật.
"""
from __future__ import annotations

import pytest

from career_rag import llm
from career_rag.generation import cv_suggestions, grounding
from career_rag.generation import mock_interview as mi
from career_rag.generation.mock_interview import (
    FeedbackDraft,
    QuestionDraft,
    QuestionDraftList,
    build_cv_context,
    check_question,
    start_interview,
    submit_answer,
)
from career_rag.matching.gap import build_gap_report
from career_rag.matching.schema import SkillEvidence, SkillRequirement
from career_rag.ui import display

CV = """Trần Văn Hư Cấu
Email: hucau@example.com
SĐT: 0900 000 000
KỸ NĂNG
Python, FastAPI, Docker
HỌC VẤN
Đại học Hư Cấu
DỰ ÁN
Hệ thống Đặt Lịch HuCau
- Xây dựng REST API bằng FastAPI cho 300 người dùng thử
KINH NGHIỆM LÀM VIỆC
Thực tập sinh tại Công ty Mẫu Example
- Viết script Python xử lý log
HOẠT ĐỘNG
CLB Lập trình Hư Cấu: tổ chức buổi chia sẻ Git
"""

GAP = build_gap_report(
    [SkillRequirement("FastAPI", "required"), SkillRequirement("Docker", "required"),
     SkillRequirement("Kubernetes", "preferred")],
    [SkillEvidence("FastAPI", "evidenced", quote="Xây dựng REST API bằng FastAPI"),
     SkillEvidence("Docker", "partial", quote="Python, FastAPI, Docker"),
     SkillEvidence("Kubernetes", "missing")],
)


class _FakeLLM:
    def __init__(self, questions=None, feedback=None):
        self.questions = questions
        self.feedback = feedback
        self.prompts: list[str] = []
        self.personal: list[bool] = []

    def __call__(self, prompt, schema, namespace, personal=False):
        self.prompts.append(prompt)
        self.personal.append(personal)
        return self.questions if schema is QuestionDraftList else self.feedback


def test_cv_context_keeps_project_experience_activity_without_contacts():
    context = build_cv_context(CV)
    assert "Hệ thống Đặt Lịch HuCau" in context.text
    assert "Thực tập sinh tại Công ty Mẫu Example" in context.text
    assert "CLB Lập trình Hư Cấu" in context.text  # mục Hoạt động
    assert "hucau@example.com" not in context.text and "0900" not in context.text
    assert "Trần Văn Hư Cấu" not in context.redacted_text  # khối đầu CV bị lược
    assert "Đại học Hư Cấu" not in context.text  # mục học vấn không vào prompt
    assert "Python, FastAPI, Docker" not in context.text  # mục kỹ năng không vào prompt
    assert context.n_redacted_lines >= 3


def test_cv_context_truncated_by_lines():
    context = build_cv_context(CV, max_chars=40)
    assert context.truncated and len(context.text) <= 40
    assert build_cv_context(None).is_empty and build_cv_context("  ").is_empty


def test_prompt_contains_cv_and_personal_cache(monkeypatch):
    fake = _FakeLLM(QuestionDraftList(questions=[]))
    monkeypatch.setattr(llm, "invoke_structured", fake)
    session = start_interview(GAP, "backend", n_questions=3, attach_resources=False, cv_text=CV)
    prompt = fake.prompts[0]
    assert mi.QUESTIONS_PROMPT_VERSION == "interview-questions-v3"
    assert f"[{mi.QUESTIONS_PROMPT_VERSION}]" in prompt
    assert "Hệ thống Đặt Lịch HuCau" in prompt and "cv_quote" in prompt
    assert "hucau@example.com" not in prompt and "Trần Văn Hư Cấu" not in prompt
    assert "KHÔNG giả định" in prompt
    assert fake.personal == [True]  # prompt có CV: không ghi cache đĩa
    assert session.metadata["uses_cv"] is True
    assert session.metadata["n_fallback_questions"] == 3


def test_without_cv_prompt_unchanged_shape_and_disk_cache(monkeypatch):
    fake = _FakeLLM(QuestionDraftList(questions=[]))
    monkeypatch.setattr(llm, "invoke_structured", fake)
    session = start_interview(GAP, "backend", n_questions=2, attach_resources=False)
    assert "CV (mục Dự án" not in fake.prompts[0]
    assert fake.personal == [False]
    assert session.metadata["uses_cv"] is False


def test_grounded_questions_kept_and_invented_ones_replaced(monkeypatch):
    fake = _FakeLLM(QuestionDraftList(questions=[
        # Hợp lệ: đoạn trích có nguyên văn trong CV, tên dự án và con số đều có trong CV.
        QuestionDraft(
            skill="FastAPI",
            question="Trong dự án Hệ thống Đặt Lịch HuCau với 300 người dùng thử, vì sao bạn chọn FastAPI?",
            cv_quote="Xây dựng REST API bằng FastAPI cho 300 người dùng thử",
        ),
        # Bịa đoạn trích (không có trong CV).
        QuestionDraft(
            skill="Docker", question="Bạn đóng gói ứng dụng thế nào?",
            cv_quote="Triển khai Docker trên máy chủ công ty",
        ),
        # Thêm tên riêng và con số không có trong CV.
        QuestionDraft(
            skill="Kubernetes",
            question="Nếu dự án cần chạy trên cụm của Acmecorp với 5000 người dùng, bạn bắt đầu từ đâu?",
            cv_quote="",
        ),
    ]))
    monkeypatch.setattr(llm, "invoke_structured", fake)
    session = start_interview(GAP, "backend", n_questions=3, attach_resources=False, cv_text=CV)
    fastapi, docker, kubernetes = session.questions
    assert fastapi.from_model and fastapi.cv_quote.startswith("Xây dựng REST API")
    assert display.cv_quote_line(fastapi) == f'Dựa trên CV: "{fastapi.cv_quote}"'
    assert not docker.from_model and docker.cv_quote == ""
    assert not kubernetes.from_model and "Kubernetes" in kubernetes.text
    assert display.cv_quote_line(kubernetes) == ""
    assert session.metadata["n_rejected_questions"] == 2
    assert session.metadata["rejected_question_reasons"] == {
        mi.REJECT_NEW_ENTITY: 1, mi.REJECT_NEW_NUMBER: 1, mi.REJECT_QUOTE_NOT_IN_CV: 1,
    }
    assert session.metadata["n_fallback_questions"] == 2
    assert session.metadata["n_questions_with_cv_quote"] == 1


def test_check_question_allows_skill_and_position_names():
    context = build_cv_context(CV)
    assert check_question(
        "Nếu Hệ thống Đặt Lịch HuCau cần Kubernetes, bạn sẽ làm gì?", "", context,
        allowed_terms=["Kubernetes", "backend"],
    ) == []
    # Quote có trong CV nhưng nằm ở dòng liên hệ đã lược thì không hợp lệ.
    assert check_question("Câu hỏi?", "hucau@example.com", context) == [mi.REJECT_QUOTE_NOT_IN_CV]
    # Không có CV: cv_quote phải trống.
    assert check_question("Câu hỏi?", "Xây dựng REST API", build_cv_context(None)) == [
        mi.REJECT_QUOTE_NOT_IN_CV
    ]


def test_grounding_helpers_shared_with_cv_suggestions():
    assert cv_suggestions.new_numbers is grounding.new_numbers
    assert cv_suggestions.new_entities is grounding.new_entities
    assert grounding.new_numbers("giảm 20%", "giảm [X]% trong 3 tháng") == ["3"]


def test_needs_work_label_kept_internal(monkeypatch):
    fake = _FakeLLM(
        QuestionDraftList(questions=[]),
        FeedbackDraft(criteria=[], improvements=["Nêu ví dụ cụ thể."], needs_work=True),
    )
    monkeypatch.setattr(llm, "invoke_structured", fake)
    session = start_interview(GAP, "backend", n_questions=1, attach_resources=False)
    session, feedback = submit_answer(session, "Tôi chưa rõ lắm.")
    assert feedback.needs_work is True
    assert "needs_work" not in feedback.to_markdown() and "củng cố" not in feedback.to_markdown()
    assert "needs_work" in fake.prompts[-1] and mi.FEEDBACK_PROMPT_VERSION in fake.prompts[-1]
    assert fake.personal[-1] is True


def test_empty_answer_has_no_needs_work(monkeypatch):
    monkeypatch.setattr(llm, "invoke_structured", _FakeLLM(QuestionDraftList(questions=[])))
    session = start_interview(GAP, "backend", n_questions=1, attach_resources=False)
    same, feedback = submit_answer(session, "   ")
    assert same is session and feedback.needs_work is False


@pytest.mark.parametrize("quote", ["", "Viết script Python xử lý log"])
def test_question_quote_is_normalized(monkeypatch, quote):
    fake = _FakeLLM(QuestionDraftList(questions=[
        QuestionDraft(skill="FastAPI", question="Bạn dùng FastAPI ra sao?", cv_quote=f"  {quote} "),
    ]))
    monkeypatch.setattr(llm, "invoke_structured", fake)
    session = start_interview(GAP, "backend", n_questions=2, attach_resources=False, cv_text=CV)
    assert session.questions[0].skill == "FastAPI"
    assert session.questions[0].from_model and session.questions[0].cv_quote == quote
