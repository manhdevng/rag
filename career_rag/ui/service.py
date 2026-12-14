"""Các bước giao diện cần nhưng không thuộc riêng nhóm nào: nạp tài nguyên, phân tích có đường lui.

- Nạp danh mục kỹ năng, bảng kỹ năng gần, kho học liệu; lỗi đổi thành UserFacingError tiếng Việt
  (không lộ đường dẫn máy chủ). app.py bọc các hàm nạp bằng st.cache_resource.
- run_analysis(): gọi pipeline.analyze với bộ phân loại minh chứng "llm"; thiếu khóa hoặc lần gọi
  mô hình ở bước phân loại minh chứng lỗi (ví dụ hết hạn mức) thì tự chuyển sang "rules" và ghi
  rõ lý do. Bước trích yêu cầu JD cũng có đường lui: thiếu khóa hoặc lời gọi mô hình ở bước đó
  lỗi thì trích bằng bộ luật (extraction/jd_rules.py) và phân loại minh chứng bằng bộ luật.
- Vị trí: resolve_position() đổi lựa chọn trên giao diện ("Tự nhận diện", mã vị trí trong danh
  mục, "Vị trí khác…") thành PositionDetection; analyze_for_position() chạy phân tích theo đó.
- JD mẫu: chỉ liệt kê và đọc JD của tập phát triển (config.DEV_JD_NUMBERS); file JD tập đánh giá
  bị bỏ qua theo tên, không bao giờ được mở.

Không import streamlit; không giữ trạng thái người dùng (CV chỉ đi qua tham số).
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from career_rag import config, errors, pipeline
from career_rag.extraction import jd_rules
from career_rag.extraction.jd_requirements import JDSkillExtractor
from career_rag.extraction.position_detect import (
    METHOD_USER,
    PositionDetection,
    PositionDraft,
    detect_position,
)
from career_rag.extraction.skill_extractor import JDLine, JDSkillItem
from career_rag.matching.normalizer import SkillTaxonomy, TaxonomyError
from career_rag.ui.display import (
    JD_RULES_FAILED_NOTE,
    JD_RULES_NO_KEY_NOTE,
    LLM_FAILED_FALLBACK_NOTE,
    NO_KEY_FALLBACK_NOTE,
    POSITION_AUTO,
    POSITION_OTHER,
)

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


WEB_SEARCH_ENABLED_NOTE = (
    "Với kỹ năng kho chưa có học liệu, ứng dụng tìm thêm trên web; các kết quả này ghi rõ là "
    "\"nguồn tìm kiếm web, chưa qua duyệt\"."
)


def web_searcher() -> tuple[Any, str]:
    """Hàm tìm kiếm web theo cấu hình .env cho lộ trình học, kèm ghi chú hiển thị.

    Tắt (WEB_SEARCH_PROVIDER=none hoặc thiếu khóa) thì (None, ""). Cấu hình sai thì (None, lý do):
    lộ trình vẫn chạy như khi tắt. Không bao giờ trả hay hiện khóa.
    """
    from career_rag.rag import web_search

    try:
        searcher = web_search.configured_searcher()
    except errors.WebSearchError as exc:
        return None, str(exc)
    return searcher, (WEB_SEARCH_ENABLED_NOTE if searcher is not None else "")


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
    người dùng để họ biết đang dùng bộ nào. `jd_extraction` là cách đã trích yêu cầu JD:
    "llm" (mô hình) hoặc "rules" (bộ luật, jd_rules.py).
    """

    result: pipeline.AnalysisResult
    requested_classifier: str
    fallback_reason: str = ""
    detection: PositionDetection | None = None
    jd_extraction: str = jd_rules.METHOD_LLM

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
    custom_position: bool = False,
) -> AnalysisOutcome:
    """Phân tích CV–JD; ưu tiên bộ phân loại `classifier`, lỗi mô hình thì lui về bộ luật.

    `custom_position=True`: `position` là tên một vị trí không có trong danh mục (xem
    pipeline.analyze). Mặc định False: hành vi như trước.

    - Không truyền `skill_extractor` (chạy thật) mà thiếu khóa API: trích JD bằng bộ luật
      (jd_rules.make_rule_extractor) và phân loại minh chứng bằng bộ luật, không gọi mô hình.
    - Lỗi người dùng (UserFacingError: CV/JD trống, PDF ảnh, ...) luôn được báo lên nguyên vẹn.
    - Lỗi khác xảy ra SAU khi đã trích xong JD (tức ở bước phân loại minh chứng bằng mô hình)
      thì chạy lại bằng "rules" với kết quả trích JD cũ (không gọi mô hình thêm lần nào).
    - Lỗi ở bước trích JD bằng mô hình (hết hạn mức, mạng, sai schema) thì chạy lại từ đầu bằng
      bộ luật cho cả hai bước; lời gọi mô hình hỏng không được thử lại.
    """
    if classifier not in pipeline.CLASSIFIERS:
        raise ValueError(f"classifier '{classifier}' không hợp lệ; chỉ nhận {list(pipeline.CLASSIFIERS)}")
    key_available = has_llm_key()
    rule_extractor = jd_rules.make_rule_extractor(taxonomy, position, custom_position)
    jd_method = jd_rules.METHOD_LLM
    chosen = classifier
    reason = ""
    if skill_extractor is None and not key_available:
        extractor = _OnceExtractor(rule_extractor)
        jd_method, chosen, reason = jd_rules.METHOD_RULES, "rules", JD_RULES_NO_KEY_NOTE
    else:
        extractor = _OnceExtractor(skill_extractor or _default_jd_extractor)
    if chosen == "llm" and not key_available:
        chosen, reason = "rules", NO_KEY_FALLBACK_NOTE

    related = related_skills if related_skills is not None else load_app_related_skills(taxonomy)

    def run(kind: str, jd_extractor: JDSkillExtractor) -> pipeline.AnalysisResult:
        return pipeline.analyze(
            cv_source, jd_text, position, classifier=kind, taxonomy=taxonomy,
            related_skills=related, skill_extractor=jd_extractor, custom_position=custom_position,
        )

    try:
        result = run(chosen, extractor)
    except errors.UserFacingError:
        raise
    except Exception as exc:  # lỗi gọi mô hình: hết hạn mức, mạng, đầu ra sai schema...
        if extractor.succeeded:
            if chosen != "llm":
                raise
            # Lỗi ở bước phân loại minh chứng: giữ kết quả trích JD, chỉ đổi bộ phân loại.
            reason = LLM_FAILED_FALLBACK_NOTE.format(kind=type(exc).__name__)
            result = run("rules", extractor)
        else:
            if jd_method == jd_rules.METHOD_RULES:
                raise  # bộ luật không gọi mạng; lỗi ở đây là lỗi code, không che đi
            # Lỗi ở bước trích JD bằng mô hình: trích lại bằng luật, phân loại bằng luật.
            jd_method = jd_rules.METHOD_RULES
            reason = JD_RULES_FAILED_NOTE.format(kind=type(exc).__name__)
            result = run("rules", rule_extractor)
    return AnalysisOutcome(
        result=result, requested_classifier=classifier, fallback_reason=reason,
        jd_extraction=jd_method,
    )


