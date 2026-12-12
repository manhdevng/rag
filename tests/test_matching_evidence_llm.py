"""Test cho evidence_llm.py và llm.invoke_structured — mô hình được giả lập, không gọi mạng."""
from __future__ import annotations

import pytest

from career_rag import config, llm
from career_rag.matching.evidence_llm import (
    EvidenceJudgement,
    EvidenceJudgementList,
    LLMEvidenceClassifier,
    build_prompt,
)
from career_rag.matching.schema import EvidenceClassifier, SkillRequirement

FAKE_CV = """Lê Thị Mẫu — le.thi.mau@example.com
KỸ NĂNG
Docker, Git
DỰ ÁN
- Xây dựng REST API bằng FastAPI cho hệ thống đặt lịch, 2.000 người dùng
"""

REQUIREMENTS = [
    SkillRequirement("FastAPI", "required"),
    SkillRequirement("Docker", "preferred"),
    SkillRequirement("Kubernetes", "required"),
]


class _FakeStructured:
    def __init__(self, result, counter):
        self._result, self._counter = result, counter

    def invoke(self, prompt):
        self._counter["calls"] += 1
        self._counter["prompt"] = prompt
        return self._result


class _FakeChatModel:
    def __init__(self, result, counter):
        self._result, self._counter = result, counter

    def with_structured_output(self, schema):
        assert schema is EvidenceJudgementList
        return _FakeStructured(self._result, self._counter)


@pytest.fixture(autouse=True)
def _isolate_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path)
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "fake-key-for-test")
    monkeypatch.setattr(config, "LLM_PROVIDER", "google")


def _fake(monkeypatch, items):
    counter = {"calls": 0}
    result = EvidenceJudgementList(items=[EvidenceJudgement(**item) for item in items])
    monkeypatch.setattr(llm, "get_chat_model", lambda: _FakeChatModel(result, counter))
    return counter


def test_verified_quotes_are_kept(monkeypatch):
    _fake(monkeypatch, [
        {"canonical": "FastAPI", "evidence": "evidenced",
         "quote": "Xây dựng REST API bằng FastAPI cho hệ thống đặt lịch..."},
        {"canonical": "Docker", "evidence": "partial", "quote": "Docker, Git"},
        {"canonical": "Kubernetes", "evidence": "missing", "quote": ""},
    ])
    results = LLMEvidenceClassifier().classify(FAKE_CV, REQUIREMENTS)
    assert [r.evidence for r in results] == ["evidenced", "partial", "missing"]
    assert all(r.quote_verified for r in results)
    assert all(r.backend == "llm" for r in results)


def test_fabricated_quote_is_detected_and_downgraded(monkeypatch):
    _fake(monkeypatch, [
        {"canonical": "FastAPI", "evidence": "evidenced",
         "quote": "Triển khai FastAPI trên Kubernetes cho 1 triệu người dùng"},
        {"canonical": "Docker", "evidence": "evidenced", "quote": ""},
        {"canonical": "Kubernetes", "evidence": "missing", "quote": "Kubernetes"},
    ])
    fastapi, docker, kubernetes = LLMEvidenceClassifier().classify(FAKE_CV, REQUIREMENTS)
    assert fastapi.evidence == "missing" and not fastapi.quote_verified
    assert "không có trong CV" in fastapi.note
    assert docker.evidence == "missing" and not docker.quote_verified
    # missing mà mô hình vẫn gửi quote: quote bị bỏ.
    assert kubernetes.evidence == "missing" and kubernetes.quote == ""


def test_skill_omitted_by_model_becomes_missing_and_extra_skill_ignored(monkeypatch):
    _fake(monkeypatch, [
        {"canonical": "fastapi", "evidence": "evidenced", "quote": "REST API bằng FastAPI"},
        {"canonical": "React", "evidence": "evidenced", "quote": "Docker"},
    ])
    results = LLMEvidenceClassifier().classify(FAKE_CV, REQUIREMENTS)
    assert [r.canonical for r in results] == ["FastAPI", "Docker", "Kubernetes"]
    assert results[0].evidence == "evidenced"
    assert results[1].evidence == "missing" and "không trả về" in results[1].note


def test_second_call_hits_cache(monkeypatch):
    counter = _fake(monkeypatch, [{"canonical": "Docker", "evidence": "partial", "quote": "Docker, Git"}])
    classifier = LLMEvidenceClassifier()
    classifier.classify(FAKE_CV, REQUIREMENTS)
    classifier.classify(FAKE_CV, REQUIREMENTS)
    assert counter["calls"] == 1
    assert "evidence-v3" in counter["prompt"]


def test_empty_inputs_do_not_call_model(monkeypatch):
    def _should_not_be_called():
        raise AssertionError("Không được gọi mô hình")

    monkeypatch.setattr(llm, "get_chat_model", _should_not_be_called)
    classifier = LLMEvidenceClassifier()
    assert classifier.classify(FAKE_CV, []) == []
    results = classifier.classify("   ", REQUIREMENTS)
    assert all(r.evidence == "missing" for r in results)


def test_classifier_satisfies_protocol():
    assert isinstance(LLMEvidenceClassifier(), EvidenceClassifier)


RELATED = {"PostgreSQL": frozenset({"MySQL"}), "MySQL": frozenset({"PostgreSQL"})}
SQL_CV = "DỰ ÁN\n- Thiết kế CSDL MySQL cho hệ thống bán hàng\n"


def test_prompt_states_no_related_skills_when_table_empty():
    prompt = build_prompt(SQL_CV, [SkillRequirement("PostgreSQL", "required")])
    assert "[evidence-v3]" in prompt
    assert "KHÔNG xét kỹ năng gần" in prompt


