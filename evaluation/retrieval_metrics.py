"""Chỉ số 4 (Hit@k, MRR@k) và phần tự động của chỉ số 6 (URL trích dẫn có trong ngữ cảnh).

ADR 0001 mục 4. Viết tay, không thêm thư viện. Chưa có RAGAS context precision/recall:
RAGAS cần cài thêm thư viện (chỉ vào requirements-dev.txt theo ADR) và gọi LLM làm giám khảo.

Quy ước chỉ số 4 (so trên nhãn dạng data/gold/retrieval_queries.jsonl, `relevant` là URL):
- Hit@k của một câu = 1 nếu ít nhất một trong k kết quả đầu là URL liên quan, ngược lại 0.
- RR@k = 1/hạng của URL liên quan đầu tiên trong k kết quả đầu, 0 nếu không có.
  MRR@k, Hit@k của cả tập là trung bình trên các câu được tính.
- Câu có `relevant` rỗng (được phép, tối đa 2 câu/vị trí, có lý do ở notes) không định
  nghĩa được Hit/MRR nên bị loại khỏi trung bình và đếm riêng ở `skipped_no_relevant`.
- Câu chưa soạn (`query` rỗng) bị bỏ và đếm ở `skipped_unlabeled`.
- Thiếu kết quả truy xuất cho một câu được tính là lỗi (ValueError), không coi là 0 âm thầm.
- URL so theo career_rag.rag.citations.normalize_url.

Quy ước chỉ số 6 (phần tự động): tỉ lệ = số URL trích dẫn có trong tập URL đã truy xuất /
số URL trích dẫn. Đầu ra không trích URL nào thì tỉ lệ là None (không xác định), không
phải 1.0 — để đầu ra thiếu nguồn không làm đẹp số liệu; số đầu ra như vậy được đếm riêng.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from career_rag.rag.citations import extract_urls, normalize_url, urls_outside


# ---------------------------------------------------------------- chỉ số 4

def _first_relevant_rank(retrieved: Sequence[str], relevant: Iterable[str], k: int) -> int | None:
    if k <= 0:
        raise ValueError(f"k phải dương, nhận {k}")
    relevant_keys = {normalize_url(url) for url in relevant}
    for rank, url in enumerate(retrieved[:k], start=1):
        if normalize_url(url) in relevant_keys:
            return rank
    return None


def hit_at_k(retrieved: Sequence[str], relevant: Iterable[str], k: int = 5) -> float:
    """1.0 nếu trong k URL đầu có URL liên quan, ngược lại 0.0."""
    return 1.0 if _first_relevant_rank(retrieved, relevant, k) is not None else 0.0


def reciprocal_rank_at_k(retrieved: Sequence[str], relevant: Iterable[str], k: int = 5) -> float:
    """1/hạng của URL liên quan đầu tiên trong k URL đầu; 0.0 nếu không có."""
    rank = _first_relevant_rank(retrieved, relevant, k)
    return 1.0 / rank if rank is not None else 0.0


@dataclass(frozen=True)
class QueryScore:
    query_id: str
    hit: float
    reciprocal_rank: float
    first_relevant_rank: int | None


@dataclass(frozen=True)
class RetrievalMetrics:
    k: int
    n: int
    hit_at_k: float
    mrr_at_k: float
    per_query: list[QueryScore]
    skipped_no_relevant: list[str] = field(default_factory=list)
    skipped_unlabeled: list[str] = field(default_factory=list)


def evaluate_retrieval(
    gold_queries: Iterable[Mapping], predictions: Mapping[str, Sequence[str]], k: int = 5
) -> RetrievalMetrics:
    """So kết quả truy xuất với nhãn vàng dạng retrieval_queries.jsonl.

    `gold_queries`: các bản ghi {"query_id", "position", "query", "relevant": [url, ...]}.
    `predictions`: {query_id: [url theo thứ tự hạng]} — ví dụ [d.url for d in retrieve(...)].
    """
    per_query: list[QueryScore] = []
    no_relevant: list[str] = []
    unlabeled: list[str] = []
    missing: list[str] = []
    for record in gold_queries:
        query_id = record["query_id"]
        if not (record.get("query") or "").strip():
            unlabeled.append(query_id)
            continue
        relevant = record.get("relevant") or []
        if not relevant:
            no_relevant.append(query_id)
            continue
        if query_id not in predictions:
            missing.append(query_id)
            continue
        retrieved = list(predictions[query_id])
        rank = _first_relevant_rank(retrieved, relevant, k)
        per_query.append(QueryScore(
            query_id=query_id,
            hit=1.0 if rank is not None else 0.0,
            reciprocal_rank=1.0 / rank if rank is not None else 0.0,
            first_relevant_rank=rank,
        ))
    if missing:
        raise ValueError("Thiếu kết quả truy xuất cho các câu: " + ", ".join(missing))
    if not per_query:
        raise ValueError("Không có câu truy vấn nào có nhãn liên quan để đánh giá")
    n = len(per_query)
    return RetrievalMetrics(
        k=k,
        n=n,
        hit_at_k=sum(score.hit for score in per_query) / n,
        mrr_at_k=sum(score.reciprocal_rank for score in per_query) / n,
        per_query=per_query,
        skipped_no_relevant=no_relevant,
        skipped_unlabeled=unlabeled,
    )


# ---------------------------------------------------------------- chỉ số 6 (tự động)

@dataclass(frozen=True)
class CitationCheck:
    cited: list[str]
    outside_context: list[str]

    @property
    def in_context_rate(self) -> float | None:
        """Tỉ lệ URL trích dẫn có trong ngữ cảnh; None khi không trích URL nào."""
        if not self.cited:
            return None
        return (len(self.cited) - len(self.outside_context)) / len(self.cited)


def check_citations(output_text: str, retrieved_urls: Iterable[str]) -> CitationCheck:
    """Tách URL trong một đầu ra và đối chiếu với tập URL đã truy xuất cho đầu ra đó."""
    cited = extract_urls(output_text)
    return CitationCheck(cited=cited, outside_context=urls_outside(cited, retrieved_urls))


@dataclass(frozen=True)
class CitationMetrics:
    n_outputs: int
    n_cited: int
    n_in_context: int
    in_context_rate: float | None
    outputs_without_citation: int
    outside_context: list[str]


def evaluate_citations(items: Iterable[tuple[str, Iterable[str]]]) -> CitationMetrics:
    """Gộp chỉ số 6 trên nhiều đầu ra: mỗi phần tử là (văn bản đầu ra, URL đã truy xuất).

    Tỉ lệ tính micro (gộp mọi URL trích dẫn), None nếu không đầu ra nào trích URL.
    """
    n_outputs = n_cited = n_outside = without = 0
    outside: list[str] = []
    for text, retrieved in items:
        check = check_citations(text, list(retrieved))
        n_outputs += 1
        n_cited += len(check.cited)
        n_outside += len(check.outside_context)
        outside.extend(check.outside_context)
        if not check.cited:
            without += 1
    rate = (n_cited - n_outside) / n_cited if n_cited else None
    return CitationMetrics(
        n_outputs=n_outputs,
        n_cited=n_cited,
        n_in_context=n_cited - n_outside,
        in_context_rate=rate,
        outputs_without_citation=without,
        outside_context=outside,
    )
