"""Truy xuất học liệu từ kho Chroma, có lọc theo siêu dữ liệu.

Hai lớp giao diện:
- retrieve(): trả danh sách RetrievedDoc (title, publisher, url, score, metadata). Không có
  tài liệu khớp thì trả danh sách rỗng — không bao giờ bịa tài liệu.
- retrieve_context(): dành cho nhóm generation (tuần 7). Có cờ `use_rag` để chạy cấu hình
  "không RAG" khi so sánh (chỉ số 8 ADR 0001): khi tắt, không truy xuất gì, `sources` rỗng
  và `message` nói rõ đầu ra không có nguồn để dẫn.

Lọc kỹ năng theo nghĩa "dạy ít nhất một trong các kỹ năng" ($or trên khóa boolean
skill:<canonical>, xem store.py). Kỹ năng truyền vào phải là canonical của danh mục.
Các bộ lọc khác nhau ghép bằng $and. Tham số None hoặc danh sách rỗng là không lọc.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from career_rag import config, llm
from career_rag.matching.taxonomy_io import split_multi
from career_rag.rag.learning_io import LEARNING_LEVELS
from career_rag.rag.store import open_collection, skill_key

FilterValue = str | Sequence[str] | None
# Số lần truy xuất chạy cùng lúc (map_parallel). Mỗi lần chủ yếu chờ mạng (embedding, kho
# Supabase), nên chạy song song rút thời gian lập lộ trình nhiều kỹ năng từ tổng xuống gần bằng
# lần chậm nhất. Giữ nhỏ để không chạm giới hạn tốc độ của API embedding.
MAX_PARALLEL_RETRIEVALS = 6


@dataclass(frozen=True)
class RetrievedDoc:
    """Một học liệu truy xuất được. `score` là độ tương đồng cosine (cao hơn là gần hơn)."""

    title: str
    publisher: str
    url: str
    score: float
    metadata: dict[str, Any]
    document: str = ""

    @property
    def skills(self) -> list[str]:
        return split_multi(self.metadata.get("skills"))

    def as_source(self) -> dict[str, str]:
        """Dạng nguồn trích dẫn trả kèm nội dung sinh ra: tên, nhà phát hành, link."""
        return {"title": self.title, "publisher": self.publisher, "url": self.url}


@dataclass(frozen=True)
class RetrievalContext:
    """Ngữ cảnh đưa cho bước sinh nội dung, kèm danh sách nguồn được phép trích dẫn."""

    query: str
    use_rag: bool
    docs: list[RetrievedDoc] = field(default_factory=list)
    message: str = ""

    @property
    def sources(self) -> list[dict[str, str]]:
        return [doc.as_source() for doc in self.docs]

    @property
    def allowed_urls(self) -> set[str]:
        return {doc.url for doc in self.docs}


def _as_list(value: FilterValue) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [item for item in value if item and item.strip()]


def _field_clause(name: str, values: list[str]) -> dict[str, Any]:
    if len(values) == 1:
        return {name: values[0]}
    return {name: {"$in": values}}


def build_where(
    position: FilterValue = None,
    skills: FilterValue = None,
    level: FilterValue = None,
    language: FilterValue = None,
) -> dict[str, Any] | None:
    """Dựng bộ lọc `where` của Chroma; None nếu không lọc gì."""
    levels = _as_list(level)
    bad = [item for item in levels if item not in LEARNING_LEVELS]
    if bad:
        raise ValueError(f"level không hợp lệ: {bad}; chỉ nhận {list(LEARNING_LEVELS)}")

    clauses: list[dict[str, Any]] = []
    for name, values in (("position", _as_list(position)), ("level", levels),
                         ("language", _as_list(language))):
        if values:
            clauses.append(_field_clause(name, values))
    skill_clauses = [{skill_key(skill): True} for skill in dict.fromkeys(_as_list(skills))]
    if len(skill_clauses) == 1:
        clauses.append(skill_clauses[0])
    elif skill_clauses:
        clauses.append({"$or": skill_clauses})

    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def retrieve(
    query: str,
    position: FilterValue = None,
    skills: FilterValue = None,
    level: FilterValue = None,
    language: FilterValue = None,
    k: int | None = None,
    collection=None,
) -> list[RetrievedDoc]:
    """Truy xuất tối đa k học liệu gần `query` nhất thỏa bộ lọc, sắp theo điểm giảm dần.

    Kết quả không trùng url (một url có thể nằm trong file của nhiều vị trí). Kho chưa nạp
    thì báo store.KnowledgeBaseError; kho có nhưng không tài liệu nào khớp thì trả [].
    """
    if not query or not query.strip():
        raise ValueError("Câu truy vấn rỗng")
    k = config.RETRIEVAL_TOP_K if k is None else k
    if k <= 0:
        raise ValueError(f"k phải dương, nhận {k}")
    where = build_where(position, skills, level, language)
    collection = collection if collection is not None else open_collection(create=False)

    total = collection.count()
    if total == 0:
        return []
    query_vector = llm.embed_query(query)

    # Lấy dư rồi bỏ trùng url; chưa đủ k thì lấy rộng hơn cho tới khi hết kho.
    n_results = min(k, total)
    while True:
        raw = collection.query(
            query_embeddings=[query_vector],
            n_results=n_results,
            where=where,
            include=["metadatas", "documents", "distances"],
        )
        returned = len((raw.get("ids") or [[]])[0] or [])
        docs = _dedupe(_to_docs(raw))
        # Kho trả ít hơn số đã xin nghĩa là bộ lọc đã hết tài liệu khớp: lấy rộng hơn cũng không
        # thêm gì (trước đây vòng lặp nhân đôi tới hết kho, tới 7 lượt gọi cho một kỹ năng không
        # có học liệu, mỗi lượt là một lần gọi mạng khi kho ở Supabase).
        if len(docs) >= k or n_results >= total or returned < n_results:
            return docs[:k]
        n_results = min(n_results * 2, total)


def _to_docs(raw: dict[str, Any]) -> list[RetrievedDoc]:
    metadatas = (raw.get("metadatas") or [[]])[0] or []
    documents = (raw.get("documents") or [[]])[0] or [""] * len(metadatas)
    distances = (raw.get("distances") or [[]])[0] or [0.0] * len(metadatas)
    docs: list[RetrievedDoc] = []
    for metadata, document, distance in zip(metadatas, documents, distances):
        metadata = dict(metadata or {})
        docs.append(RetrievedDoc(
            title=str(metadata.get("title", "")),
            publisher=str(metadata.get("publisher", "")),
            url=str(metadata.get("url", "")),
            score=1.0 - float(distance),
            metadata=metadata,
            document=document or "",
        ))
    return docs


def _dedupe(docs: list[RetrievedDoc]) -> list[RetrievedDoc]:
    seen: set[str] = set()
    unique: list[RetrievedDoc] = []
    for doc in sorted(docs, key=lambda item: item.score, reverse=True):
        if doc.url and doc.url not in seen:
            seen.add(doc.url)
            unique.append(doc)
    return unique


def retrieve_context(
    query: str,
    use_rag: bool = True,
    position: FilterValue = None,
    skills: FilterValue = None,
    level: FilterValue = None,
    language: FilterValue = None,
    k: int | None = None,
    collection=None,
) -> RetrievalContext:
    """Ngữ cảnh cho bước sinh nội dung; use_rag=False là cấu hình đối chứng không RAG."""
    if not use_rag:
        return RetrievalContext(
            query=query, use_rag=False,
            message="Đã tắt RAG: không truy xuất học liệu, đầu ra không có nguồn để dẫn.",
        )
    docs = retrieve(query, position=position, skills=skills, level=level,
                    language=language, k=k, collection=collection)
    message = "" if docs else (
        "Không tìm thấy học liệu phù hợp trong kho; không có nguồn để dẫn cho yêu cầu này."
    )
    return RetrievalContext(query=query, use_rag=True, docs=docs, message=message)


def format_context(docs: Sequence[RetrievedDoc]) -> str:
    """Ngữ cảnh dạng văn bản để chèn vào prompt: mỗi tài liệu đánh số, kèm tên, nguồn, link."""
    blocks = []
    for number, doc in enumerate(docs, start=1):
        blocks.append(
            f"[{number}] {doc.title} — {doc.publisher}\nLink: {doc.url}\n{doc.document}".rstrip()
        )
    return "\n\n".join(blocks)


def map_parallel(func: Callable[[Any], Any], items: Sequence[Any]) -> list[Any]:
    """Gọi func cho từng phần tử, song song, giữ đúng thứ tự; lỗi của một lần gọi được ném lại."""
    items = list(items)
    if len(items) <= 1:
        return [func(item) for item in items]
    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL_RETRIEVALS, len(items))) as pool:
        return list(pool.map(func, items))
