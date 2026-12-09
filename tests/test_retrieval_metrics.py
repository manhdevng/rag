"""Test cho evaluation/retrieval_metrics.py và career_rag/rag/citations.py (số liệu tính tay)."""
from __future__ import annotations

import pytest

from career_rag.rag.citations import extract_urls, normalize_url
from evaluation.retrieval_metrics import (
    check_citations,
    evaluate_citations,
    evaluate_retrieval,
    hit_at_k,
    reciprocal_rank_at_k,
)

A, B, C, D, E, F = (f"https://ex.org/{name}" for name in "abcdef")


def test_hit_and_rr_single_query():
    assert hit_at_k([A, B, C], [C]) == 1.0
    assert reciprocal_rank_at_k([A, B, C], [C]) == pytest.approx(1 / 3)
    assert reciprocal_rank_at_k([A, B, C], [B, C]) == pytest.approx(1 / 2)
    # Liên quan nằm ở hạng 6 thì ngoài top-5.
    assert hit_at_k([B, C, D, E, F, A], [A], k=5) == 0.0
    assert reciprocal_rank_at_k([B, C, D, E, F, A], [A], k=5) == 0.0
    with pytest.raises(ValueError):
        hit_at_k([A], [A], k=0)


def test_evaluate_retrieval_matches_hand_computation():
    gold = [
        {"query_id": "q1", "query": "a", "relevant": [A]},          # hạng 1 -> RR 1
        {"query_id": "q2", "query": "b", "relevant": [C, F]},       # hạng 3 -> RR 1/3
        {"query_id": "q3", "query": "c", "relevant": [F]},          # không có -> 0
        {"query_id": "q4", "query": "d", "relevant": [], "notes": "không có học liệu"},
        {"query_id": "q5", "query": "", "relevant": []},             # chưa soạn
    ]
    predictions = {
        "q1": [A, B, C, D, E],
        "q2": [A, B, C + "/", D, E],  # dấu '/' cuối vẫn khớp
        "q3": [A, B, C, D, E],
    }
    metrics = evaluate_retrieval(gold, predictions, k=5)
    assert metrics.n == 3
    assert metrics.hit_at_k == pytest.approx(2 / 3)
    assert metrics.mrr_at_k == pytest.approx((1 + 1 / 3 + 0) / 3)
    assert metrics.per_query[1].first_relevant_rank == 3
    assert metrics.skipped_no_relevant == ["q4"]
    assert metrics.skipped_unlabeled == ["q5"]


def test_missing_prediction_is_an_error():
    with pytest.raises(ValueError, match="q1"):
        evaluate_retrieval([{"query_id": "q1", "query": "a", "relevant": [A]}], {})


def test_extract_urls_strips_punctuation_and_dedupes():
    text = (f"Xem [FastAPI]({A}). Thêm {B}, và {A}/ nữa; cuối cùng <{C}>.")
    assert extract_urls(text) == [A, B, C]
    assert normalize_url("HTTPS://Ex.org/Path/") == "https://ex.org/Path"


def test_citation_rate_single_output():
    check = check_citations(f"Học tại {A} và {D}.", [A, B, C])
    assert check.cited == [A, D]
    assert check.outside_context == [D]
    assert check.in_context_rate == pytest.approx(0.5)
    assert check_citations("Không có link nào.", [A]).in_context_rate is None


def test_citation_rate_aggregated_micro():
    metrics = evaluate_citations([
        (f"{A} {B}", [A, B]),         # 2/2
        (f"{A} {E}", [A]),            # 1/2
        ("không dẫn nguồn", [A]),     # không tính vào mẫu số
    ])
    assert metrics.n_cited == 4 and metrics.n_in_context == 3
    assert metrics.in_context_rate == pytest.approx(0.75)
    assert metrics.outputs_without_citation == 1
    assert metrics.outside_context == [E]
    assert evaluate_citations([("trống", [])]).in_context_rate is None