def test_prompt_contains_related_table():
    prompt = build_prompt(SQL_CV, [SkillRequirement("PostgreSQL", "required")], RELATED)
    assert "- PostgreSQL: MySQL" in prompt
    assert "KHÔNG xét kỹ năng gần" not in prompt


def test_related_table_changes_cache_key(monkeypatch):
    counter = _fake(monkeypatch, [])
    requirements = [SkillRequirement("PostgreSQL", "required")]
    LLMEvidenceClassifier().classify(SQL_CV, requirements)
    LLMEvidenceClassifier(related_skills=RELATED).classify(SQL_CV, requirements)
    assert counter["calls"] == 2


def test_related_skill_in_table_gives_partial(monkeypatch):
    _fake(monkeypatch, [{"canonical": "PostgreSQL", "evidence": "evidenced",
                         "quote": "Thiết kế CSDL MySQL", "related_skill": "mysql"}])
    result = LLMEvidenceClassifier(related_skills=RELATED).classify(
        SQL_CV, [SkillRequirement("PostgreSQL", "required")]
    )[0]
    # Kỹ năng gần không bao giờ cho evidenced.
    assert result.evidence == "partial" and result.related_skill == "MySQL"


def test_related_skill_outside_table_becomes_missing(monkeypatch):
    _fake(monkeypatch, [{"canonical": "PostgreSQL", "evidence": "partial",
                         "quote": "Thiết kế CSDL MySQL", "related_skill": "MySQL"}])
    result = LLMEvidenceClassifier().classify(SQL_CV, [SkillRequirement("PostgreSQL", "required")])[0]
    assert result.evidence == "missing" and result.quote == ""
    assert "không có trong bảng kỹ năng gần" in result.note


def test_cv_prompt_is_not_written_to_disk_by_default(monkeypatch, tmp_path):
    """Prompt chứa văn bản CV: với cờ mặc định (tắt), không file cache nào được tạo."""
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path)
    monkeypatch.setattr(config, "LLM_DISK_CACHE_PERSONAL", False)
    counter = _fake(monkeypatch, [{"canonical": "Kubernetes", "evidence": "missing", "quote": ""}])
    LLMEvidenceClassifier().classify(FAKE_CV, REQUIREMENTS)
    LLMEvidenceClassifier().classify(FAKE_CV, REQUIREMENTS)
    assert counter["calls"] == 1
    assert list(tmp_path.iterdir()) == []


# CV hư cấu: tên, email, số điện thoại đều bịa; dòng đầu nhắc "Python" để kiểm quote trỏ vào
# phần đã lược bị hạ xuống missing.
CONTACT_CV = """Trần Văn Hư Cấu — Lập trình viên Python
Email: hu.cau@example.com
SĐT: 0900 000 002
KỸ NĂNG
Docker, Git
DỰ ÁN
- Xây dựng REST API bằng FastAPI cho hệ thống đặt lịch
Liên hệ dự án: hu.cau.project@example.com
"""


def test_contact_info_is_redacted_before_prompt(monkeypatch):
    counter = _fake(monkeypatch, [
        {"canonical": "FastAPI", "evidence": "evidenced", "quote": "REST API bằng FastAPI"},
    ])
    LLMEvidenceClassifier().classify(CONTACT_CV, REQUIREMENTS)
    prompt = counter["prompt"]
    for secret in ("hu.cau@example.com", "0900 000 002", "Trần Văn Hư Cấu", "hu.cau.project@"):
        assert secret not in prompt
    assert "REST API bằng FastAPI" in prompt and "Docker, Git" in prompt


def test_quote_from_redacted_part_is_downgraded(monkeypatch):
    requirements = [SkillRequirement("Python", "required")]
    _fake(monkeypatch, [
        {"canonical": "Python", "evidence": "partial", "quote": "Lập trình viên Python"},
    ])
    result = LLMEvidenceClassifier().classify(CONTACT_CV, requirements)[0]
    # Câu có thật trong CV gốc nhưng nằm ở khối đầu đã lược, mô hình không thể thấy nó.
    assert result.evidence == "missing" and not result.quote_verified


def test_redaction_can_be_disabled_for_control_runs(monkeypatch):
    counter = _fake(monkeypatch, [
        {"canonical": "Python", "evidence": "partial", "quote": "Lập trình viên Python"},
    ])
    result = LLMEvidenceClassifier(redact_contacts=False).classify(
        CONTACT_CV, [SkillRequirement("Python", "required")]
    )[0]
    assert "hu.cau@example.com" in counter["prompt"]
    assert result.evidence == "partial" and result.quote_verified


def test_cv_with_only_contact_lines_skips_model(monkeypatch):
    def _should_not_be_called():
        raise AssertionError("Không được gọi mô hình")

    monkeypatch.setattr(llm, "get_chat_model", _should_not_be_called)
    results = LLMEvidenceClassifier().classify(
        "Email: hu.cau@example.com\nSĐT: 0900 000 002", REQUIREMENTS
    )
    assert all(r.evidence == "missing" for r in results)


def test_rule_based_classifier_still_reads_full_cv():
    """Bộ luật không gửi gì đi nên không lược: vẫn thấy kỹ năng ở khối đầu CV."""
    from career_rag.matching.evidence_rules import RuleBasedEvidenceClassifier
    from career_rag.matching.normalizer import SkillTaxonomy

    taxonomy = SkillTaxonomy.from_rows([
        {"canonical": "Python", "aliases": "", "position": "backend"},
    ])
    result = RuleBasedEvidenceClassifier(taxonomy=taxonomy).classify(
        CONTACT_CV, [SkillRequirement("Python", "required")]
    )[0]
    assert result.evidence != "missing"
