"""Test tối thiểu cho llm.py — không gọi mạng, không cần khóa API thật."""
import pytest

from career_rag import config


def test_require_api_key_raises_when_google_key_missing(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "google")
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "")
    with pytest.raises(RuntimeError):
        config.require_api_key()


def test_require_api_key_raises_for_invalid_provider(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "khong-ton-tai")
    with pytest.raises(RuntimeError):
        config.require_api_key()


def test_require_embedding_key_raises_when_missing(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "")
    with pytest.raises(RuntimeError):
        config.require_embedding_key()


import sys
import types

from career_rag import llm


class _RecordingModel:
    last_kwargs: dict = {}

    def __init__(self, **kwargs):
        type(self).last_kwargs = kwargs


@pytest.mark.parametrize(
    "provider, module_name, class_name",
    [("google", "langchain_google_genai", "ChatGoogleGenerativeAI"),
     ("openai", "langchain_openai", "ChatOpenAI")],
)
def test_get_chat_model_passes_temperature(monkeypatch, provider, module_name, class_name):
    fake_module = types.ModuleType(module_name)
    model_cls = type(class_name, (_RecordingModel,), {})
    setattr(fake_module, class_name, model_cls)
    monkeypatch.setitem(sys.modules, module_name, fake_module)
    monkeypatch.setattr(config, "LLM_PROVIDER", provider)
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "fake")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "fake")
    monkeypatch.setattr(config, "LLM_TEMPERATURE", 0.0)
    llm.get_chat_model()
    assert model_cls.last_kwargs["temperature"] == 0.0


def test_temperature_is_in_cache_key_and_metadata(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path)
    monkeypatch.setattr(config, "LLM_PROVIDER", "google")
    calls = {"n": 0}

    class _Fake:
        def invoke(self, prompt):
            calls["n"] += 1
            return types.SimpleNamespace(content="ok")

    monkeypatch.setattr(llm, "get_chat_model", lambda: _Fake())
    monkeypatch.setattr(config, "LLM_TEMPERATURE", 0.0)
    llm.chat("xin chào")
    llm.chat("xin chào")
    assert calls["n"] == 1
    assert llm.model_metadata()["temperature"] == 0.0
    monkeypatch.setattr(config, "LLM_TEMPERATURE", 0.5)
    llm.chat("xin chào")
    assert calls["n"] == 2
    assert llm.model_metadata() == {
        "provider": "google", "model": config.GOOGLE_CHAT_MODEL, "temperature": 0.5,
    }


def test_embed_query_is_cached_by_model_and_text(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path)
    calls: list[str] = []

    class _FakeEmbeddings:
        def embed_query(self, text):
            calls.append(text)
            return [float(len(text)), 1.0]

    monkeypatch.setattr(llm, "get_embedding_model", lambda: _FakeEmbeddings())
    first = llm.embed_query("học FastAPI")
    second = llm.embed_query("học FastAPI")
    assert first == second == [float(len("học FastAPI")), 1.0]
    assert calls == ["học FastAPI"]

    llm.embed_query("học Docker")
    assert calls == ["học FastAPI", "học Docker"]

    # Đổi embedding model thì không trúng cache cũ.
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "models/model-khac")
    llm.embed_query("học FastAPI")
    assert calls == ["học FastAPI", "học Docker", "học FastAPI"]


class _FakeStructuredModel:
    def __init__(self, counter):
        self.counter = counter

    def with_structured_output(self, schema):
        counter = self.counter

        class _Runner:
            def invoke(self, prompt):
                counter["n"] += 1
                return schema(skills=["Python"])

        return _Runner()


def test_personal_calls_stay_in_memory_when_disk_flag_off(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path)
    monkeypatch.setattr(config, "LLM_DISK_CACHE_PERSONAL", False)
    counter = {"n": 0}
    monkeypatch.setattr(llm, "get_chat_model", lambda: _FakeStructuredModel(counter))

    first = llm.invoke_structured("CV: Nguyễn Văn Giả", llm.SkillList, "evidence", personal=True)
    second = llm.invoke_structured("CV: Nguyễn Văn Giả", llm.SkillList, "evidence", personal=True)
    assert first == second and counter["n"] == 1  # trúng cache bộ nhớ
    assert list(tmp_path.iterdir()) == []  # không có file nào trên đĩa

    llm.clear_memory_cache()
    llm.invoke_structured("CV: Nguyễn Văn Giả", llm.SkillList, "evidence", personal=True)
    assert counter["n"] == 2 and list(tmp_path.iterdir()) == []

    # Lần gọi không cá nhân vẫn ghi đĩa như cũ.
    llm.invoke_structured("JD: cần Python", llm.SkillList, "jd_skills")
    assert [f.name.split("_")[0] for f in tmp_path.iterdir()] == ["jd"]


def test_personal_calls_go_to_disk_when_flag_on(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path)
    monkeypatch.setattr(config, "LLM_DISK_CACHE_PERSONAL", True)
    counter = {"n": 0}
    monkeypatch.setattr(llm, "get_chat_model", lambda: _FakeStructuredModel(counter))
    llm.invoke_structured("CV persona", llm.SkillList, "evidence", personal=True)
    llm.clear_memory_cache()
    llm.invoke_structured("CV persona", llm.SkillList, "evidence", personal=True)
    assert counter["n"] == 1
    assert len(list(tmp_path.glob("evidence_*.json"))) == 1


def test_memory_cache_is_bounded(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LLM_CACHE_DIR", tmp_path)
    monkeypatch.setattr(config, "LLM_DISK_CACHE_PERSONAL", False)
    monkeypatch.setattr(config, "LLM_MEMORY_CACHE_MAX_ITEMS", 2)
    counter = {"n": 0}
    monkeypatch.setattr(llm, "get_chat_model", lambda: _FakeStructuredModel(counter))
    for prompt in ("a", "b", "c", "a"):
        llm.invoke_structured(prompt, llm.SkillList, "evidence", personal=True)
    assert counter["n"] == 4  # "a" đã bị đẩy ra khi thêm "c"


def test_read_bool_env():
    assert config.read_bool_env("X", False, {}) is False
    assert config.read_bool_env("X", False, {"X": "1"}) is True
    assert config.read_bool_env("X", True, {"X": "off"}) is False
    with pytest.raises(RuntimeError):
        config.read_bool_env("X", False, {"X": "có"})
