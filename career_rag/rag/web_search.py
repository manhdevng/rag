"""Tìm học liệu bằng tìm kiếm web khi kho tri thức không có (ADR 0001 mục 6).

Giao diện chung: `search(query, max_results) -> list[WebHit]` (WebHit: title, url, snippet, provider).
Nhà cung cấp chọn bằng config.WEB_SEARCH_PROVIDER ("tavily" hoặc "none", mặc định "none"). Thêm nhà
cung cấp mới chỉ cần viết một lớp có `name` và `search(query, max_results)` rồi đăng ký vào
PROVIDER_FACTORIES; phần lọc, cache và giao diện chung giữ nguyên.

- Tắt: provider "none", hoặc "tavily" mà thiếu TAVILY_API_KEY → get_provider() trả None, search()
  trả [] mà không gọi mạng. Giá trị provider lạ → WebSearchError (bên gọi coi như tắt).
- Tavily: POST config.TAVILY_SEARCH_URL qua httpx, header `Authorization: Bearer <khóa>`, body JSON
  {"query", "max_results"}; kết quả ở `results[]` (`title`, `url`, `content`). Khóa không bao giờ
  được in hay đưa vào thông báo lỗi; lỗi mạng chỉ báo tên loại lỗi.
- Lọc (filter_hits): chỉ http/https, bỏ trùng url (citations.normalize_url), bỏ tên miền trong
  config.WEB_SEARCH_BLOCKED_DOMAINS (trang tuyển dụng, mạng xã hội; kể cả tên miền con), xóa URL
  trong tiêu đề/đoạn trích, cắt đoạn trích ở config.WEB_SEARCH_SNIPPET_CHARS. Không tải trang để
  kiểm tra nội dung: kết quả web luôn được ghi là "chưa qua duyệt".
- Cache đĩa (config.WEB_SEARCH_CACHE_DIR) theo hash của (nhà cung cấp, số kết quả xin, truy vấn):
  truy vấn chỉ gồm tên kỹ năng và tên vị trí (build_query), không có dữ liệu cá nhân. Cache lưu kết
  quả THÔ trước khi lọc, nên đổi danh sách chặn không cần xóa cache.

Không phải lời gọi mô hình ngôn ngữ nên không đi qua career_rag/llm.py.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

from career_rag import config
from career_rag.errors import (
    WEB_SEARCH_BAD_RESPONSE_MESSAGE,
    WEB_SEARCH_HTTP_MESSAGE,
    WEB_SEARCH_NETWORK_MESSAGE,
    WEB_SEARCH_QUOTA_MESSAGE,
    WEB_SEARCH_UNKNOWN_PROVIDER_MESSAGE,
    WebSearchError,
)
from career_rag.rag.citations import extract_urls, normalize_url

PROVIDER_NONE = "none"
PROVIDER_TAVILY = "tavily"
# Xin dư một chút so với số kết quả cần (rồi lọc, cắt) vì một số kết quả bị bỏ khi lọc. Nhà cung
# cấp tính hạn mức theo lượt gọi, không theo số kết quả.
REQUEST_EXTRA_RESULTS = 2
MAX_REQUEST_RESULTS = 10


@dataclass(frozen=True)
class WebHit:
    """Một kết quả tìm kiếm web. `provider` là tên nhà cung cấp (ví dụ "tavily")."""

    title: str
    url: str
    snippet: str
    provider: str

    @property
    def domain(self) -> str:
        host = (urlsplit(self.url).hostname or "").lower()
        return host.removeprefix("www.")

    def as_source(self) -> dict[str, str]:
        """Dạng nguồn trích dẫn: tên, "nhà phát hành" là tên miền, link, loại nguồn."""
        return {
            "title": self.title, "publisher": self.domain, "url": self.url,
            "provider": self.provider, "kind": "web",
        }


WebSearcher = Callable[[str, int], Sequence[WebHit]]


class WebSearchProvider(Protocol):
    """Giao diện một nhà cung cấp tìm kiếm web."""

    name: str

    def search(self, query: str, max_results: int) -> list[WebHit]: ...


class TavilyProvider:
    """Tìm kiếm qua Tavily Search API (httpx). `transport` để test thay mạng bằng httpx.MockTransport."""

    name = PROVIDER_TAVILY

    def __init__(self, api_key: str, timeout: float | None = None, transport: Any = None) -> None:
        if not api_key:
            raise ValueError("Thiếu khóa Tavily")
        self._api_key = api_key
        self._timeout = config.WEB_SEARCH_TIMEOUT_SECONDS if timeout is None else timeout
        self._transport = transport

    def __repr__(self) -> str:  # không bao giờ lộ khóa khi in đối tượng
        return "TavilyProvider()"

    def search(self, query: str, max_results: int) -> list[WebHit]:
        import httpx

        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                response = client.post(
                    config.TAVILY_SEARCH_URL,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={"query": query, "max_results": max_results},
                )
        except httpx.HTTPError as exc:
            raise WebSearchError(WEB_SEARCH_NETWORK_MESSAGE.format(kind=type(exc).__name__)) from None
        if response.status_code in (401, 403, 429, 432, 433):
            raise WebSearchError(WEB_SEARCH_QUOTA_MESSAGE.format(status=response.status_code))
        if response.status_code != 200:
            raise WebSearchError(WEB_SEARCH_HTTP_MESSAGE.format(status=response.status_code))
        try:
            results = response.json().get("results") or []
        except (ValueError, AttributeError):
            raise WebSearchError(WEB_SEARCH_BAD_RESPONSE_MESSAGE) from None
        if not isinstance(results, list):
            raise WebSearchError(WEB_SEARCH_BAD_RESPONSE_MESSAGE)
        return [
            WebHit(
                title=str(item.get("title") or ""), url=str(item.get("url") or ""),
                snippet=str(item.get("content") or ""), provider=self.name,
            )
            for item in results if isinstance(item, dict)
        ]


def _tavily_factory() -> WebSearchProvider | None:
    return TavilyProvider(config.TAVILY_API_KEY) if config.TAVILY_API_KEY else None


# Tên nhà cung cấp → hàm tạo (trả None khi thiếu khóa). Thêm nhà cung cấp: thêm một dòng ở đây.
PROVIDER_FACTORIES: dict[str, Callable[[], WebSearchProvider | None]] = {
    PROVIDER_TAVILY: _tavily_factory,
}


def get_provider(name: str | None = None) -> WebSearchProvider | None:
    """Nhà cung cấp theo cấu hình; None nếu tính năng tắt ("none" hoặc thiếu khóa).

    Tên lạ → WebSearchError (không âm thầm chọn nhà cung cấp khác).
    """
    name = (config.WEB_SEARCH_PROVIDER if name is None else name).strip().lower() or PROVIDER_NONE
    if name == PROVIDER_NONE:
        return None
    factory = PROVIDER_FACTORIES.get(name)
    if factory is None:
        raise WebSearchError(WEB_SEARCH_UNKNOWN_PROVIDER_MESSAGE.format(provider=name))
    return factory()


# ---------------------------------------------------------------- truy vấn, lọc

def build_query(skill: str, position: str) -> str:
    """Câu truy vấn cho một kỹ năng: chỉ gồm tên kỹ năng, tên vị trí và vài chữ cố định.

    Không bao giờ chứa nội dung CV. Mã vị trí như "data_analyst" được đổi gạch dưới thành khoảng trắng.
    """
    skill = " ".join((skill or "").split())
    position = " ".join((position or "").replace("_", " ").split())
    return f"tài liệu học {skill} cho {position}".strip() if position else f"tài liệu học {skill}"


def _blocked(domain: str, blocked: Iterable[str]) -> bool:
    return any(domain == item or domain.endswith("." + item) for item in blocked)


def _clean_text(text: str) -> str:
    """Bỏ URL và gộp khoảng trắng (đoạn trích đi vào prompt; mô hình không được có link để chép)."""
    for url in extract_urls(text):
        text = text.replace(url, " ")
    return " ".join(text.split())


def _cut(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0] or text[:limit]
    return cut.rstrip(" ,.;:") + "…"


def filter_hits(
    hits: Iterable[WebHit],
    max_results: int,
    blocked_domains: Iterable[str] | None = None,
    snippet_chars: int | None = None,
) -> list[WebHit]:
    """Lọc kết quả (xem docstring module), giữ tối đa `max_results`, theo thứ tự nhà cung cấp trả."""
    blocked = tuple(config.WEB_SEARCH_BLOCKED_DOMAINS if blocked_domains is None else blocked_domains)
    limit = config.WEB_SEARCH_SNIPPET_CHARS if snippet_chars is None else snippet_chars
    seen: set[str] = set()
    kept: list[WebHit] = []
    for hit in hits:
        url = (hit.url or "").strip()
        parts = urlsplit(url)
        if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
            continue
        key = normalize_url(url)
        if key in seen:
            continue
        candidate = WebHit(hit.title, url, hit.snippet, hit.provider)
        if _blocked(candidate.domain, blocked):
            continue
        seen.add(key)
        title = _clean_text(hit.title) or candidate.domain
        kept.append(WebHit(
            title=_cut(title, 200), url=url, snippet=_cut(_clean_text(hit.snippet), limit),
            provider=hit.provider,
        ))
        if len(kept) >= max_results:
            break
    return kept


# ---------------------------------------------------------------- cache, hàm chính

def _cache_path(provider: str, n_request: int, query: str) -> Path:
    digest = hashlib.sha256(f"{provider}:{n_request}:{query}".encode("utf-8")).hexdigest()
    return config.WEB_SEARCH_CACHE_DIR / f"{provider}_{digest}.json"


def search(
    query: str,
    max_results: int | None = None,
    provider: WebSearchProvider | None = None,
    use_cache: bool = True,
) -> list[WebHit]:
    """Tìm `query` trên web, trả tối đa `max_results` kết quả đã lọc.

    `provider` None thì lấy theo cấu hình; tính năng tắt thì trả [] (không gọi mạng). Lỗi mạng,
    hạn mức → WebSearchError (bên gọi bỏ qua phần tìm web). Kết quả thô được cache đĩa.
    """
    n = config.WEB_SEARCH_RESULTS_PER_SKILL if max_results is None else max_results
    if not query or not query.strip() or n <= 0:
        return []
    provider = provider if provider is not None else get_provider()
    if provider is None:
        return []
    n_request = min(n + REQUEST_EXTRA_RESULTS, MAX_REQUEST_RESULTS)
    path = _cache_path(provider.name, n_request, query)
    raw: list[WebHit] | None = None
    if use_cache and path.exists():
        try:
            raw = [WebHit(**item) for item in json.loads(path.read_text(encoding="utf-8"))]
        except (ValueError, TypeError):
            raw = None  # file cache hỏng: tìm lại
    if raw is None:
        raw = list(provider.search(query, n_request))
        if use_cache:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps([asdict(hit) for hit in raw], ensure_ascii=False), encoding="utf-8"
            )
    return filter_hits(raw, n)


def make_searcher(provider: WebSearchProvider, use_cache: bool = True) -> WebSearcher:
    """Hàm tìm kiếm gắn với một nhà cung cấp, để truyền vào learning_path.build_learning_path."""

    def searcher(query: str, max_results: int) -> list[WebHit]:
        return search(query, max_results, provider=provider, use_cache=use_cache)

    return searcher


def configured_searcher() -> WebSearcher | None:
    """Hàm tìm kiếm theo cấu hình .env; None nếu tính năng tắt. Tên nhà cung cấp lạ → WebSearchError."""
    provider = get_provider()
    return None if provider is None else make_searcher(provider)
