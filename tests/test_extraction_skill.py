"""Test tối thiểu cho career_rag/extraction/skill_extractor.py và phần Structured
Output tương ứng trong career_rag/llm.py.

Không gọi mạng, không cần khóa API: model thật (ChatGoogleGenerativeAI/ChatOpenAI)
được giả lập bằng monkeypatch, vì extract_skills() có gọi LLM khi chạy thật.
"""
from __future__ import annotations

import pytest

from career_rag import config, llm
from career_rag.extraction.skill_extractor import extract_skills


class _FakeStructuredModel:
    """Giả lập Runnable trả về từ model.with_structured_output(SkillList)."""

    def __init__(self, result, counter: dict) -> None:
        self._result = result
        self._counter = counter

    def invoke(self, prompt: str):
        self._counter["calls"] += 1
        return self._result


class _FakeChatModel:
    """Giả lập chat model trả về từ get_chat_model()."""

    def __init__(self, result, counter: dict) -> None:
        self._result = result
        self._counter = counter

    def with_structured_output(self, schema):
        assert schema is llm.SkillList
        return _FakeStructuredModel(self._result, self._counter)


@pytest.fixture(autouse=True)
def _isolate_cache(tmp_path, monkeypatch):
    """Dùng thư mục cache tạm riêng cho mỗi test, không đụng .cache/llm thật của dự án."""
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path)
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "fake-key-for-test")
    monkeypatch.setattr(config, "LLM_PROVIDER", "google")


def test_extract_skills_returns_list_from_structured_output(monkeypatch):
    counter = {"calls": 0}
    fake_result = llm.SkillList(skills=["Python", "SQL", "Giao tiếp"])
    monkeypatch.setattr(llm, "get_chat_model", lambda: _FakeChatModel(fake_result, counter))

    skills = extract_skills("Tôi thành thạo Python, SQL và có kỹ năng giao tiếp tốt.")

    assert skills == ["Python", "SQL", "Giao tiếp"]
    assert counter["calls"] == 1


def test_extract_skills_accepts_dict_result(monkeypatch):
    """with_structured_output đôi khi trả về dict thô (include_raw) thay vì instance."""
    counter = {"calls": 0}
    fake_result = {"skills": ["Java"]}
    monkeypatch.setattr(llm, "get_chat_model", lambda: _FakeChatModel(fake_result, counter))

    skills = extract_skills("Thành thạo Java.")

    assert skills == ["Java"]


def test_extract_skills_empty_text_returns_empty_without_calling_model(monkeypatch):
    def _should_not_be_called():
        raise AssertionError("Không được gọi get_chat_model() khi text rỗng")

    monkeypatch.setattr(llm, "get_chat_model", lambda: _should_not_be_called())

    assert extract_skills("") == []
    assert extract_skills("   \n  ") == []


def test_extract_skills_raises_clear_error_when_api_key_missing(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "")

    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
        extract_skills("Thành thạo Python.")


def test_extract_skills_structured_cache_avoids_second_model_call(monkeypatch):
    """Gọi 2 lần với cùng input: lần 2 phải lấy từ cache, không gọi lại model."""
    counter = {"calls": 0}
    fake_result = llm.SkillList(skills=["Docker", "Kubernetes"])
    monkeypatch.setattr(llm, "get_chat_model", lambda: _FakeChatModel(fake_result, counter))

    text = "Có kinh nghiệm với Docker và Kubernetes."
    first = extract_skills(text)
    second = extract_skills(text)

    assert first == second == ["Docker", "Kubernetes"]
    assert counter["calls"] == 1, "Lần gọi thứ hai phải dùng cache, không gọi lại model"


def test_extract_skills_structured_cache_is_separate_namespace_from_chat(tmp_path, monkeypatch):
    """Cache của extract_skills_structured không được đụng vào cache 'chat' hiện có."""
    counter = {"calls": 0}
    fake_result = llm.SkillList(skills=["Excel"])
    monkeypatch.setattr(llm, "get_chat_model", lambda: _FakeChatModel(fake_result, counter))

    llm.extract_skills_structured("Thành thạo Excel.")

    cache_files = list(tmp_path.glob("*.json"))
    assert len(cache_files) == 1
    assert cache_files[0].name.startswith("skills_")
