"""Test trả lời câu hỏi thêm (career_rag/generation/chat_answer.py): không gọi mô hình thật."""
from __future__ import annotations

from career_rag import llm
from career_rag.generation import chat_answer
from career_rag.matching.gap import GapItem, GapReport
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.matching.schema import SkillEvidence, SkillRequirement
from career_rag.rag import retriever
from career_rag.rag.retriever import RetrievedDoc

TAXONOMY = SkillTaxonomy.from_rows([
    {"canonical": "Docker", "aliases": "docker container", "position": "backend"},
    {"canonical": "PostgreSQL", "aliases": "postgres", "position": "backend"},
    {"canonical": "Python", "aliases": "", "position": "backend"},
])


def item(skill: str, evidence: str, level: str = "required") -> GapItem:
    return GapItem(
        requirement=SkillRequirement(canonical=skill, level=level),
        evidence=SkillEvidence(canonical=skill, evidence=evidence,
                               quote="" if evidence == "missing" else f"Dùng {skill} (hư cấu)"),
        weight=1.0, credit=0.0, points=0.0, max_points=1.0, counted=True,
    )


REPORT = GapReport(
    items=(item("Python", "evidenced"), item("Docker", "missing"), item("PostgreSQL", "partial")),
    earned_points=1.0, max_points=3.0,
)
DOC = RetrievedDoc(title="Khóa Docker hư cấu", publisher="NXB Hư Cấu",
                   url="https://example.org/docker", score=0.9, metadata={"skills": "Docker"})


def fake_llm(monkeypatch, draft, seen=None):
    def invoke(prompt, schema, namespace, personal=False):
        assert personal is True  # câu hỏi gắn với CV: không ghi cache đĩa
        if seen is not None:
            seen.append(prompt)
        return draft
    monkeypatch.setattr(llm, "invoke_structured", invoke)


def test_mentioned_skills_uses_aliases():
    skills = chat_answer.mentioned_skills("học postgres và docker ở đâu?", REPORT, TAXONOMY, "backend")
    assert skills == ["PostgreSQL", "Docker"]


def test_context_has_no_cv_text_and_marks_confirmed():
    text = chat_answer.analysis_context(REPORT, "backend", confirmed_skills=("Docker",))
    docker = next(line for line in text.splitlines() if line.startswith("- Docker"))
    python = next(line for line in text.splitlines() if line.startswith("- Python"))
    assert "người dùng xác nhận" in docker
    assert "người dùng xác nhận" not in python


def test_answer_attaches_sources_by_code_and_strips_urls(monkeypatch):
    seen: list[str] = []
    monkeypatch.setattr(retriever, "retrieve", lambda *a, **k: [DOC])
    fake_llm(monkeypatch, chat_answer.ChatAnswerDraft(
        in_scope=True, answer="Bạn nên học Docker qua khóa này https://bia.example/x",
        resource_codes=["TL1", "TL9"],
    ), seen)
    reply = chat_answer.answer_question(
        "học Docker ở đâu?", REPORT, "backend", taxonomy=TAXONOMY, collection=object()
    )
    assert reply.in_scope
    assert "https://" not in reply.answer
    assert reply.sources == (DOC.as_source(),)  # TL9 không có trong ngữ cảnh → bỏ
    assert reply.notes  # báo đã gỡ link
    assert "[TL1] Khóa Docker hư cấu" in seen[0] and "example.org" not in seen[0]


def test_out_of_scope_returns_fixed_message(monkeypatch):
    fake_llm(monkeypatch, chat_answer.ChatAnswerDraft(in_scope=False, answer="Trời đẹp", resource_codes=["TL1"]))
    reply = chat_answer.answer_question("hôm nay thời tiết thế nào", REPORT, "backend", taxonomy=TAXONOMY)
    assert not reply.in_scope
    assert reply.answer == chat_answer.OUT_OF_SCOPE_MESSAGE
    assert reply.sources == ()


def test_no_collection_means_no_retrieval(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("không được truy xuất khi không có kho")
    monkeypatch.setattr(retriever, "retrieve", boom)
    fake_llm(monkeypatch, chat_answer.ChatAnswerDraft(in_scope=True, answer="Kho chưa có học liệu."))
    reply = chat_answer.answer_question("học Docker ở đâu?", REPORT, "backend", taxonomy=TAXONOMY)
    assert reply.answer == "Kho chưa có học liệu." and reply.sources == ()


def test_empty_question():
    reply = chat_answer.answer_question("   ", REPORT, "backend")
    assert reply.answer == chat_answer.EMPTY_QUESTION_MESSAGE
