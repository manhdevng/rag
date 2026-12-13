"""Điều phối luồng phân tích CV–JD cho giao diện: đọc CV → trích yêu cầu JD → minh chứng → khoảng cách.

`analyze()` chỉ làm phần phân tích. Các bước sinh nội dung (lộ trình học, gợi ý sửa CV, phỏng
vấn mô phỏng) KHÔNG nằm ở đây: giao diện gọi riêng career_rag.generation.* khi người dùng
yêu cầu, truyền `AnalysisResult.gap_report` (và `cv_text`) vào. Như vậy người dùng chỉ tốn
lượt gọi mô hình cho bước họ cần. Trước khi gọi các bước đó, giao diện gọi
`ensure_generation_ready()` để có thông báo lỗi tiếng Việt thay vì lỗi kỹ thuật.

Không ghi CV ra đĩa: PDF nhận dạng bytes, đọc trong bộ nhớ (cv_extractor nhận bytes). Lần
gọi mô hình có văn bản CV (phân loại minh chứng bằng LLM) được đánh dấu `personal=True` nên
với cấu hình mặc định của app (config.LLM_DISK_CACHE_PERSONAL tắt) chỉ cache trong bộ nhớ
tiến trình. Trích kỹ năng JD không chứa dữ liệu cá nhân nên vẫn cache đĩa (1 lần gọi/JD).

Lỗi người dùng gây ra hoặc sửa được đều là career_rag.errors.UserFacingError (tiếng Việt).

JD có ít yêu cầu kỹ năng (ít hơn config.JD_MIN_SKILLS_WARNING kỹ năng đi vào bảng khoảng cách,
ví dụ JD toàn kỹ năng mềm) thì `AnalysisResult.warnings` có thêm FEW_SKILLS_WARNING (hoặc
NO_SCORED_SKILLS_WARNING khi không có kỹ năng nào), áp dụng cho mọi vị trí. Cảnh báo chỉ thêm ở
đây, không đổi JDRequirements, nên số đo trích xuất (chỉ số 1) không bị ảnh hưởng.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from career_rag import config, errors, llm
from career_rag.extraction.cv_extractor import extract_pages_from_pdf
from career_rag.extraction.jd_requirements import JDRequirements, JDSkillExtractor, extract_requirements
from career_rag.matching.cv_sections import normalize_text
from career_rag.matching.gap import GapReport, build_gap_report
from career_rag.matching.normalizer import SkillTaxonomy, load_taxonomy
from career_rag.matching.schema import EvidenceClassifier, SkillEvidence

CLASSIFIERS: tuple[str, ...] = ("llm", "rules")

PAGE_LOW_TEXT_WARNING = (
    "Trang {pages} của CV gần như không có chữ (có thể là ảnh); nội dung trên trang đó "
    "không được phân tích."
)
# JD có ít yêu cầu kỹ năng cụ thể (ngưỡng config.JD_MIN_SKILLS_WARNING), ví dụ JD chỉ nêu kỹ năng
# mềm chung chung. Cảnh báo này không đổi kết quả trích JD (chỉ số 1 đo trên jd_requirements).
FEW_SKILLS_WARNING = (
    "JD này chỉ có {count} yêu cầu kỹ năng cụ thể được tính vào mức phù hợp (ít hơn {threshold}), "
    "ví dụ vì JD chủ yếu nêu kỹ năng mềm hoặc yêu cầu chung chung. Mức phù hợp chỉ dựa trên vài "
    "kỹ năng nên kém tin cậy; nếu có thể, hãy dán JD đầy đủ hơn (gồm phần yêu cầu kỹ năng, công cụ)."
)
NO_SCORED_SKILLS_WARNING = (
    "Không tách được yêu cầu kỹ năng cụ thể nào từ JD này để tính mức phù hợp, ví dụ vì JD chỉ "
    "nêu kỹ năng mềm hoặc yêu cầu chung chung. Hãy dán JD đầy đủ hơn (gồm phần yêu cầu kỹ năng, "
    "công cụ)."
)


def few_skills_warning(n_requirements: int, threshold: int | None = None) -> str:
    """Cảnh báo khi JD có ít hơn `threshold` yêu cầu kỹ năng; rỗng nếu đủ.

    `threshold` mặc định là config.JD_MIN_SKILLS_WARNING (đọc lúc gọi để test đổi được).
    """
    limit = config.JD_MIN_SKILLS_WARNING if threshold is None else threshold
    if n_requirements >= limit:
        return ""
    if n_requirements == 0:
        return NO_SCORED_SKILLS_WARNING
    return FEW_SKILLS_WARNING.format(count=n_requirements, threshold=limit)


@dataclass(frozen=True)
class CVDocument:
    """CV đã đọc: văn bản thuần, số trang (0 nếu CV được dán dạng văn bản) và cảnh báo."""

    text: str
    n_pages: int = 0
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class AnalysisResult:
    """Kết quả một lần phân tích CV với một JD.

    `gap_report` là đầu vào cho các bước sinh nội dung gọi riêng. `warnings` gom cảnh báo
    của cả CV và JD, hiển thị cho người dùng. `metadata` ghi cấu hình đã chạy.
    `custom_position` True khi vị trí không có trong danh mục: `position` là tên vị trí dạng
    văn bản, kết quả chưa được đánh giá định lượng (ADR 0001 mục 6).
    """

    position: str
    cv: CVDocument
    jd: JDRequirements
    evidences: tuple[SkillEvidence, ...]
    gap_report: GapReport
    classifier: str
    warnings: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)
    custom_position: bool = False

    @property
    def cv_text(self) -> str:
        return self.cv.text


def read_cv(cv_source: bytes | str | Path) -> CVDocument:
    """Đọc CV: bytes là nội dung PDF, Path là đường dẫn PDF, str là văn bản CV đã có sẵn.

    str luôn được hiểu là văn bản (ví dụ người dùng dán CV), không phải đường dẫn; muốn đọc
    file thì truyền Path. Báo InvalidPDFError nếu không mở được PDF, PDFNoTextError nếu PDF
    không có lớp chữ (CV ảnh/scan nằm ngoài phạm vi), EmptyCVError nếu văn bản rỗng.
    """
    if isinstance(cv_source, str):
        text = normalize_text(cv_source).strip()
        if not text:
            raise errors.EmptyCVError(errors.EMPTY_CV_MESSAGE)
        return CVDocument(text=text)
    if not isinstance(cv_source, (bytes, bytearray, Path)):
        raise TypeError(f"cv_source phải là bytes, str hoặc Path, nhận {type(cv_source).__name__}")
    if isinstance(cv_source, (bytes, bytearray)) and not cv_source:
        raise errors.EmptyCVError(errors.EMPTY_CV_MESSAGE)

    source = bytes(cv_source) if isinstance(cv_source, bytearray) else cv_source
    try:
        pages = extract_pages_from_pdf(source)
    except Exception as exc:  # PyMuPDF báo nhiều loại lỗi khác nhau tùy kiểu hỏng
        raise errors.InvalidPDFError(
            errors.INVALID_PDF_MESSAGE.format(detail=type(exc).__name__)
        ) from exc

    pages = [normalize_text(page).strip() for page in pages]
    sizes = [len("".join(page.split())) for page in pages]
    if sum(sizes) < config.CV_MIN_TEXT_CHARS:
        raise errors.PDFNoTextError(errors.PDF_NO_TEXT_MESSAGE)
    warnings: list[str] = []
    low = [str(number) for number, size in enumerate(sizes, start=1) if size < config.CV_MIN_PAGE_TEXT_CHARS]
    if low:
        warnings.append(PAGE_LOW_TEXT_WARNING.format(pages=", ".join(low)))
    text = "\n\n".join(page for page in pages if page)
    return CVDocument(text=text, n_pages=len(pages), warnings=tuple(warnings))


def make_classifier(
    kind: str,
    taxonomy: SkillTaxonomy,
    related_skills: Mapping[str, Iterable[str]],
) -> EvidenceClassifier:
    """Dựng bộ phân loại minh chứng theo tên: "llm" hoặc "rules" (rule-based, không gọi mạng)."""
    if kind == "rules":
        from career_rag.matching.evidence_rules import RuleBasedEvidenceClassifier

        return RuleBasedEvidenceClassifier(taxonomy=taxonomy, related_skills=related_skills)
    if kind == "llm":
        from career_rag.matching.evidence_llm import LLMEvidenceClassifier

        return LLMEvidenceClassifier(related_skills=related_skills)
    raise ValueError(f"classifier '{kind}' không hợp lệ; chỉ nhận {list(CLASSIFIERS)}")


def analyze(
    cv_source: bytes | str | Path,
    jd_text: str,
    position: str,
    classifier: str | EvidenceClassifier = "llm",
    taxonomy: SkillTaxonomy | None = None,
    related_skills: Mapping[str, Iterable[str]] | None = None,
    skill_extractor: JDSkillExtractor | None = None,
    custom_position: bool = False,
) -> AnalysisResult:
    """Chạy trọn phần phân tích: đọc CV, trích yêu cầu JD, phân loại minh chứng, bảng khoảng cách.

    - `classifier`: "llm" (mặc định), "rules", hoặc một đối tượng EvidenceClassifier (test).
    - `taxonomy`: mặc định nạp data/processed/skill_taxonomy.csv.
    - `related_skills`: bảng kỹ năng gần; mặc định đọc config.RELATED_SKILLS_PATH.
    - `skill_extractor`: hàm trích kỹ năng từ các dòng JD; mặc định gọi mô hình (1 lần/JD).

    - `custom_position`: True khi `position` là tên một vị trí không có trong danh mục (chế độ
      chung, xem jd_requirements.extract_requirements); mặc định False, hành vi như trước.

    Kiểm tra đầu vào rẻ (JD rỗng, vị trí, khóa API, CV) trước khi gọi mô hình lần nào.
    Không sinh lộ trình, gợi ý CV hay câu hỏi phỏng vấn (xem docstring module).
    """
    if not jd_text or not jd_text.strip():
        raise errors.EmptyJDError(errors.EMPTY_JD_MESSAGE)
    taxonomy = taxonomy if taxonomy is not None else load_taxonomy()
    position = (position or "").strip()
    if custom_position:
        if not position:
            raise errors.UnsupportedPositionError(errors.MISSING_CUSTOM_POSITION_MESSAGE)
    elif position not in taxonomy.positions:
        known = ", ".join(sorted(taxonomy.positions)) or "(chưa có vị trí nào)"
        raise errors.UnsupportedPositionError(
            errors.UNSUPPORTED_POSITION_MESSAGE.format(position=position, known=known)
        )
    if isinstance(classifier, str) and classifier not in CLASSIFIERS:
        raise ValueError(f"classifier '{classifier}' không hợp lệ; chỉ nhận {list(CLASSIFIERS)}")
    uses_llm = skill_extractor is None or classifier == "llm"
    if uses_llm:
        errors.check_api_key()

    cv = read_cv(cv_source)
    if related_skills is None:
        from career_rag.matching.related_skills import load_related_skills

        related_skills = load_related_skills(taxonomy=taxonomy)
    backend = (
        make_classifier(classifier, taxonomy, related_skills)
        if isinstance(classifier, str) else classifier
    )

    jd = extract_requirements(
        jd_text, position, taxonomy, extractor=skill_extractor, custom_position=custom_position
    )
    requirements = list(jd.requirements)
    evidences = backend.classify(cv.text, requirements) if requirements else []
    gap_report = build_gap_report(requirements, evidences)

    # JD có ít yêu cầu kỹ năng: cảnh báo mức phù hợp kém tin cậy. JD không có dòng nào để đọc
    # (không nhận ra mục yêu cầu/mô tả) đã có cảnh báo riêng của jd_requirements, không nhắc lại.
    jd_warnings = list(jd.warnings)
    few = few_skills_warning(len(requirements)) if (requirements or jd.lines) else ""
    if few:
        jd_warnings.append(few)

    metadata: dict[str, Any] = {"classifier": backend.name, "n_requirements": len(requirements)}
    if few:
        metadata["few_skills_warning"] = True
    if custom_position:
        metadata["custom_position"] = True
    if uses_llm:
        metadata.update(llm.model_metadata())
    return AnalysisResult(
        position=position,
        cv=cv,
        jd=jd,
        evidences=tuple(evidences),
        gap_report=gap_report,
        classifier=backend.name,
        warnings=cv.warnings + tuple(jd_warnings),
        metadata=metadata,
        custom_position=custom_position,
    )


def ensure_generation_ready(use_rag: bool = True, collection: Any = None) -> None:
    """Kiểm tra trước khi gọi một bước sinh nội dung (lộ trình, gợi ý CV, phỏng vấn).

    Luôn cần khóa API của mô hình. use_rag=True cần thêm khóa embedding và kho học liệu đã
    nạp, có tài liệu. Lỗi là UserFacingError có thông báo tiếng Việt.
    """
    errors.check_api_key()
    if use_rag:
        errors.check_embedding_key()
        errors.check_knowledge_base(collection)
