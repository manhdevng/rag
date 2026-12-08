"""Test tối thiểu cho config.py — không cần mạng, không cần khóa API."""
from career_rag import config


def test_default_provider_is_valid():
    assert config.LLM_PROVIDER in {"google", "openai"}


def test_embedding_provider_is_fixed_to_google():
    assert config.EMBEDDING_PROVIDER == "google"


def test_paths_are_under_project_root():
    assert config.DATA_DIR.is_relative_to(config.PROJECT_ROOT)


def test_temperature_defaults_to_zero():
    assert config.read_llm_temperature({}) == 0.0
    assert config.read_llm_temperature({"LLM_TEMPERATURE": "  "}) == 0.0


def test_temperature_read_from_env(monkeypatch):
    monkeypatch.setenv("LLM_TEMPERATURE", "0.7")
    assert config.read_llm_temperature() == 0.7


def test_invalid_temperature_raises():
    import pytest

    for raw in ("abc", "-1"):
        with pytest.raises(RuntimeError):
            config.read_llm_temperature({"LLM_TEMPERATURE": raw})


def test_related_skills_path_is_in_gold():
    assert config.RELATED_SKILLS_PATH.is_relative_to(config.GOLD_DIR)
