"""Test nạp kho và truy xuất (career_rag/rag/store.py, retriever.py).

Không mạng, không khóa API: llm.embed_texts và llm.embed_query bị thay bằng embedding giả
tất định (túi từ băm), Chroma chạy PersistentClient trong tmp_path. Không dùng EphemeralClient vì mọi
EphemeralClient trong cùng tiến trình dùng chung dữ liệu, các test sẽ dẫm lên nhau.
"""
from __future__ import annotations

import hashlib
import math
import re
import sys

import pytest

from career_rag import config, llm
from career_rag.rag.learning_io import LearningResource
from career_rag.rag.retriever import build_where, format_context, retrieve, retrieve_context
from career_rag.rag.store import (
    KnowledgeBaseError,
    ingest_resources,
    open_client,
    open_collection,
    resource_id,
    resource_metadata,
)

DIM = 64


def fake_embed(texts: list[str]) -> list[list[float]]:
    vectors = []
    for text in texts:
        vector = [0.0] * DIM
        for token in re.findall(r"\w+", text.lower()):
            vector[int(hashlib.md5(token.encode()).hexdigest(), 16) % DIM] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        vectors.append([v / norm for v in vector])
    return vectors


def make(position, url, title, skills, level="beginner", language="en"):
    return LearningResource(position=position, title=title, publisher="Nhà phát hành giả",
                            url=url, skills=tuple(skills), level=level, duration_hours=2.0,
                            language=language, accessed="2026-12-01")


RESOURCES = [
    make("backend", "https://ex.org/fastapi", "FastAPI tutorial", ["FastAPI", "Python"]),
    make("backend", "https://ex.org/postgres", "PostgreSQL basics", ["PostgreSQL", "SQL"]),
    make("backend", "https://ex.org/docker", "Docker advanced", ["Docker"], level="advanced"),
    make("data_analyst", "https://ex.org/pandas", "pandas tutorial", ["pandas", "Python"],
         level="intermediate", language="vi"),
    make("data_analyst", "https://ex.org/sql-da", "SQL cho phân tích", ["SQL"]),
]


@pytest.fixture
def collection(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "embed_texts", fake_embed)
    monkeypatch.setattr(llm, "embed_query", lambda text: fake_embed([text])[0])
    col = open_collection(open_client(tmp_path / "chroma"), create=True)
    ingest_resources(RESOURCES, col)
    return col


def urls(docs):
    return [doc.url for doc in docs]


def test_default_paths_come_from_config():
    assert config.CHROMA_DIR == config.DATA_DIR / "kb" / "chroma"
    assert config.RAW_LEARNING_DIR == config.DATA_DIR / "raw" / "learning"


def test_no_onnx_runtime_loaded(collection):
    assert "onnxruntime" not in sys.modules
    assert collection._embedding_function is None


def test_metadata_has_no_lists_and_boolean_skill_keys():
    metadata = resource_metadata(RESOURCES[0])
    assert metadata["skills"] == "FastAPI;Python"
    assert metadata["skill:FastAPI"] is True
    assert all(isinstance(v, (str, int, float, bool)) for v in metadata.values())


def test_ingest_twice_does_not_duplicate(collection):
    assert collection.count() == len(RESOURCES)
    report = ingest_resources(RESOURCES, collection)
    assert collection.count() == len(RESOURCES)
    assert report.removed == []
    assert resource_id(RESOURCES[0]) == resource_id(make("backend", "https://ex.org/fastapi",
                                                         "Tên khác", ["FastAPI"]))


def test_ingest_prunes_resources_removed_from_csv_only_for_that_position(collection):
    report = ingest_resources(RESOURCES[:2], collection)  # bỏ Docker khỏi backend
    assert report.removed == [resource_id(RESOURCES[2])]
    assert collection.count() == len(RESOURCES) - 1  # data_analyst không bị đụng


