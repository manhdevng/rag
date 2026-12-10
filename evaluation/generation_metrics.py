"""Chỉ số tự động cho lộ trình học (career_rag/generation/learning_path.py).

ADR 0001 mục 4:
- Chỉ số 6 (phần tự động): tái dùng retrieval_metrics.evaluate_citations trên bản Markdown
  của lộ trình, đối chiếu với URL đã truy xuất cho chính lộ trình đó. Vì URL trong lộ trình
  chỉ do code gắn từ kho, tỉ lệ này đúng 100% theo cách xây dựng; đo vẫn cần để phát hiện
  hồi quy. Số đáng xem hơn là `dropped_citations` (mã học liệu mô hình trích mà không có
  trong ngữ cảnh), `cross_skill_citations` (mã có trong ngữ cảnh nhưng truy xuất cho kỹ năng
  khác, đã bị loại) và `removed_text_urls` (URL mô hình tự viết vào chữ, đã bị xóa).
- Tỉ lệ bước có nguồn hợp lệ: số bước có ít nhất một học liệu đã kiểm chứng / số bước.
  Không có bước nào thì None, không phải 1.0. Dùng cho tiêu chí "có nguồn kiểm chứng" khi
  so sánh có/không RAG (chỉ số 8); bản không RAG luôn là 0.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from career_rag.generation.learning_path import LearningPath
from evaluation.retrieval_metrics import CitationMetrics, evaluate_citations


def step_source_rate(path: LearningPath) -> float | None:
    """Tỉ lệ bước có ít nhất một học liệu đã kiểm chứng; None nếu lộ trình rỗng."""
    if not path.steps:
        return None
    return sum(step.has_verified_source for step in path.steps) / len(path.steps)


@dataclass(frozen=True)
class LearningPathMetrics:
    n_paths: int
    n_steps: int
    n_steps_with_source: int
    step_source_rate: float | None
    n_dropped_citations: int
    n_cross_skill_citations: int
    n_removed_text_urls: int
    n_dropped_skills: int
    citations: CitationMetrics


def evaluate_learning_paths(paths: Iterable[LearningPath]) -> LearningPathMetrics:
    """Gộp các chỉ số trên nhiều lộ trình (micro: cộng dồn mọi bước, mọi trích dẫn)."""
    paths = list(paths)
    n_steps = sum(len(path.steps) for path in paths)
    with_source = sum(step.has_verified_source for path in paths for step in path.steps)
    return LearningPathMetrics(
        n_paths=len(paths),
        n_steps=n_steps,
        n_steps_with_source=with_source,
        step_source_rate=with_source / n_steps if n_steps else None,
        n_dropped_citations=sum(len(path.dropped_citations) for path in paths),
        n_cross_skill_citations=sum(len(path.cross_skill_citations) for path in paths),
        n_removed_text_urls=sum(path.removed_text_urls for path in paths),
        n_dropped_skills=sum(len(path.dropped_skills) for path in paths),
        citations=evaluate_citations((path.to_markdown(), path.retrieved_urls) for path in paths),
    )
