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
