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