# ---------------------------------------------------------------- vị trí

def resolve_position(
    choice: str,
    jd_text: str,
    taxonomy: SkillTaxonomy,
    custom_title: str = "",
    title_hint: str = "",
    classify: Callable[[str], PositionDraft] | None = None,
) -> PositionDetection:
    """Đổi lựa chọn vị trí trên giao diện thành PositionDetection.

    - POSITION_AUTO: nhận diện từ JD (position_detect.detect_position; `title_hint` là tiêu đề
      lấy từ link nếu có; `classify` để test thay mô hình).
    - POSITION_OTHER: vị trí khác, tên lấy từ `custom_title` (bắt buộc).
    - Mã vị trí trong danh mục: dùng nguyên mã. Mã lạ báo UnsupportedPositionError.
    """
    if choice == POSITION_AUTO:
        return detect_position(jd_text, taxonomy, title_hint=title_hint, classify=classify)
    if choice == POSITION_OTHER:
        title = " ".join((custom_title or "").split())
        if not title:
            raise errors.UnsupportedPositionError(errors.MISSING_CUSTOM_POSITION_MESSAGE)
        return PositionDetection(code=None, title=title, method=METHOD_USER)
    if choice not in taxonomy.positions:
        known = ", ".join(sorted(taxonomy.positions)) or "(chưa có vị trí nào)"
        raise errors.UnsupportedPositionError(
            errors.UNSUPPORTED_POSITION_MESSAGE.format(position=choice, known=known)
        )
    return PositionDetection(code=choice, title=choice, method=METHOD_USER)


def analyze_for_position(
    cv_source: bytes | str,
    jd_text: str,
    detection: PositionDetection,
    taxonomy: SkillTaxonomy,
    related_skills: Mapping[str, Iterable[str]] | None = None,
    classifier: str = "llm",
    skill_extractor: JDSkillExtractor | None = None,
) -> AnalysisOutcome:
    """run_analysis theo vị trí đã xác định; kết quả kèm `detection` để giao diện hiển thị.

    Vị trí trong danh mục đi đúng đường cũ (custom_position=False), không đổi kết quả.
    """
    outcome = run_analysis(
        cv_source, jd_text, detection.position, taxonomy, related_skills=related_skills,
        classifier=classifier, skill_extractor=skill_extractor,
        custom_position=not detection.is_catalog,
    )
    return replace(outcome, detection=detection)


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
