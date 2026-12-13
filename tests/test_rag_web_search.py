"""Test tìm học liệu bằng tìm kiếm web (việc A): career_rag/rag/web_search.py và phần dùng nó trong
learning_path, display, evaluation.

Không mạng, không khóa thật: Tavily được thay bằng httpx.MockTransport; khóa là chuỗi giả. Học liệu
và tên miền là ví dụ hư cấu (example.com, example.org).
"""
from __future__ import annotations

import json

import httpx
import pytest

from career_rag import config, errors, llm
from career_rag.generation import learning_path as lp
from career_rag.generation.learning_path import LearningPathDraft, StepDraft, build_learning_path
from career_rag.matching.gap import build_gap_report
from career_rag.matching.schema import SkillEvidence, SkillRequirement
from career_rag.rag import retriever, web_search
from career_rag.rag.retriever import RetrievalContext, RetrievedDoc
from career_rag.rag.web_search import TavilyProvider, WebHit, build_query, filter_hits
from career_rag.ui import display, service
from evaluation.generation_metrics import evaluate_learning_paths, step_source_rate

FAKE_KEY = "khoa-gia-khong-dung-that"


def _hit(url, title="Bài học", snippet="Giới thiệu", provider="fake"):
    return WebHit(title=title, url=url, snippet=snippet, provider=provider)


# ---------------------------------------------------------------- cấu hình, nhà cung cấp

def test_provider_disabled_by_default_or_without_key(monkeypatch):
    assert web_search.get_provider() is None  # conftest: WEB_SEARCH_PROVIDER=none
    assert web_search.search("tài liệu học Docker") == []
    monkeypatch.setattr(config, "WEB_SEARCH_PROVIDER", "tavily")
    assert web_search.get_provider() is None  # thiếu khóa → tắt
    monkeypatch.setattr(config, "TAVILY_API_KEY", FAKE_KEY)
    provider = web_search.get_provider()
    assert isinstance(provider, TavilyProvider) and FAKE_KEY not in repr(provider)


def test_unknown_provider_is_reported_and_app_treats_as_off(monkeypatch):
    monkeypatch.setattr(config, "WEB_SEARCH_PROVIDER", "bing")
    with pytest.raises(errors.WebSearchError, match="bing"):
        web_search.get_provider()
    searcher, note = service.web_searcher()
    assert searcher is None and "tavily" in note


def test_service_web_searcher_enabled(monkeypatch):
    assert service.web_searcher() == (None, "")
    monkeypatch.setattr(config, "WEB_SEARCH_PROVIDER", "tavily")
    monkeypatch.setattr(config, "TAVILY_API_KEY", FAKE_KEY)
    searcher, note = service.web_searcher()
    assert callable(searcher) and note == service.WEB_SEARCH_ENABLED_NOTE


def test_tavily_request_shape_and_parsing():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"results": [
            {"title": "Docker cơ bản", "url": "https://docs.example.com/docker", "content": "Hướng dẫn"},
            "bỏ qua phần tử không phải dict",
        ]})

    provider = TavilyProvider(FAKE_KEY, transport=httpx.MockTransport(handler))
    hits = provider.search("tài liệu học Docker cho backend", 5)
    assert seen["url"] == config.TAVILY_SEARCH_URL
    assert seen["auth"] == f"Bearer {FAKE_KEY}"
    assert seen["body"] == {"query": "tài liệu học Docker cho backend", "max_results": 5}
    assert hits == [WebHit("Docker cơ bản", "https://docs.example.com/docker", "Hướng dẫn", "tavily")]


@pytest.mark.parametrize("status, fragment", [(429, "hạn mức"), (401, "hạn mức"), (500, "500")])
def test_tavily_errors_never_leak_key(status, fragment):
    provider = TavilyProvider(
        FAKE_KEY, transport=httpx.MockTransport(lambda request: httpx.Response(status, text=FAKE_KEY))
    )
    with pytest.raises(errors.WebSearchError) as info:
        provider.search("q", 3)
    assert fragment in str(info.value) and FAKE_KEY not in str(info.value)


def test_tavily_network_error_reports_only_kind():
    def boom(request):
        raise httpx.ConnectError(f"không kết nối được {FAKE_KEY}")

    with pytest.raises(errors.WebSearchError) as info:
        TavilyProvider(FAKE_KEY, transport=httpx.MockTransport(boom)).search("q", 3)
    assert "ConnectError" in str(info.value) and FAKE_KEY not in str(info.value)


# ---------------------------------------------------------------- truy vấn, lọc, cache

def test_query_only_skill_and_position():
    assert build_query("Power BI", "data_analyst") == "tài liệu học Power BI cho data analyst"
    assert build_query(" Selenium ", "Kỹ sư kiểm thử phần mềm") == (
        "tài liệu học Selenium cho Kỹ sư kiểm thử phần mềm"
    )


