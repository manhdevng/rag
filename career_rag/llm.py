"""Điểm gọi mô hình ngôn ngữ và embedding duy nhất của dự án.

Không gọi SDK nhà cung cấp ở bất cứ module nào khác ngoài file này.
Mọi kết quả gọi mô hình được cache theo hash đầu vào để tiết kiệm hạn mức miễn phí.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from career_rag import config

config.LLM_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _cache_path(namespace: str, key: str) -> Path:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return config.LLM_CACHE_DIR / f"{namespace}_{digest}.json"


def _read_cache(namespace: str, key: str) -> Any | None:
    path = _cache_path(namespace, key)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _write_cache(namespace: str, key: str, value: Any) -> None:
    path = _cache_path(namespace, key)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def get_chat_model():
    """Trả về chat model LangChain theo LLM_PROVIDER đã chốt trong .env."""
    api_key = config.require_api_key()
    if config.LLM_PROVIDER == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=config.GOOGLE_CHAT_MODEL, google_api_key=api_key)

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(model=config.OPENAI_CHAT_MODEL, api_key=api_key)


def get_embedding_model():
    """Trả về embedding model. Luôn dùng Google API — đã chốt, bất kể LLM_PROVIDER."""
    api_key = config.require_embedding_key()
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    return GoogleGenerativeAIEmbeddings(model=config.EMBEDDING_MODEL, google_api_key=api_key)


def chat(prompt: str) -> str:
    """Gọi chat model một lần, có cache theo hash của (provider, model, prompt)."""
    model_name = config.GOOGLE_CHAT_MODEL if config.LLM_PROVIDER == "google" else config.OPENAI_CHAT_MODEL
    cache_key = f"{config.LLM_PROVIDER}:{model_name}:{prompt}"
    cached = _read_cache("chat", cache_key)
    if cached is not None:
        return cached["text"]

    model = get_chat_model()
    result = model.invoke(prompt)
    text = result.content if hasattr(result, "content") else str(result)
    _write_cache("chat", cache_key, {"text": text})
    return text


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Nhúng một danh sách văn bản, có cache theo hash từng văn bản."""
    vectors: list[list[float] | None] = [None] * len(texts)
    to_embed: list[tuple[int, str]] = []

    for i, text in enumerate(texts):
        cache_key = f"{config.EMBEDDING_MODEL}:{text}"
        cached = _read_cache("embed", cache_key)
        if cached is not None:
            vectors[i] = cached["vector"]
        else:
            to_embed.append((i, text))

    if to_embed:
        model = get_embedding_model()
        fresh = model.embed_documents([text for _, text in to_embed])
        for (i, text), vector in zip(to_embed, fresh):
            vectors[i] = vector
            _write_cache("embed", f"{config.EMBEDDING_MODEL}:{text}", {"vector": vector})

    return vectors  # type: ignore[return-value]
