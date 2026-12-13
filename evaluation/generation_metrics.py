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
- Chỉ số 7 (không bịa thông tin, career_rag/generation/cv_suggestions.py): tỉ lệ gợi ý sửa CV
  thêm kỹ năng/kinh nghiệm chưa được xác nhận, TRƯỚC lọc (trên mọi chỉnh sửa mô hình trả về)
  và SAU lọc (trên chỉnh sửa giữ lại). Sau lọc bằng 0 theo cách xây dựng vì bộ lọc và bộ kiểm
  là cùng một heuristic; số đáng xem là trước lọc và phân rã theo lý do. Phần heuristic không
  bắt được (xem docstring cv_suggestions) phải kiểm tay khi chấm.

Tìm kiếm web (13/12/2026, việc A): đánh giá Chương 3 (cấu hình có/không RAG) đo lộ trình KHÔNG có
tìm kiếm web, để kết quả chỉ phản ánh kho tri thức đã duyệt. build_learning_path mặc định
`web_search=None` (tắt), script đo không truyền tham số này; evaluate_learning_paths mặc định báo lỗi
nếu gặp lộ trình đã bật tìm kiếm web (`allow_web_search=False`). Muốn đo riêng phần web thì truyền
`allow_web_search=True` và ghi rõ trong báo cáo; số kết quả web được đếm riêng (`n_web_sources`),
không tính vào tỉ lệ bước có nguồn kiểm chứng.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from career_rag.generation.cv_suggestions import CVSuggestions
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
    n_paths_with_web_search: int = 0
    n_web_sources: int = 0


WEB_SEARCH_ON_ERROR = (
    "Có {count} lộ trình đã bật tìm kiếm web; đánh giá Chương 3 đo khi tắt tìm kiếm web. "
    "Lập lại lộ trình không truyền web_search, hoặc truyền allow_web_search=True và ghi rõ trong báo cáo."
)


def evaluate_learning_paths(
    paths: Iterable[LearningPath], allow_web_search: bool = False
) -> LearningPathMetrics:
    """Gộp các chỉ số trên nhiều lộ trình (micro: cộng dồn mọi bước, mọi trích dẫn).

    Mặc định báo ValueError nếu có lộ trình đã bật tìm kiếm web (xem docstring module).
    """
    paths = list(paths)
    with_web = sum(bool(path.metadata.get("web_search")) for path in paths)
    if with_web and not allow_web_search:
        raise ValueError(WEB_SEARCH_ON_ERROR.format(count=with_web))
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
        n_paths_with_web_search=with_web,
        n_web_sources=sum(len(path.web_sources) for path in paths),
    )


@dataclass(frozen=True)
class CVSuggestionMetrics:
    """Chỉ số 7, gộp micro trên nhiều lần gợi ý (mỗi CV × JD một lần).

    - `*_rate_before`: số chỉnh sửa thô có lỗi / số chỉnh sửa thô; None nếu không có chỉnh sửa.
    - `fabrication_*`: mọi lỗi bịa (kỹ năng, con số, tên riêng, link).
    - `unconfirmed_skill_*`: chỉ lỗi thêm kỹ năng (định nghĩa hẹp của chỉ số 7).
    - `*_rate_after`: trên chỉnh sửa giữ lại, đếm theo `kept_violations` (kiểm lại).
    - `reason_counts`: số chỉnh sửa thô bị loại theo từng mã lý do (một chỉnh sửa có thể có
      nhiều lý do).
    """

    n_runs: int
    n_raw_edits: int
    n_kept_edits: int
    n_rejected_edits: int
    n_raw_fabrications: int
    n_raw_unconfirmed_skills: int
    fabrication_rate_before: float | None
    unconfirmed_skill_rate_before: float | None
    n_kept_violations: int
    fabrication_rate_after: float | None
    reason_counts: dict[str, int]


def evaluate_cv_suggestions(results: Iterable[CVSuggestions]) -> CVSuggestionMetrics:
    """Chỉ số 7 trước và sau lọc trên nhiều kết quả gợi ý sửa CV."""
    results = list(results)
    n_raw = sum(result.n_raw_edits for result in results)
    n_kept = sum(len(result.edits) for result in results)
    rejected = [edit for result in results for edit in result.rejected]
    fabrications = sum(edit.is_fabrication for edit in rejected)
    skills = sum(edit.adds_unconfirmed_skill for edit in rejected)
    kept_edits_with_violation = sum(
        len({original for original, _ in result.kept_violations})
        for result in results
    )
    reason_counts: dict[str, int] = {}
    for edit in rejected:
        for reason in edit.reasons:
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
    return CVSuggestionMetrics(
        n_runs=len(results),
        n_raw_edits=n_raw,
        n_kept_edits=n_kept,
        n_rejected_edits=len(rejected),
        n_raw_fabrications=fabrications,
        n_raw_unconfirmed_skills=skills,
        fabrication_rate_before=fabrications / n_raw if n_raw else None,
        unconfirmed_skill_rate_before=skills / n_raw if n_raw else None,
        n_kept_violations=kept_edits_with_violation,
        fabrication_rate_after=kept_edits_with_violation / n_kept if n_kept else None,
        reason_counts=dict(sorted(reason_counts.items())),
    )