def test_filter_hits_scheme_duplicates_blocked_domains_and_snippet(monkeypatch):
    hits = [
        _hit("ftp://files.example.com/a"),
        _hit("javascript:alert(1)"),
        _hit("https://www.topcv.vn/viec-lam/1"),
        _hit("https://vn.linkedin.com/jobs/2"),
        _hit("https://learn.example.com/sql/", title="", snippet="Xem https://x.example.com ngay " * 30),
        _hit("https://learn.example.com/sql"),  # trùng sau chuẩn hóa
        _hit("http://course.example.org/sql", title="Khóa SQL https://x.example.com"),
        _hit("https://third.example.net/sql"),
    ]
    kept = filter_hits(hits, max_results=2, snippet_chars=50)
    assert [h.url for h in kept] == ["https://learn.example.com/sql/", "http://course.example.org/sql"]
    assert kept[0].title == "learn.example.com"  # thiếu tiêu đề thì dùng tên miền
    assert "http" not in kept[0].snippet and len(kept[0].snippet) <= 51
    assert "http" not in kept[1].title


def test_search_caches_raw_results_on_disk(monkeypatch):
    calls = []

    class FakeProvider:
        name = "fake"

        def search(self, query, max_results):
            calls.append((query, max_results))
            return [_hit(f"https://site{i}.example.com/a") for i in range(max_results)]

    first = web_search.search("tài liệu học Docker cho backend", 3, provider=FakeProvider())
    second = web_search.search("tài liệu học Docker cho backend", 3, provider=FakeProvider())
    assert first == second and len(first) == 3
    assert calls == [("tài liệu học Docker cho backend", 3 + web_search.REQUEST_EXTRA_RESULTS)]
    assert list(config.WEB_SEARCH_CACHE_DIR.glob("fake_*.json"))


# ---------------------------------------------------------------- tích hợp lộ trình học

GAP = build_gap_report(
    [SkillRequirement("FastAPI", "required"), SkillRequirement("Docker", "required"),
     SkillRequirement("Redis", "preferred")],
    [SkillEvidence("FastAPI", "missing"), SkillEvidence("Docker", "missing"),
     SkillEvidence("Redis", "missing")],
)


def _kb_doc(slug, skill):
    return RetrievedDoc(title=f"Khóa {slug}", publisher="NXB hư cấu", url=f"https://example.org/{slug}",
                        score=0.9, metadata={"skills": skill, "level": "beginner"}, document="x")


@pytest.fixture
def kb_only_fastapi(monkeypatch):
    def fake_retrieve(query, use_rag=True, position=None, skills=None, **kwargs):
        docs = [_kb_doc("fastapi", "FastAPI")] if skills[0] == "FastAPI" else []
        return RetrievalContext(query=query, use_rag=True, docs=docs)

    monkeypatch.setattr(retriever, "retrieve_context", fake_retrieve)


def _fake_llm(monkeypatch, draft):
    prompts = []

    def fake(prompt, schema, namespace):
        prompts.append(prompt)
        return draft

    monkeypatch.setattr(llm, "invoke_structured", fake)
    return prompts