def test_retrieve_returns_sources_with_score(collection):
    docs = retrieve("FastAPI tutorial Python", collection=collection, k=3)
    assert docs[0].url == "https://ex.org/fastapi"
    assert docs[0].title == "FastAPI tutorial" and docs[0].publisher
    assert docs[0].metadata["position"] == "backend"
    assert [d.score for d in docs] == sorted((d.score for d in docs), reverse=True)


def test_filter_by_position(collection):
    docs = retrieve("tutorial", position="data_analyst", collection=collection, k=10)
    assert set(urls(docs)) == {"https://ex.org/pandas", "https://ex.org/sql-da"}


def test_filter_by_skill_any_of(collection):
    docs = retrieve("học", skills="SQL", collection=collection, k=10)
    assert set(urls(docs)) == {"https://ex.org/postgres", "https://ex.org/sql-da"}
    docs = retrieve("học", skills=["Docker", "pandas"], collection=collection, k=10)
    assert set(urls(docs)) == {"https://ex.org/docker", "https://ex.org/pandas"}


def test_filter_by_level_language_and_combined(collection):
    assert urls(retrieve("x", level="advanced", collection=collection)) == ["https://ex.org/docker"]
    assert urls(retrieve("x", language="vi", collection=collection)) == ["https://ex.org/pandas"]
    docs = retrieve("x", position="backend", skills="Python", level=["beginner", "intermediate"],
                    collection=collection)
    assert urls(docs) == ["https://ex.org/fastapi"]


def test_no_match_returns_empty_not_invented(collection):
    assert retrieve("Kubernetes", skills="Kubernetes", collection=collection) == []
    assert retrieve("x", position="digital_mkt", collection=collection) == []
    context = retrieve_context("Kubernetes", skills="Kubernetes", collection=collection)
    assert context.docs == [] and context.sources == [] and "Không tìm thấy" in context.message


def test_same_url_in_two_positions_is_deduplicated(collection):
    ingest_resources([make("data_analyst", "https://ex.org/fastapi", "FastAPI tutorial",
                           ["FastAPI"])] + RESOURCES[3:], collection)
    docs = retrieve("FastAPI tutorial", collection=collection, k=5)
    assert urls(docs).count("https://ex.org/fastapi") == 1
    assert len(docs) == 5


def test_rag_can_be_turned_off_without_touching_store(monkeypatch):
    def boom(texts):
        raise AssertionError("không được gọi embedding khi tắt RAG")
    monkeypatch.setattr(llm, "embed_texts", boom)
    monkeypatch.setattr(llm, "embed_query", boom)
    context = retrieve_context("học FastAPI", use_rag=False)
    assert context.use_rag is False and context.docs == [] and "tắt RAG" in context.message


def test_missing_store_raises_clear_error(tmp_path):
    with pytest.raises(KnowledgeBaseError, match="Chưa có kho"):
        open_collection(open_client(tmp_path / "trong"), create=False)


def test_store_built_with_other_embedding_model_is_rejected(tmp_path, monkeypatch):
    client = open_client(tmp_path / "chroma")
    open_collection(client, create=True)
    monkeypatch.setattr(config, "EMBEDDING_MODEL", "models/khac")
    with pytest.raises(KnowledgeBaseError, match="nạp lại"):
        open_collection(client, create=False)


def test_build_where_and_validation(collection):
    assert build_where() is None
    assert build_where(position="backend") == {"position": "backend"}
    assert build_where(skills=["SQL", "Python"]) == {
        "$or": [{"skill:SQL": True}, {"skill:Python": True}]}
    with pytest.raises(ValueError):
        build_where(level="expert")
    with pytest.raises(ValueError):
        retrieve("  ", collection=collection)


def test_format_context_lists_title_and_link(collection):
    text = format_context(retrieve("FastAPI", collection=collection, k=1))
    assert text.startswith("[1] FastAPI tutorial") and "Link: https://ex.org/fastapi" in text
