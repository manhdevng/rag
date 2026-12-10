"""Các bước giao diện cần nhưng không thuộc riêng nhóm nào: nạp tài nguyên, phân tích có đường lui.

- Nạp danh mục kỹ năng, bảng kỹ năng gần, kho học liệu; lỗi đổi thành UserFacingError tiếng Việt
  (không lộ đường dẫn máy chủ). app.py bọc các hàm nạp bằng st.cache_resource.
- run_analysis(): gọi pipeline.analyze với bộ phân loại minh chứng "llm"; thiếu khóa hoặc lần gọi
  mô hình ở bước phân loại minh chứng lỗi (ví dụ hết hạn mức) thì tự chuyển sang "rules" và ghi
  rõ lý do. Bước trích yêu cầu JD cần mô hình và KHÔNG có đường lui: lỗi ở bước đó được báo lên.
- JD mẫu: chỉ liệt kê và đọc JD của tập phát triển (config.DEV_JD_NUMBERS); file JD tập đánh giá
  bị bỏ qua theo tên, không bao giờ được mở.

Không import streamlit; không giữ trạng thái người dùng (CV chỉ đi qua tham số).
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from career_rag import config, errors, pipeline
from career_rag.extraction.jd_requirements import JDSkillExtractor
from career_rag.extraction.skill_extractor import JDLine, JDSkillItem
from career_rag.matching.normalizer import SkillTaxonomy, TaxonomyError
from career_rag.ui.display import JD_NEEDS_MODEL_NOTE, LLM_FAILED_FALLBACK_NOTE, NO_KEY_FALLBACK_NOTE

JD_HEADER_SEPARATOR = "---"


# ---------------------------------------------------------------- tài nguyên dùng chung

def load_app_taxonomy(path: Path | None = None) -> SkillTaxonomy:
    """Nạp danh mục kỹ năng; thiếu file hoặc file hỏng thì báo TaxonomyNotReadyError."""
    from career_rag.matching.normalizer import load_taxonomy

    try:
        return load_taxonomy(path)
    except (FileNotFoundError, TaxonomyError) as exc:
        raise errors.TaxonomyNotReadyError(errors.TAXONOMY_NOT_READY_MESSAGE) from exc


def load_app_related_skills(taxonomy: SkillTaxonomy) -> dict[str, frozenset[str]]:
    """Bảng kỹ năng gần; file lỗi thì coi như chưa có cặp nào (chỉ ảnh hưởng nhãn `partial`)."""
    from career_rag.matching.related_skills import load_related_skills

    try:
        return load_related_skills(taxonomy=taxonomy)
    except ValueError:
        return {}


def prerequisites_from_taxonomy(taxonomy: SkillTaxonomy) -> dict[str, tuple[str, ...]]:
    """{kỹ năng: kỹ năng tiên quyết} từ cột prerequisites của danh mục, cho lộ trình học."""
    return {
        canonical: entry.prerequisites
        for canonical, entry in taxonomy.entries.items()
        if entry.prerequisites
    }


def open_knowledge_base() -> Any:
    """Mở collection học liệu đã nạp (không tạo mới); chưa có thì báo KnowledgeBaseNotReadyError."""
    from career_rag.rag.store import KnowledgeBaseError, open_collection

    try:
        return open_collection(create=False)
    except KnowledgeBaseError as exc:
        raise errors.KnowledgeBaseNotReadyError(errors.KB_NOT_READY_MESSAGE) from exc


def prepare_generation(use_rag: bool, get_collection: Callable[[], Any]) -> Any:
    """Kiểm tra trước một bước sinh nội dung; trả collection học liệu (use_rag) hoặc None.

    Thứ tự kiểm tra: khóa mô hình → khóa embedding → kho học liệu, để người dùng thấy lỗi cơ bản
    nhất trước. `get_collection` chỉ được gọi khi cần RAG (app truyền hàm có st.cache_resource).
    """
    errors.check_api_key()
    if not use_rag:
        return None
    errors.check_embedding_key()
    collection = get_collection()
    pipeline.ensure_generation_ready(use_rag=True, collection=collection)
    return collection


def optional_resources(get_collection: Callable[[], Any]) -> tuple[Any, str]:
    """Kho học liệu cho phần "học liệu tham khảo" (phỏng vấn); chưa sẵn sàng thì (None, lý do).

    Phỏng vấn vẫn chạy được không cần kho, nên lỗi kho chỉ thành một dòng thông báo.
    """
    try:
        return prepare_generation(True, get_collection), ""
    except errors.UserFacingError as exc:
        return None, errors.to_user_message(exc)


def has_llm_key() -> bool:
    try:
        errors.check_api_key()
    except errors.MissingAPIKeyError:
        return False
    return True


# ---------------------------------------------------------------- phân tích có đường lui

@dataclass(frozen=True)
class AnalysisOutcome:
    """Kết quả phân tích kèm thông tin bộ phân loại đã dùng.

    `fallback_reason` khác rỗng khi ứng dụng đã chuyển từ "llm" sang "rules"; hiển thị cho
    người dùng để họ biết đang dùng bộ nào.
    """

    result: pipeline.AnalysisResult
    requested_classifier: str
    fallback_reason: str = ""

    @property
    def classifier(self) -> str:
        return self.result.classifier


class _OnceExtractor:
    """Bọc hàm trích kỹ năng JD: gọi thật một lần, lần sau trả lại kết quả cũ.

    Dùng khi chạy lại phân tích bằng bộ luật: JD đã trích thành công thì không gọi mô hình lại.
    `succeeded` cho biết bước trích JD đã xong, để phân biệt lỗi ở bước JD (không có đường lui)
    với lỗi ở bước phân loại minh chứng (có đường lui).
    """

    def __init__(self, inner: JDSkillExtractor) -> None:
        self._inner = inner
        self._result: list[JDSkillItem] | None = None

    @property
    def succeeded(self) -> bool:
        return self._result is not None

    def __call__(self, lines: Sequence[JDLine]) -> list[JDSkillItem]:
        if self._result is None:
            self._result = list(self._inner(lines) or [])
        return self._result


def _default_jd_extractor(lines: Sequence[JDLine]) -> list[JDSkillItem]:
    # Tra lúc gọi (không bắt tên lúc import) để test thay được hàm của skill_extractor.
    from career_rag.extraction import skill_extractor

    return skill_extractor.extract_jd_skills(lines)


def run_analysis(
    cv_source: bytes | str,
    jd_text: str,
    position: str,
    taxonomy: SkillTaxonomy,
    related_skills: Mapping[str, Iterable[str]] | None = None,
    classifier: str = "llm",
    skill_extractor: JDSkillExtractor | None = None,
) -> AnalysisOutcome:
    """Phân tích CV–JD; ưu tiên bộ phân loại `classifier`, lỗi mô hình thì lui về bộ luật.

    - Không truyền `skill_extractor` (chạy thật): cần khóa API vì bước trích JD gọi mô hình;
      thiếu khóa thì báo MissingAPIKeyError kèm lời giải thích, trước khi đọc CV hay gọi gì.
    - Lỗi người dùng (UserFacingError: CV/JD trống, PDF ảnh, ...) luôn được báo lên nguyên vẹn.
    - Lỗi khác xảy ra SAU khi đã trích xong JD (tức ở bước phân loại minh chứng bằng mô hình)
      thì chạy lại bằng "rules" với kết quả trích JD cũ (không gọi mô hình thêm lần nào).
    - Lỗi ở bước trích JD thì báo lên: không có đường lui rule-based cho bước này.
    """
    if classifier not in pipeline.CLASSIFIERS:
        raise ValueError(f"classifier '{classifier}' không hợp lệ; chỉ nhận {list(pipeline.CLASSIFIERS)}")
    if skill_extractor is None:
        try:
            errors.check_api_key()
        except errors.MissingAPIKeyError as exc:
            raise errors.MissingAPIKeyError(f"{exc} {JD_NEEDS_MODEL_NOTE}") from exc
        key_available = True
    else:
        key_available = has_llm_key()

    extractor = _OnceExtractor(skill_extractor or _default_jd_extractor)
    chosen = classifier
    reason = ""
    if chosen == "llm" and not key_available:
        chosen, reason = "rules", NO_KEY_FALLBACK_NOTE

    related = related_skills if related_skills is not None else load_app_related_skills(taxonomy)

    def run(kind: str) -> pipeline.AnalysisResult:
        return pipeline.analyze(
            cv_source, jd_text, position, classifier=kind, taxonomy=taxonomy,
            related_skills=related, skill_extractor=extractor,
        )

    try:
        result = run(chosen)
    except errors.UserFacingError:
        raise
    except Exception as exc:  # lỗi gọi mô hình: hết hạn mức, mạng, đầu ra sai schema...
        if chosen != "llm" or not extractor.succeeded:
            raise
        reason = LLM_FAILED_FALLBACK_NOTE.format(kind=type(exc).__name__)
        result = run("rules")
    return AnalysisOutcome(result=result, requested_classifier=classifier, fallback_reason=reason)


# ---------------------------------------------------------------- JD mẫu (tập phát triển)

@dataclass(frozen=True)
class SampleJD:
    """Một JD mẫu của tập phát triển; `label` để hiển thị trong ô chọn."""

    path: Path
    number: int
    label: str


def _split_jd_file(text: str) -> tuple[dict[str, str], str]:
    """Tách phần siêu dữ liệu (trước dòng '---') và nguyên văn JD; không có '---' thì cả file là JD."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.strip() == JD_HEADER_SEPARATOR:
            metadata: dict[str, str] = {}
            for header_line in lines[:index]:
                key, colon, value = header_line.partition(":")
                if colon and key.strip():
                    metadata[key.strip()] = value.strip()
            return metadata, "\n".join(lines[index + 1:]).strip()
    return {}, text.strip()