def test_web_hits_only_for_skills_without_kb_docs(monkeypatch, kb_only_fastapi):
    queries = []

    def searcher(query, max_results):
        queries.append((query, max_results))
        skill = "docker" if "Docker" in query else "redis"
        return [_hit(f"https://{skill}.example.com/guide", title=f"Hướng dẫn {skill}", snippet="Tóm tắt")]

    draft = LearningPathDraft(steps=[
        StepDraft(skill="FastAPI", reason="Viết https://bia.example.net", resource_ids=["TL1", "W2"]),
        StepDraft(skill="Docker", reason="r", resource_ids=["W1", "W9"]),
        StepDraft(skill="Redis", reason="r", resource_ids=[]),
    ])
    prompts = _fake_llm(monkeypatch, draft)
    path = build_learning_path(GAP, "backend", web_search=searcher)

    # Chỉ tìm web cho kỹ năng kho không có; truy vấn chỉ có kỹ năng + vị trí.
    assert queries == [("tài liệu học Docker cho backend", config.WEB_SEARCH_RESULTS_PER_SKILL),
                       ("tài liệu học Redis cho backend", config.WEB_SEARCH_RESULTS_PER_SKILL)]
    prompt = prompts[0]
    assert "[W1] Hướng dẫn docker — docker.example.com" in prompt and "Trích đoạn: Tóm tắt" in prompt
    assert "https://docker.example.com" not in prompt  # prompt không có link
    assert "Docker — Bắt buộc — CV chưa nhắc tới — mã học liệu được dùng: W1" in prompt

    fastapi, docker, redis = path.steps
    assert fastapi.web_sources == () and "FastAPI: W2" in path.cross_skill_citations
    assert docker.sources == () and docker.note == lp.STEP_WEB_ONLY_NOTE
    assert docker.web_sources == ({"title": "Hướng dẫn docker", "publisher": "docker.example.com",
                                   "url": "https://docker.example.com/guide", "provider": "fake",
                                   "kind": "web"},)
    assert "Docker: W9" in path.dropped_citations
    assert redis.web_sources == () and redis.note == lp.STEP_NO_VALID_CITATION_NOTE
    assert [s["url"] for s in path.web_sources] == ["https://docker.example.com/guide"]
    assert len(path.retrieved_web_sources) == 2
    assert path.metadata["web_search"] is True and path.metadata["n_web_searched_skills"] == 2

    # Hiển thị tách bạch nguồn kho và nguồn web.
    text = display.learning_path_markdown(path)
    assert f"{lp.WEB_SOURCE_LABEL}:\n- [Hướng dẫn docker](https://docker.example.com/guide)" in text
    sources = display.path_sources_markdown(path)
    assert lp.KB_SOURCE_LABEL in sources and lp.WEB_SOURCE_LABEL in sources
    assert "bia.example.net" not in path.to_markdown()

    # Chỉ số 6: mọi URL vẫn thuộc ngữ cảnh; web không tính là nguồn đã kiểm chứng.
    metrics = evaluate_learning_paths([path], allow_web_search=True)
    assert metrics.citations.in_context_rate == 1.0
    assert metrics.n_web_sources == 1 and metrics.n_paths_with_web_search == 1
    assert step_source_rate(path) == pytest.approx(1 / 3)


def test_web_search_limited_number_of_skills(monkeypatch, kb_only_fastapi):
    monkeypatch.setattr(config, "WEB_SEARCH_MAX_SKILLS", 1)
    queries = []
    _fake_llm(monkeypatch, LearningPathDraft(steps=[]))
    path = build_learning_path(GAP, "backend", web_search=lambda q, n: queries.append(q) or [])
    assert queries == ["tài liệu học Docker cho backend"]
    assert path.web_search_note == lp.WEB_SEARCH_LIMIT_NOTE.format(n=1)


def test_web_search_failure_does_not_break_path(monkeypatch, kb_only_fastapi):
    calls = []

    def failing(query, max_results):
        calls.append(query)
        raise errors.WebSearchError(errors.WEB_SEARCH_QUOTA_MESSAGE.format(status=429))

    _fake_llm(monkeypatch, LearningPathDraft(steps=[StepDraft(skill="FastAPI", reason="r",
                                                               resource_ids=["TL1"])]))
    path = build_learning_path(GAP, "backend", web_search=failing)
    assert len(calls) == 1  # lỗi đầu tiên thì dừng tìm tiếp
    assert path.web_search_note == lp.WEB_SEARCH_FAILED_NOTE
    assert path.metadata["web_search_failed"] == "WebSearchError"
    assert path.steps[0].sources and path.web_sources == ()
    assert lp.WEB_SEARCH_FAILED_NOTE in display.learning_path_markdown(path)


def test_web_hit_duplicate_of_kb_doc_is_dropped(monkeypatch):
    def fake_retrieve(query, use_rag=True, position=None, skills=None, **kwargs):
        docs = [_kb_doc("shared", "FastAPI")] if skills[0] == "FastAPI" else []
        return RetrievalContext(query=query, use_rag=True, docs=docs)

    monkeypatch.setattr(retriever, "retrieve_context", fake_retrieve)
    _fake_llm(monkeypatch, LearningPathDraft(steps=[]))
    path = build_learning_path(GAP, "backend", web_search=lambda q, n: [_hit("https://example.org/shared/")])
    assert path.retrieved_web_sources == ()


def test_default_and_no_rag_never_search(monkeypatch, kb_only_fastapi):
    def boom(query, max_results):
        raise AssertionError("không được tìm web")

    _fake_llm(monkeypatch, LearningPathDraft(steps=[]))
    path = build_learning_path(GAP, "backend")
    assert path.metadata["web_search"] is False and path.web_sources == ()
    no_rag = build_learning_path(GAP, "backend", use_rag=False, web_search=boom)
    assert no_rag.metadata["web_search"] is False
    evaluate_learning_paths([path, no_rag])  # đo mặc định: không lỗi khi tắt web


def test_evaluation_refuses_paths_with_web_search(monkeypatch, kb_only_fastapi):
    _fake_llm(monkeypatch, LearningPathDraft(steps=[]))
    path = build_learning_path(GAP, "backend", web_search=lambda q, n: [])
    with pytest.raises(ValueError, match="tìm kiếm web"):
        evaluate_learning_paths([path])
