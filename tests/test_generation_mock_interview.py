"""Test phỏng vấn mô phỏng (career_rag/generation/mock_interview.py).

Không mạng, không khóa API: llm.invoke_structured và retriever.retrieve_context bị thay bằng
bản giả. Bảng khoảng cách là dữ liệu giả tự dựng.
"""
from __future__ import annotations

import pytest

from career_rag import llm
from career_rag.generation import mock_interview as mi
from career_rag.generation.mock_interview import (
    CriterionComment,
    FeedbackDraft,
    QuestionDraft,
    QuestionDraftList,
    StrengthDraft,
    has_verdict,
    plan_targets,
    start_interview,
    submit_answer,
)
from career_rag.matching.gap import build_gap_report
from career_rag.matching.schema import SkillEvidence, SkillRequirement
from career_rag.rag import retriever
from career_rag.rag.retriever import RetrievalContext, RetrievedDoc


def _gap(spec):
    requirements = [SkillRequirement(c, lvl, group=g) for c, lvl, _, g in spec]
    evidences = [
        SkillEvidence(c, ev, quote="" if ev == "missing" else f"QUOTE-{c}")
        for c, _, ev, _ in spec
    ]
    return build_gap_report(requirements, evidences)


GAP = _gap([
    ("Python", "required", "evidenced", None),
    ("SQL", "required", "evidenced", None),
    ("Docker", "preferred", "missing", None),
    ("FastAPI", "required", "partial", None),
    ("PostgreSQL", "required", "missing", None),
    ("Redis", "preferred", "partial", None),
])


class _FakeLLM:
    def __init__(self, questions=None, feedback=None):
        self.questions = questions
        self.feedback = feedback
        self.calls = []

    def __call__(self, prompt, schema, namespace, **kwargs):
        self.calls.append((schema, prompt))
        self.personal = getattr(self, "personal", []) + [(schema, kwargs.get("personal", False))]
        if schema is QuestionDraftList:
            return self.questions
        assert schema is FeedbackDraft
        return self.feedback


