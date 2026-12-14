"""Kho học liệu Supabase (career_rag/rag/supabase_store.py) chạy trên PostgREST giả, không gọi mạng."""
from __future__ import annotations

import json

import httpx
import pytest

from career_rag import config
from career_rag.rag import store
from career_rag.rag.retriever import build_where, retrieve
from career_rag.rag.store import KnowledgeBaseError, ingest_resources
from career_rag.rag.supabase_store import (
    SupabaseCollection, SupabaseKBError, open_supabase_collection, where_to_filters,
)
from career_rag.rag.learning_io import LearningResource

URL = "https://vi-du-hu-cau.supabase.co"


class FakePostgrest:
    """Bảng learning_resources giữ trong bộ nhớ; hàm match tính cosine thật."""

    def __init__(self, model: str | None = None):
        self.rows: dict[str, dict] = {}
        self.requests: list[httpx.Request] = []
        self.model = model or config.EMBEDDING_MODEL
        self.deny_writes = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.removeprefix("/rest/v1/")
        params = request.url.params
        if path == "rpc/match_learning_resources":
            return httpx.Response(200, json=self._match(json.loads(request.content)))
        if request.method in ("POST", "DELETE") and self.deny_writes:
            return httpx.Response(401, json={"message": "permission denied"})
        if request.method == "POST":
            for row in json.loads(request.content):
                self.rows[row["id"]] = row
            return httpx.Response(201)
        if request.method == "DELETE":
            ids = [item.strip('"') for item in params["id"][4:-1].split(",")]
            for item in ids:
                self.rows.pop(item, None)
            return httpx.Response(204)
        if request.method == "HEAD":
            return httpx.Response(200, headers={"content-range": f"0-0/{len(self.rows)}"})
        rows = list(self.rows.values())
        if "position" in params:
            wanted = [item.strip('"') for item in params["position"][4:-1].split(",")]
            rows = [row for row in rows if row["position"] in wanted]
        if params.get("select") == "embedding_model":
            if "embedding_model" in params:
                other = params["embedding_model"][4:]
                rows = [row for row in rows if row["embedding_model"] != other]
            return httpx.Response(200, json=[{"embedding_model": r["embedding_model"]} for r in rows[:1]])
        return httpx.Response(200, json=[{"id": row["id"]} for row in rows])

    def _match(self, body: dict) -> list[dict]:
        query = body["query_embedding"]
        out = []
        for row in self.rows.values():
            if body.get("filter_positions") and row["position"] not in body["filter_positions"]:
                continue
            if body.get("filter_skills") and not set(row["skills"]) & set(body["filter_skills"]):
                continue
            dot = sum(a * b for a, b in zip(query, row["embedding"]))
            norm = (sum(a * a for a in query) ** 0.5) * (sum(b * b for b in row["embedding"]) ** 0.5)
            out.append({"id": row["id"], "document": row["document"], "metadata": row["metadata"],
                        "distance": 1 - dot / norm})
        return sorted(out, key=lambda row: row["distance"])[: body["match_count"]]


def resource(position, url, skills, title):
    return LearningResource(position=position, title=title, publisher="Nhà phát hành hư cấu",
                            url=url, skills=skills, level="beginner", language="vi",
                            accessed="2026-12-14", duration_hours=None, summary="")


RESOURCES = [
    resource("backend", "https://vi-du.test/fastapi", ["FastAPI", "Python"], "FastAPI cơ bản"),
    resource("backend", "https://vi-du.test/docker", ["Docker"], "Docker nhập môn"),
    resource("data_analyst", "https://vi-du.test/sql", ["SQL"], "SQL cho phân tích"),
]


@pytest.fixture
def fake_embeddings(monkeypatch):
    """Vector giả theo từ khóa, để kết quả gần nhất đoán trước được."""
    words = ["fastapi", "docker", "sql"]

    def vector(text):
        lowered = text.lower()
        return [1.0 if word in lowered else 0.01 for word in words]

    monkeypatch.setattr(store.llm, "embed_texts", lambda texts: [vector(t) for t in texts])
    import career_rag.rag.retriever as retriever_module
    monkeypatch.setattr(retriever_module.llm, "embed_query", vector)


@pytest.fixture
def fake():
    return FakePostgrest()


@pytest.fixture
def collection(fake, fake_embeddings):
    col = SupabaseCollection(URL, "sb_secret_hu_cau", http=httpx.Client(transport=httpx.MockTransport(fake)))
    ingest_resources(RESOURCES, col)
    return col


def test_where_translation_matches_build_where():
    where = build_where(position=["backend", "data_analyst"], skills=["SQL", "Docker"], level="beginner")
    filters = where_to_filters(where)
    assert filters["filter_positions"] == ["backend", "data_analyst"]
    assert filters["filter_skills"] == ["SQL", "Docker"]
    assert filters["filter_levels"] == ["beginner"]
    assert filters["filter_languages"] is None
    assert where_to_filters(None)["filter_skills"] is None