def list_sample_jds(position: str, jd_dir: Path | None = None) -> list[SampleJD]:
    """JD mẫu của vị trí `position` thuộc tập phát triển; thư mục trống hoặc chưa có thì rỗng.

    Chỉ nhận file tên `<vị trí>_<2 chữ số>.txt` có số thứ tự trong config.DEV_JD_NUMBERS. File
    khác (kể cả JD tập đánh giá 01–10) bị bỏ qua chỉ dựa vào tên, không mở để đọc.
    """
    directory = Path(jd_dir) if jd_dir is not None else config.RAW_JD_DIR
    if not position or not directory.is_dir():
        return []
    pattern = re.compile(rf"^{re.escape(position)}_(\d{{2}})\.txt$")
    samples = []
    for path in sorted(directory.iterdir()):
        match = pattern.match(path.name)
        if not match or not path.is_file():
            continue
        number = int(match.group(1))
        if number not in config.DEV_JD_NUMBERS:
            continue
        metadata, _ = _split_jd_file(path.read_text(encoding="utf-8"))
        title = metadata.get("title") or path.stem
        samples.append(SampleJD(path=path, number=number, label=f"{title} ({path.stem})"))
    return samples


def read_sample_jd(sample: SampleJD) -> str:
    """Nguyên văn JD (bỏ phần siêu dữ liệu). Từ chối file ngoài tập phát triển."""
    if sample.number not in config.DEV_JD_NUMBERS:
        raise ValueError(f"JD số {sample.number:02d} không thuộc tập phát triển")
    _, body = _split_jd_file(sample.path.read_text(encoding="utf-8"))
    return body
