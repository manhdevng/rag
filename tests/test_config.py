"""Test tối thiểu cho config.py — không cần mạng, không cần khóa API."""
from career_rag import config


def test_default_provider_is_valid():
    assert config.LLM_PROVIDER in {"google", "openai"}


def test_embedding_provider_is_fixed_to_google():
    assert config.EMBEDDING_PROVIDER == "google"


def test_paths_are_under_project_root():
    assert config.DATA_DIR.is_relative_to(config.PROJECT_ROOT)