def test_unknown_filter_is_rejected_not_dropped():
    with pytest.raises(SupabaseKBError):
        where_to_filters({"publisher": "x"})


def test_ingest_upserts_without_duplicates_and_prunes(collection, fake):
    assert collection.count() == 3
    ingest_resources(RESOURCES, collection)
    assert collection.count() == 3
    report = ingest_resources(RESOURCES[:1], collection)  # bỏ Docker khỏi backend
    assert len(report.removed) == 1 and collection.count() == 2
    row = next(iter(fake.rows.values()))
    assert row["embedding_model"] == config.EMBEDDING_MODEL
    assert "skill:FastAPI" in row["metadata"]


def test_retrieve_through_supabase_with_filters(collection):
    docs = retrieve("học FastAPI", collection=collection, k=2)
    assert docs[0].url == "https://vi-du.test/fastapi"
    assert 0 < docs[0].score <= 1 + 1e-9
    docs = retrieve("học", skills="SQL", collection=collection, k=5)
    assert [doc.url for doc in docs] == ["https://vi-du.test/sql"]


def test_secret_key_is_sent_as_apikey_only(collection, fake):
    request = fake.requests[-1]
    assert request.headers["apikey"] == "sb_secret_hu_cau"
    assert "authorization" not in request.headers


def test_write_denied_becomes_knowledge_base_error(fake, fake_embeddings):
    fake.deny_writes = True
    col = SupabaseCollection(URL, "sb_publishable_hu_cau", http=httpx.Client(transport=httpx.MockTransport(fake)))
    with pytest.raises(KnowledgeBaseError, match="SUPABASE_SECRET_KEY"):
        ingest_resources(RESOURCES, col)


def test_open_collection_dispatches_to_supabase_and_checks_model(monkeypatch):
    fake = FakePostgrest()
    fake.rows["x"] = {"id": "x", "position": "backend", "embedding_model": "model-cu"}
    import career_rag.rag.supabase_store as module
    original = module.open_supabase_collection
    monkeypatch.setattr(module, "open_supabase_collection", lambda write=False: original(
        write=write, http=httpx.Client(transport=httpx.MockTransport(fake))))
    monkeypatch.setattr(config, "KB_BACKEND", "supabase")
    monkeypatch.setattr(config, "SUPABASE_URL", URL)
    monkeypatch.setattr(config, "SUPABASE_KEY", "sb_publishable_hu_cau")
    with pytest.raises(KnowledgeBaseError, match="model-cu"):
        store.open_collection(create=False)
    fake.rows["x"]["embedding_model"] = config.EMBEDDING_MODEL
    assert isinstance(store.open_collection(create=False), SupabaseCollection)


def test_missing_config_is_knowledge_base_error(monkeypatch):
    monkeypatch.setattr(config, "KB_BACKEND", "supabase")
    with pytest.raises(KnowledgeBaseError):
        store.open_collection(create=False)
    with pytest.raises(SupabaseKBError, match="SUPABASE_SECRET_KEY"):
        open_supabase_collection(write=True)


def test_invalid_backend_name(monkeypatch):
    monkeypatch.setattr(config, "KB_BACKEND", "mongo")
    with pytest.raises(KnowledgeBaseError, match="KB_BACKEND"):
        store.open_collection(create=False)


def test_count_is_cached_and_reset_after_write(collection, fake):
    collection.count()
    heads = sum(r.method == "HEAD" for r in fake.requests)
    collection.count()
    assert sum(r.method == "HEAD" for r in fake.requests) == heads  # lần hai không gọi mạng
    ingest_resources(RESOURCES[:1], collection)  # ghi/xóa thì đếm lại
    assert collection.count() == 2


def test_compact_vector_is_lossless_for_float32():
    import struct
    from career_rag.rag.supabase_store import compact_vector
    values = [0.123456789123, -0.000012345678912, 1 / 3, 0.0]
    for original, compact in zip(values, compact_vector(values)):
        assert struct.pack("f", original) == struct.pack("f", compact)
        assert len(repr(compact)) <= 16


def test_map_parallel_keeps_order_and_raises():
    from career_rag.rag.retriever import map_parallel
    assert map_parallel(lambda x: x * 2, list(range(20))) == [x * 2 for x in range(20)]
    with pytest.raises(ZeroDivisionError):
        map_parallel(lambda x: 1 / x, [1, 0, 2])


def test_retrieve_stops_when_filter_is_exhausted(collection, fake):
    before = sum("rpc/" in str(r.url) for r in fake.requests)
    assert retrieve("học", skills="Kubernetes", collection=collection, k=3) == []
    assert sum("rpc/" in str(r.url) for r in fake.requests) - before == 1