@pytest.fixture
def no_retrieval(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("không được truy xuất")

    monkeypatch.setattr(retriever, "retrieve_context", fail)


def test_plan_order_required_first_interleaved():
    targets = plan_targets(GAP, 6)
    assert [t.skill for t in targets] == ["Python", "FastAPI", "PostgreSQL", "SQL", "Redis", "Docker"]
    assert [t.kind for t in targets[:3]] == ["experience", "application", "foundation"]


def test_plan_forces_weak_skill_when_cut_short():
    gap = _gap([
        ("Python", "required", "evidenced", None),
        ("SQL", "required", "evidenced", None),
        ("Docker", "preferred", "missing", None),
    ])
    assert [t.skill for t in plan_targets(gap, 2)] == ["Python", "Docker"]


def test_plan_skips_uncounted_group_member():
    gap = _gap([
        ("MySQL", "required", "evidenced", "db"),
        ("PostgreSQL", "required", "missing", "db"),
    ])
    assert [t.skill for t in plan_targets(gap, 5)] == ["MySQL"]


def test_start_interview_count_order_and_fallback(monkeypatch, no_retrieval):
    fake = _FakeLLM(questions=QuestionDraftList(questions=[
        QuestionDraft(skill="fastapi", question="FastAPI khác Flask ở đâu? Xem https://x.example"),
        QuestionDraft(skill="Python", question="Kể về dự án Python của bạn."),
        QuestionDraft(skill="Kubernetes", question="Câu ngoài danh sách"),
    ]))
    monkeypatch.setattr(llm, "invoke_structured", fake)
    session = start_interview(GAP, "backend", n_questions=3, attach_resources=False)
    assert [q.skill for q in session.questions] == ["Python", "FastAPI", "PostgreSQL"]
    assert [q.index for q in session.questions] == [0, 1, 2]
    assert "https://" not in session.questions[1].text
    assert session.questions[2].from_model is False and "PostgreSQL" in session.questions[2].text
    assert session.metadata["dropped_skills"] == ["Kubernetes"]
    assert session.metadata["n_fallback_questions"] == 1
    assert "QUOTE-" not in fake.calls[0][1]  # prompt không chứa nội dung CV (quote)


def test_question_count_limits(monkeypatch, no_retrieval):
    monkeypatch.setattr(llm, "invoke_structured", _FakeLLM(QuestionDraftList(questions=[])))
    with pytest.raises(ValueError):
        start_interview(GAP, "backend", n_questions=0, attach_resources=False)
    with pytest.raises(ValueError):
        start_interview(GAP, "backend", n_questions=99, attach_resources=False)
    session = start_interview(GAP, "backend", n_questions=10, attach_resources=False)
    assert len(session.questions) == 6  # không độn thêm khi JD có ít kỹ năng hơn


def test_resources_attached_from_store(monkeypatch):
    def fake_retrieve(query, use_rag=True, position=None, skills=None, k=None, **kwargs):
        skill = skills[0]
        docs = [] if skill == "FastAPI" else [RetrievedDoc(
            title=f"Khóa {skill}", publisher="NXB", url=f"https://example.org/{skill}",
            score=0.9, metadata={"skills": skill},
        )]
        return RetrievalContext(query=query, use_rag=True, docs=docs)

    monkeypatch.setattr(retriever, "retrieve_context", fake_retrieve)
    monkeypatch.setattr(llm, "invoke_structured", _FakeLLM(QuestionDraftList(questions=[])))
    session = start_interview(GAP, "backend", n_questions=2)
    assert session.questions[0].sources[0]["url"] == "https://example.org/Python"
    assert session.questions[1].sources == () and session.questions[1].note == mi.NO_RESOURCES_NOTE
    assert [s["url"] for s in session.sources] == ["https://example.org/Python"]


def _session(monkeypatch):
    monkeypatch.setattr(llm, "invoke_structured", _FakeLLM(QuestionDraftList(questions=[])))
    return start_interview(GAP, "backend", n_questions=2, attach_resources=False)


def test_feedback_has_no_score_or_hiring_verdict(monkeypatch, no_retrieval):
    session = _session(monkeypatch)
    answer = "Tôi dùng Python viết script làm sạch dữ liệu cho đồ án môn học."
    fake = _FakeLLM(feedback=FeedbackDraft(
        criteria=[
            CriterionComment(criterion="relevance", comment="Trả lời đúng câu hỏi. Điểm: 7/10."),
            CriterionComment(criterion="example", comment="Có ví dụ đồ án. Bạn nên được tuyển."),
        ],
        strengths=[
            StrengthDraft(quote="viết script làm sạch dữ liệu", comment="Nêu việc cụ thể."),
            StrengthDraft(quote="dẫn dắt nhóm 10 người", comment="Kinh nghiệm lãnh đạo."),
        ],
        improvements=["Nêu kết quả đo được.", "Ứng viên này xếp hạng cao."],
        answer_outline=["Bối cảnh: [tên đồ án]", "Kết quả: [kết quả đo được]"],
    ))
    monkeypatch.setattr(llm, "invoke_structured", fake)
    new_session, feedback = submit_answer(session, answer)

    text = feedback.to_markdown()
    assert not has_verdict(text.replace(mi.FEEDBACK_DISCLAIMER, ""))
    assert feedback.removed_verdicts == 3
    assert [c[0] for c in feedback.criteria] == ["relevance", "specificity", "example"]
    assert feedback.criteria[1][2] == mi.CRITERION_MISSING_NOTE
    # Điểm mạnh bịa (không có trong câu trả lời) bị bỏ.
    assert [s[0] for s in feedback.strengths] == ["viết script làm sạch dữ liệu"]
    assert feedback.dropped_strengths == 1
    assert feedback.answer_outline == ("Bối cảnh: [tên đồ án]", "Kết quả: [kết quả đo được]")
    # Phiên cũ không đổi; phiên mới chuyển sang câu tiếp theo.
    assert session.turns == () and session.next_index == 0
    assert new_session.next_index == 1 and new_session.turns[0].answer == answer
    prompt = fake.calls[0][1]
    assert answer in prompt and "không cho điểm" in prompt.casefold()
    assert fake.personal == [(FeedbackDraft, True)]  # câu trả lời không ghi cache đĩa


def test_outline_with_invented_numbers_dropped(monkeypatch, no_retrieval):
    session = _session(monkeypatch)
    monkeypatch.setattr(llm, "invoke_structured", _FakeLLM(feedback=FeedbackDraft(
        criteria=[], answer_outline=["Tôi đã giảm 40% thời gian xử lý"],
    )))
    _, feedback = submit_answer(session, "Tôi biết Python.")
    assert feedback.outline_dropped and feedback.answer_outline == ()


def test_empty_answer_skips_llm_and_keeps_question(monkeypatch, no_retrieval):
    session = _session(monkeypatch)
    fake = _FakeLLM()
    monkeypatch.setattr(llm, "invoke_structured", fake)
    same, feedback = submit_answer(session, "   ")
    assert fake.calls == [] and same is session
    assert feedback.message == mi.EMPTY_ANSWER_MESSAGE


def test_finished_session(monkeypatch, no_retrieval):
    session = _session(monkeypatch)
    monkeypatch.setattr(llm, "invoke_structured", _FakeLLM(feedback=FeedbackDraft(criteria=[])))
    for _ in range(2):
        session, _ = submit_answer(session, "Câu trả lời.")
    assert session.is_finished and session.current_question is None
    with pytest.raises(ValueError):
        submit_answer(session, "Thêm nữa")


def test_has_verdict_patterns():
    assert has_verdict("Bạn đạt 8/10")
    assert has_verdict("Không nên tuyển ứng viên này")
    assert not has_verdict("Hãy nêu rõ kết quả và vai trò của bạn trong nhóm.")


# ---------------------------------------------------------------- kỹ năng người dùng tự xác nhận

def test_confirmed_missing_skill_becomes_proof_question():
    # PostgreSQL (missing) đã xác nhận: xếp như partial, hỏi để chứng minh, nhãn CV giữ nguyên.
    targets = plan_targets(GAP, 6, confirmed=["PostgreSQL"])
    assert [t.skill for t in targets] == ["Python", "FastAPI", "SQL", "PostgreSQL", "Redis", "Docker"]
    postgres = targets[3]
    assert postgres.confirmed and postgres.evidence == "missing"
    assert postgres.kind == mi.PROOF_KIND and postgres.planning_evidence == "partial"
    # Kỹ năng evidenced được "xác nhận" thêm không đổi gì.
    assert plan_targets(GAP, 6, confirmed=["Python"]) == plan_targets(GAP, 6)


def test_confirmed_skill_still_counts_as_weak_when_cut_short():
    gap = _gap([
        ("Python", "required", "evidenced", None),
        ("SQL", "required", "evidenced", None),
        ("Docker", "preferred", "missing", None),
    ])
    targets = plan_targets(gap, 2, confirmed=["docker"])
    assert [t.skill for t in targets] == ["Python", "Docker"]
    assert targets[1].kind == mi.PROOF_KIND


def test_confirmed_group_member_replaces_counted_member():
    gap = _gap([
        ("Flask", "required", "missing", "web"),
        ("Django", "required", "missing", "web"),
    ])
    assert [t.skill for t in plan_targets(gap, 3)] == ["Flask"]
    targets = plan_targets(gap, 3, confirmed=["Django"])
    assert [(t.skill, t.kind) for t in targets] == [("Django", mi.PROOF_KIND)]


def test_start_interview_with_confirmed_skill(monkeypatch, no_retrieval):
    fake = _FakeLLM(questions=QuestionDraftList(questions=[]))
    monkeypatch.setattr(llm, "invoke_structured", fake)
    session = start_interview(
        GAP, "backend", n_questions=6, attach_resources=False, confirmed_skills=["PostgreSQL"]
    )
    question = next(q for q in session.questions if q.skill == "PostgreSQL")
    assert question.confirmed and question.kind == mi.PROOF_KIND and question.evidence == "missing"
    assert question.from_model is False and "PostgreSQL" in question.text  # câu mẫu dạng chứng minh
    assert session.metadata["n_confirmed_skills"] == 1
    assert session.metadata["n_proof_questions"] == 1
    prompt = fake.calls[0][1]
    assert f"[{mi.QUESTIONS_PROMPT_VERSION}]" in prompt
    assert "người dùng tự xác nhận có kỹ năng này" in prompt

    feedback_prompt = mi.build_feedback_prompt("backend", question, "Tôi đã dùng nó.")
    assert "người dùng tự xác nhận có kỹ năng này" in feedback_prompt
    other = next(q for q in session.questions if q.skill == "Docker")
    assert "tự xác nhận" not in mi.build_feedback_prompt("backend", other, "Câu trả lời.")
