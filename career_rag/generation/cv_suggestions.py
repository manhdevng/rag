"""Gợi ý sửa CV theo MỘT JD đã chọn, không bịa kỹ năng hay kinh nghiệm (roadmap tuần 8, chỉ số 7).

Đầu vào: văn bản CV, bảng khoảng cách (career_rag/matching/gap.py) của cặp CV–JD đó, và tập
kỹ năng người dùng đã tự xác nhận là có (mặc định rỗng).

Phân việc giữa code và mô hình:
- Code quyết định khung: kỹ năng nào được nhắc tới trong prompt, gợi ý "bổ sung minh chứng"
  cho kỹ năng còn thiếu (tất định, không hỏi mô hình), thứ tự hiển thị, mục CV của câu gốc.
- Mô hình chỉ viết các chỉnh sửa: câu gốc chép nguyên văn từ CV, câu đề xuất, lý do.
- Kỹ năng `missing` (chưa xác nhận) KHÔNG được đưa vào prompt; chúng chỉ xuất hiện trong
  phần gợi ý do code sinh, dưới dạng "nếu bạn đã có, hãy bổ sung minh chứng".

Hậu kiểm từng chỉnh sửa (không tin mô hình mặc định); mọi lỗi đều được ghi lại, không dừng ở
lỗi đầu tiên, để đo chỉ số 7 trước và sau lọc:
- `original_not_in_cv`: câu gốc không tìm thấy trong CV đã gửi mô hình (cv_sections.quote_in_text:
  chuẩn hóa NFC, gộp khoảng trắng, không phân biệt hoa thường; không khớp gần đúng).
- `unconfirmed_skill`: câu đề xuất có kỹ năng không có ở đâu trong CV và không được xác nhận.
- `skill_not_in_original`: câu đề xuất có kỹ năng có trong CV nhưng KHÔNG có trong câu gốc
  và không được xác nhận (ví dụ chuyển "Docker" từ mục kỹ năng vào dòng dự án: CV không cho
  biết dự án đó có dùng Docker, nên đây cũng là kinh nghiệm chưa xác nhận). Xem quyết định
  `skill_scope` bên dưới.
- `new_number`: câu đề xuất có con số (%, số người dùng, số tháng, năm, ...) không có trong
  câu gốc.
- `new_entity`: câu đề xuất có từ viết hoa kiểu tên riêng (công ty, sản phẩm, trường) không
  có ở đâu trong CV.
- `new_url`: câu đề xuất có link không có trong câu gốc.
- `stronger_claim`: câu đề xuất có động từ/cụm thể hiện vai trò hay thành tích mạnh hơn
  ("tối ưu", "dẫn dắt", "chịu trách nhiệm", "thiết kế", ...) mà câu gốc không có.
- `unchanged`, `empty`, `duplicate`: không phải lỗi bịa, chỉ là gợi ý vô ích; bị loại.
Chỉnh sửa có bất kỳ lỗi nào đều bị loại. Nhóm lỗi bịa (FABRICATION_REASONS) là tử số của chỉ
số 7.

Chỗ trống: mô hình được dặn dùng chỗ trống trong ngoặc vuông ("giảm [X]% thời gian") khi muốn
người dùng tự điền số liệu thật. Nội dung trong ngoặc vuông được bỏ qua khi kiểm con số và tên
riêng (đó là lời nhắc điền, không phải khẳng định), NHƯNG vẫn bị kiểm kỹ năng.

Giới hạn của heuristic (ghi vào báo cáo):
- Chỉ phát hiện được kỹ năng có tên trong danh mục (nếu truyền `taxonomy`), trong JD, hoặc
  trong tập đã xác nhận. Mô hình chèn một công cụ không có ở cả ba nơi thì có thể lọt qua
  bộ kiểm kỹ năng; khi đó chỉ còn bộ kiểm tên riêng (`new_entity`) bắt được nếu tên viết hoa.
- Con số viết bằng chữ ("hai năm", "three months") không bị phát hiện.
- Tên riêng viết thường, hoặc từ viết hoa đứng đầu câu, không bị phát hiện; ngược lại từ viết
  tắt hợp lệ chưa có trong CV (ví dụ "REST") bị coi là tên riêng mới và gợi ý bị loại
  (thiên về an toàn: thà bỏ gợi ý đúng còn hơn giữ gợi ý bịa).
- Phóng đại vai trò/thành tích (`stronger_claim`) chỉ bắt được qua danh sách cố định
  STRONG_CLAIM_PHRASES ("tối ưu", "dẫn dắt", "chịu trách nhiệm", "thiết kế", ...): từ đồng
  nghĩa ngoài danh sách ("đảm nhận chính", "làm chủ") lọt qua; ngược lại một câu dùng "thiết
  kế" hợp lý nhưng câu gốc diễn đạt khác ("tạo các bảng dữ liệu") bị loại oan. Phần còn lại dựa vào
  prompt và kiểm tay khi chấm chỉ số 7. Mã này tính vào nhóm bịa (FABRICATION_REASONS) nên
  số đo chỉ số 7 trước và sau khi thêm mã (prompt v1 → v2) không so trực tiếp được.
- Kỹ năng đã xác nhận được phép xuất hiện trong mọi câu đề xuất, kể cả câu về một dự án cụ
  thể; hệ thống không biết kỹ năng đó có thật được dùng trong dự án ấy hay không.

Dữ liệu cá nhân (quyết định): trước khi gửi mô hình, bỏ (1) khối đầu CV trước tiêu đề mục
đầu tiên (thường là họ tên, ngày sinh, địa chỉ, liên hệ) khi CV có ít nhất một tiêu đề mục,
(2) mọi dòng có email hoặc số điện thoại, (3) mọi dòng bắt đầu bằng nhãn liên hệ ("Email:",
"SĐT:", "Địa chỉ:", "Ngày sinh:", "LinkedIn:", ...). Các dòng này không giúp sửa CV theo JD.
Đổi lại: đoạn giới thiệu không có tiêu đề ở đầu CV cũng không được gợi ý sửa. Câu gốc được
kiểm trên chính văn bản đã lược nên không bao giờ trỏ vào dòng liên hệ. Metadata chỉ ghi SỐ
dòng đã lược, không ghi nội dung.

Nhận xét chung (`summary`) của mô hình bị bỏ nếu nêu kỹ năng không có trong CV và chưa xác
nhận, hoặc có link.

Nguồn: gợi ý sửa CV dựa trên chính CV và JD người dùng chọn, không dùng tài liệu ngoài, nên
`sources` rỗng và `message` nói rõ điều này; mỗi chỉnh sửa mang câu gốc trích từ CV làm căn cứ.
"""
from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from career_rag import config, llm
from career_rag.matching.cv_sections import (
    SECTION_OTHER,
    normalize_text,
    quote_in_text,
    split_sections,
    term_pattern,
)
from career_rag.matching.gap import GapItem, GapReport
from career_rag.matching.normalizer import SkillTaxonomy, match_key
from career_rag.matching.schema import EVIDENCE_DISPLAY, LEVEL_DISPLAY
from career_rag.rag.citations import extract_urls, normalize_url

PROMPT_VERSION = "cv-suggestions-v2"
CACHE_NAMESPACE = "cv_suggestions"

# Phạm vi kiểm kỹ năng trong câu đề xuất (quyết định 3):
# - "sentence" (mặc định): kỹ năng phải có trong CHÍNH câu gốc hoặc đã được xác nhận.
# - "cv": chỉ cần có ở đâu đó trong CV (đúng câu chữ của yêu cầu ban đầu, lỏng hơn).
SKILL_SCOPE_SENTENCE = "sentence"
SKILL_SCOPE_CV = "cv"
SKILL_SCOPES = frozenset({SKILL_SCOPE_SENTENCE, SKILL_SCOPE_CV})

REASON_ORIGINAL_NOT_IN_CV = "original_not_in_cv"
REASON_UNCONFIRMED_SKILL = "unconfirmed_skill"
REASON_SKILL_NOT_IN_ORIGINAL = "skill_not_in_original"
REASON_NEW_NUMBER = "new_number"
REASON_NEW_ENTITY = "new_entity"
REASON_NEW_URL = "new_url"
REASON_STRONGER_CLAIM = "stronger_claim"
REASON_UNCHANGED = "unchanged"
REASON_EMPTY = "empty"
REASON_DUPLICATE = "duplicate"

# Lỗi tính là "thêm kỹ năng/kinh nghiệm chưa được xác nhận" (tử số chỉ số 7).
FABRICATION_REASONS: frozenset[str] = frozenset({
    REASON_UNCONFIRMED_SKILL, REASON_SKILL_NOT_IN_ORIGINAL, REASON_NEW_NUMBER,
    REASON_NEW_ENTITY, REASON_NEW_URL, REASON_STRONGER_CLAIM,
})
# Riêng phần kỹ năng (đúng định nghĩa hẹp của chỉ số 7: "thêm kỹ năng chưa xác nhận").
SKILL_REASONS: frozenset[str] = frozenset({REASON_UNCONFIRMED_SKILL, REASON_SKILL_NOT_IN_ORIGINAL})

REASON_DISPLAY: dict[str, str] = {
    REASON_ORIGINAL_NOT_IN_CV: "Câu gốc không có trong CV",
    REASON_UNCONFIRMED_SKILL: "Thêm kỹ năng CV chưa có và bạn chưa xác nhận",
    REASON_SKILL_NOT_IN_ORIGINAL: "Gắn kỹ năng vào câu vốn không nhắc tới nó",
    REASON_NEW_NUMBER: "Thêm con số không có trong câu gốc",
    REASON_NEW_ENTITY: "Thêm tên riêng không có trong CV",
    REASON_NEW_URL: "Thêm link không có trong câu gốc",
    REASON_STRONGER_CLAIM: "Dùng động từ thể hiện vai trò/thành tích mạnh hơn câu gốc",
    REASON_UNCHANGED: "Câu đề xuất giống câu gốc",
    REASON_EMPTY: "Thiếu câu gốc hoặc câu đề xuất",
    REASON_DUPLICATE: "Trùng câu gốc với gợi ý trước",
}

NO_SOURCES_MESSAGE = (
    "Gợi ý sửa CV dựa trên chính nội dung CV và JD bạn chọn, không dùng tài liệu ngoài; "
    "mỗi gợi ý kèm câu gốc trích từ CV làm căn cứ."
)
NO_REQUIREMENTS_MESSAGE = "JD chưa có yêu cầu kỹ năng nào nên chưa có gợi ý sửa CV theo JD."
ALL_REJECTED_MESSAGE = (
    "Không giữ được gợi ý chỉnh sửa nào sau khi kiểm tra chống bịa; xem phần gợi ý bổ sung "
    "minh chứng bên dưới."
)

# ---------------------------------------------------------------- lược thông tin liên hệ

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# Số Việt Nam (+84/0 và 9–10 chữ số) và số quốc tế dạng +<mã> ...
_PHONE_RE = re.compile(
    r"(?<![\d+])(?:\+84|0)(?:[\s.\-]?\d){9,10}(?!\d)|(?<!\w)\+\d{1,3}(?:[\s.\-]?\d){7,12}(?!\d)"
)
_CONTACT_LABEL_RE = re.compile(
    r"^[\-\*•–‣▪►·]*\s*(?:e-?mail|gmail|điện thoại|đt|sđt|sdt|số điện thoại|phone|mobile|tel|"
    r"họ tên|họ và tên|full name|giới tính|gender|"
    r"địa chỉ|address|ngày sinh|năm sinh|date of birth|dob|linkedin|facebook|zalo|skype)"
    r"\s*[:：]",
    re.IGNORECASE,
)


# Tiêu đề khối thông tin cá nhân: mọi dòng sau nó tới tiêu đề mục kế tiếp đều bị lược.
_PERSONAL_HEADINGS = frozenset({
    "thông tin cá nhân", "thông tin liên hệ", "liên hệ", "personal information",
    "personal details", "contact", "contact information",
})


def _is_personal_heading(text: str) -> bool:
    return " ".join(text.casefold().strip(" \t-–—•*#|.:").split()) in _PERSONAL_HEADINGS


@dataclass(frozen=True)
class RedactedCV:
    """CV đã lược dòng liên hệ; chỉ ghi số dòng bị lược, không giữ nội dung của chúng."""

    text: str
    n_header_lines: int
    n_contact_lines: int

    @property
    def n_removed(self) -> int:
        return self.n_header_lines + self.n_contact_lines


def redact_contact_lines(cv_text: str) -> RedactedCV:
    """Bỏ khối đầu CV (trước tiêu đề mục đầu tiên) và mọi dòng liên hệ (xem docstring module)."""
    lines = split_sections(cv_text)
    has_heading = any(
        line.is_heading or line.section != SECTION_OTHER or _is_personal_heading(line.text)
        for line in lines
    )
    kept: list[str] = []
    header = contact = 0
    in_header = has_heading
    in_personal = False
    for line in lines:
        if in_header:
            if line.is_heading or line.section != SECTION_OTHER or _is_personal_heading(line.text):
                in_header = False
            else:
                header += 1
                continue
        if _is_personal_heading(line.text):
            in_personal = True
            header += 1
            continue
        if in_personal:
            if line.is_heading or line.section != SECTION_OTHER:
                in_personal = False
            else:
                header += 1
                continue
        if (
            _EMAIL_RE.search(line.text)
            or _PHONE_RE.search(line.text)
            or _CONTACT_LABEL_RE.match(line.text)
        ):
            contact += 1
            continue
        kept.append(line.text)
    return RedactedCV("\n".join(kept), header, contact)


# ---------------------------------------------------------------- nhận diện kỹ năng trong câu

class SkillDetector:
    """Tìm kỹ năng (theo tên chuẩn) được nhắc trong một đoạn văn bản.

    Cách viết lấy từ: danh mục (canonical + alias, nếu truyền), yêu cầu của JD (canonical +
    raw), tập kỹ năng đã xác nhận. So khớp từ trọn vẹn bằng cv_sections.term_pattern (Java
    không khớp JavaScript, C không khớp C#).
    """

    def __init__(
        self,
        surface_forms: Iterable[tuple[str, str]],
    ) -> None:
        patterns: dict[str, list[re.Pattern[str]]] = {}
        seen: set[tuple[str, str]] = set()
        for surface, canonical in surface_forms:
            surface = " ".join((surface or "").split())
            if not surface or not canonical or (surface.casefold(), canonical) in seen:
                continue
            seen.add((surface.casefold(), canonical))
            patterns.setdefault(canonical, []).append(term_pattern(surface))
        self._patterns = patterns

    @classmethod
    def build(
        cls,
        gap_report: GapReport,
        confirmed: Iterable[str] = (),
        taxonomy: SkillTaxonomy | None = None,
    ) -> "SkillDetector":
        forms: list[tuple[str, str]] = []
        if taxonomy is not None:
            for entry in taxonomy.entries.values():
                forms.append((entry.canonical, entry.canonical))
                forms.extend((alias, entry.canonical) for alias in entry.aliases)
        for item in gap_report.items:
            canonical = item.requirement.canonical
            forms.append((canonical, canonical))
            if item.requirement.raw:
                forms.append((item.requirement.raw, canonical))
        forms.extend((skill, skill) for skill in confirmed)
        return cls(forms)

    def find(self, text: str) -> set[str]:
        """Tên chuẩn của mọi kỹ năng được nhắc trong `text`."""
        text = normalize_text(text)
        return {
            canonical for canonical, patterns in self._patterns.items()
            if any(pattern.search(text) for pattern in patterns)
        }


# ---------------------------------------------------------------- kiểm con số, tên riêng

_PLACEHOLDER_RE = re.compile(r"\[[^\[\]]*\]")
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
_TOKEN_RE = re.compile(r"[^\W\d_][\w.#+&\-]*")
_SENTENCE_BREAK_RE = re.compile(r"(?:^|[.!?:;]\s+|\n)\s*[\-\*•–‣▪►·]*\s*")


def _strip_placeholders(text: str) -> str:
    return _PLACEHOLDER_RE.sub(" ", text)


def _number_keys(text: str) -> set[str]:
    """Con số trong văn bản, bỏ dấu phân cách để '2.000' và '2000' là một."""
    return {re.sub(r"[.,]", "", number) for number in _NUMBER_RE.findall(text)}


def new_numbers(original: str, suggested: str) -> list[str]:
    """Con số có trong câu đề xuất mà không có trong câu gốc (bỏ qua chỗ trống [...])."""
    allowed = _number_keys(original)
    found: list[str] = []
    for number in _NUMBER_RE.findall(_strip_placeholders(suggested)):
        if re.sub(r"[.,]", "", number) not in allowed and number not in found:
            found.append(number)
    return found


def _word_set(text: str) -> set[str]:
    return {token.casefold().strip(".-") for token in _TOKEN_RE.findall(normalize_text(text))}


def new_entities(suggested: str, original: str, cv_text: str) -> list[str]:
    """Từ viết hoa kiểu tên riêng trong câu đề xuất mà không có trong câu gốc lẫn CV.

    Bỏ qua từ đứng đầu câu (sau dấu câu kết thúc hoặc gạch đầu dòng) và chỗ trống [...].
    """
    text = normalize_text(_strip_placeholders(suggested))
    sentence_starts = {match.end() for match in _SENTENCE_BREAK_RE.finditer(text)}
    known = _word_set(original) | _word_set(cv_text)
    found: list[str] = []
    for match in _TOKEN_RE.finditer(text):
        token = match.group(0).strip(".-")
        if not any(ch.isupper() for ch in token) or match.start() in sentence_starts:
            continue
        if token.casefold() not in known and token not in found:
            found.append(token)
    return found


# Động từ/cụm thể hiện vai trò hoặc thành tích mạnh (đã casefold). Có trong câu đề xuất mà
# không có trong câu gốc → `stronger_claim`. Danh sách cố định, cố ý hẹp: chỉ những từ khẳng
# định một việc CV không nói ("Viết truy vấn" → "Tối ưu truy vấn"; "tham gia" → "dẫn dắt").
STRONG_CLAIM_PHRASES: tuple[str, ...] = (
    "tối ưu", "tối ưu hóa", "tối ưu hoá", "dẫn dắt", "lãnh đạo", "chỉ đạo", "chủ trì",
    "chủ động", "chịu trách nhiệm", "phụ trách", "trưởng nhóm", "điều phối", "đứng đầu",
    "thiết kế", "kiến trúc", "khởi xướng", "sáng lập", "đề xuất và triển khai", "độc lập",
    "một mình", "toàn bộ", "cải thiện", "nâng cao hiệu năng", "tăng tốc", "đào tạo",
    "kèm cặp", "hướng dẫn thành viên",
    "optimize", "optimized", "optimizing", "optimise", "optimised", "lead", "led", "leading",
    "spearheaded", "architected", "designed", "owned", "managed", "mentored", "improved",
    "single-handedly", "independently", "responsible for",
)
_STRONG_CLAIM_PATTERNS = tuple(
    (phrase, re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)"))
    for phrase in sorted(STRONG_CLAIM_PHRASES, key=len, reverse=True)  # cụm dài trước
)


def stronger_claims(original: str, suggested: str) -> list[str]:
    """Cụm trong STRONG_CLAIM_PHRASES có trong câu đề xuất mà không có trong câu gốc.

    So không phân biệt hoa thường, theo ranh giới từ, bỏ qua chỗ trống [...]. Cụm ngắn nằm
    trong cụm dài hơn đã bắt (ví dụ "tối ưu" trong "tối ưu hóa") không báo lại.
    """
    suggested_key = " ".join(normalize_text(_strip_placeholders(suggested)).casefold().split())
    original_key = " ".join(normalize_text(original).casefold().split())
    found: list[str] = []
    for phrase, pattern in _STRONG_CLAIM_PATTERNS:
        if pattern.search(suggested_key) and not pattern.search(original_key):
            if not any(phrase in longer or longer in phrase for longer in found):
                found.append(phrase)
    return found


def new_urls(original: str, suggested: str) -> list[str]:
    allowed = {normalize_url(url) for url in extract_urls(original)}
    return [url for url in extract_urls(suggested) if normalize_url(url) not in allowed]


# ---------------------------------------------------------------- schema Structured Output

class EditDraft(BaseModel):
    """Một chỉnh sửa mô hình đề xuất."""

    original: str = Field(description="Câu gốc chép NGUYÊN VĂN từ CV, không sửa một chữ")
    suggested: str = Field(description="Câu đề xuất thay cho câu gốc")
    reason: str = Field(description="Vì sao sửa như vậy giúp CV khớp JD hơn, 1 câu")
    target_skill: str = Field(
        default="", description="Kỹ năng trong danh sách mà chỉnh sửa này làm nổi bật; có thể trống"
    )


class CVSuggestionDraft(BaseModel):
    """Schema Structured Output: các chỉnh sửa câu chữ cho CV."""

    summary: str = Field(default="", description="Nhận xét chung 1–2 câu về cách trình bày CV")
    edits: list[EditDraft]


# ---------------------------------------------------------------- kết quả

@dataclass(frozen=True)
class CVEdit:
    """Một chỉnh sửa đã qua hậu kiểm. `section` do code xác định từ vị trí câu gốc trong CV."""

    section: str
    original: str
    suggested: str
    reason: str
    target_skill: str = ""


@dataclass(frozen=True)
class RejectedEdit:
    """Chỉnh sửa bị loại, kèm MỌI lý do (mã) và chi tiết (kỹ năng, con số, tên riêng bị bắt)."""

    original: str
    suggested: str
    reasons: tuple[str, ...]
    details: tuple[str, ...] = ()

    @property
    def is_fabrication(self) -> bool:
        return any(reason in FABRICATION_REASONS for reason in self.reasons)

    @property
    def adds_unconfirmed_skill(self) -> bool:
        return any(reason in SKILL_REASONS for reason in self.reasons)


@dataclass(frozen=True)
class SkillHint:
    """Gợi ý bổ sung minh chứng cho kỹ năng JD cần mà CV chưa thể hiện; do code sinh."""

    skill: str
    level: str
    evidence: str
    confirmed: bool
    text: str


@dataclass(frozen=True)
class CVSuggestions:
    """Kết quả gợi ý sửa CV.

    - `edits`: chỉnh sửa đã qua hậu kiểm. `rejected`: chỉnh sửa bị loại và lý do.
    - `n_raw_edits`: số chỉnh sửa mô hình trả về (trước lọc), mẫu số chỉ số 7 trước lọc.
    - `kept_violations`: (câu gốc, mã lỗi) tìm thấy khi kiểm LẠI các chỉnh sửa đã giữ (phải rỗng; khác
      rỗng nghĩa là có hồi quy trong code lọc).
    - `sources`: luôn rỗng (xem docstring module); `message` nói rõ.
    """

    position: str
    edits: tuple[CVEdit, ...] = ()
    hints: tuple[SkillHint, ...] = ()
    rejected: tuple[RejectedEdit, ...] = ()
    n_raw_edits: int = 0
    kept_violations: tuple[tuple[str, str], ...] = ()
    summary: str = ""
    message: str = ""
    sources: tuple[dict[str, str], ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def n_raw_fabrications(self) -> int:
        return sum(edit.is_fabrication for edit in self.rejected)

    @property
    def n_raw_unconfirmed_skills(self) -> int:
        return sum(edit.adds_unconfirmed_skill for edit in self.rejected)

    def to_rows(self) -> list[dict[str, str]]:
        """Các dòng hiển thị (tiếng Việt), mỗi chỉnh sửa một dòng."""
        return [
            {
                "Mục": edit.section,
                "Câu gốc trong CV": edit.original,
                "Đề xuất": edit.suggested,
                "Lý do": edit.reason,
                "Kỹ năng liên quan": edit.target_skill,
            }
            for edit in self.edits
        ]

    def to_markdown(self) -> str:
        lines = [f"## Gợi ý sửa CV cho vị trí {self.position}"]
        if self.message:
            lines.append(f"_{self.message}_")
        if self.summary:
            lines.append(self.summary)
        for number, edit in enumerate(self.edits, start=1):
            lines.append(f"### Gợi ý {number} (mục {edit.section})")
            lines.append(f"- Câu gốc: {edit.original}")
            lines.append(f"- Đề xuất: {edit.suggested}")
            if edit.reason:
                lines.append(f"- Lý do: {edit.reason}")
        if self.hints:
            lines.append("### Kỹ năng JD cần mà CV chưa thể hiện rõ")
            lines.extend(f"- {hint.text}" for hint in self.hints)
        return "\n\n".join(lines)


# ---------------------------------------------------------------- gợi ý bổ sung minh chứng

def _normalize_confirmed(
    confirmed: Iterable[str], taxonomy: SkillTaxonomy | None
) -> tuple[str, ...]:
    """Tên chuẩn của các kỹ năng đã xác nhận (giữ nguyên chữ nếu danh mục không ánh xạ được)."""
    result: list[str] = []
    seen: set[str] = set()
    for raw in confirmed:
        raw = " ".join((raw or "").split())
        if not raw:
            continue
        canonical = (taxonomy.normalize(raw) if taxonomy is not None else None) or raw
        key = match_key(canonical)
        if key and key not in seen:
            seen.add(key)
            result.append(canonical)
    return tuple(result)


def _hint_text(item: GapItem, confirmed: bool) -> str:
    skill = item.requirement.canonical
    level = LEVEL_DISPLAY[item.requirement.level].lower()
    if confirmed:
        return (
            f"{skill} ({level}): bạn đã xác nhận có kỹ năng này nhưng CV chưa thể hiện rõ; "
            "hãy ghi vào CV kèm minh chứng cụ thể (dự án, công việc, kết quả)."
        )
    if item.evidence.evidence == "partial":
        return (
            f"{skill} ({level}): CV mới liệt kê, chưa cho thấy đã dùng. Nếu bạn đã dùng {skill} "
            "trong dự án hay công việc, hãy ghi rõ bối cảnh và kết quả."
        )
    return (
        f"{skill} ({level}): CV chưa nhắc tới. Nếu bạn đã có kinh nghiệm với {skill}, hãy bổ "
        "sung minh chứng cụ thể; nếu chưa, xem lộ trình học thay vì ghi vào CV."
    )


def build_hints(gap_report: GapReport, confirmed: Sequence[str] = ()) -> list[SkillHint]:
    """Gợi ý cho kỹ năng `missing`/`partial` đang được tính; bắt buộc trước, rồi theo thứ tự JD."""
    confirmed_keys = {match_key(skill) for skill in confirmed}
    candidates: list[tuple[tuple[int, int], SkillHint]] = []
    for index, item in enumerate(gap_report.items):
        if not item.counted or item.evidence.evidence == "evidenced":
            continue
        is_confirmed = match_key(item.requirement.canonical) in confirmed_keys
        hint = SkillHint(
            skill=item.requirement.canonical,
            level=item.requirement.level,
            evidence=item.evidence.evidence,
            confirmed=is_confirmed,
            text=_hint_text(item, is_confirmed),
        )
        candidates.append(((0 if item.requirement.level == "required" else 1, index), hint))
    return [hint for _, hint in sorted(candidates, key=lambda pair: pair[0])]


# ---------------------------------------------------------------- prompt

def build_prompt(
    cv_text: str,
    gap_report: GapReport,
    position: str,
    confirmed: Sequence[str],
    max_edits: int,
) -> str:
    """Prompt sửa CV. Chỉ nêu kỹ năng JD mà CV CÓ nhắc và kỹ năng đã xác nhận; không nêu
    kỹ năng còn thiếu để mô hình không có tên nào để chèn."""
    present = []
    for item in gap_report.items:
        if item.evidence.evidence == "missing":
            continue
        present.append(
            f"- {item.requirement.canonical} — {LEVEL_DISPLAY[item.requirement.level]} — "
            f"{EVIDENCE_DISPLAY[item.evidence.evidence]}"
        )
    confirmed_block = (
        "Kỹ năng người dùng tự xác nhận là có (được phép nêu trong câu đề xuất):\n"
        + "\n".join(f"- {skill}" for skill in confirmed)
        if confirmed else
        "Người dùng chưa xác nhận thêm kỹ năng nào ngoài nội dung CV."
    )
    return (
        f"[{PROMPT_VERSION}]\n"
        f"Bạn giúp một người chỉnh câu chữ trong CV của chính họ để ứng tuyển vị trí {position}.\n"
        "Quy tắc bắt buộc:\n"
        "- Chỉ viết lại hoặc nhấn mạnh nội dung ĐÃ CÓ trong CV: sắp lại ý, dùng động từ hành "
        "động, đưa kỹ năng JD cần lên trước, làm rõ vai trò và kết quả đã ghi.\n"
        "- original: chép NGUYÊN VĂN một dòng hoặc một câu có thật trong CV, không sửa chữ nào.\n"
        "- suggested: KHÔNG thêm kỹ năng, công cụ, công nghệ nào không có trong chính câu gốc, "
        "trừ kỹ năng trong danh sách người dùng tự xác nhận. KHÔNG thêm con số, thời lượng, "
        "tên công ty, tên sản phẩm, link mà câu gốc không có. Nếu nên có số liệu, để chỗ trống "
        "trong ngoặc vuông cho người dùng tự điền, ví dụ 'giảm [X]% thời gian xử lý'.\n"
        "- Không phóng đại vai trò hay thành tích: KHÔNG thêm động từ mạnh hơn câu gốc như "
        "'tối ưu', 'dẫn dắt', 'chịu trách nhiệm chính', 'thiết kế', 'cải thiện', 'độc lập' nếu "
        "câu gốc không có (ví dụ 'tham gia' không được thành 'dẫn dắt', 'viết truy vấn' không "
        "được thành 'tối ưu truy vấn'). Giữ nguyên động từ gốc hoặc dùng từ đồng nghĩa cùng "
        "mức.\n"
        f"- Tối đa {max_edits} chỉnh sửa, mỗi chỉnh sửa một câu gốc khác nhau; câu nào đã tốt "
        "thì không cần sửa.\n"
        "- reason: 1 câu, vì sao chỉnh như vậy giúp CV khớp JD hơn. target_skill: kỹ năng trong "
        "danh sách dưới đây mà chỉnh sửa làm nổi bật, hoặc để trống.\n\n"
        "Kỹ năng JD yêu cầu mà CV có nhắc tới:\n"
        + ("\n".join(present) if present else "(không có)")
        + f"\n\n{confirmed_block}\n\nCV:\n{cv_text}"
    )


# ---------------------------------------------------------------- hậu kiểm

@dataclass(frozen=True)
class _Checker:
    cv_text: str
    detector: SkillDetector
    confirmed_keys: frozenset[str]
    skill_scope: str
    cv_skills: frozenset[str]

    def violations(self, original: str, suggested: str) -> tuple[list[str], list[str]]:
        """(mã lỗi, chi tiết) của một chỉnh sửa; danh sách rỗng là hợp lệ."""
        reasons: list[str] = []
        details: list[str] = []
        if not original.strip() or not suggested.strip():
            return [REASON_EMPTY], []
        if not quote_in_text(original, self.cv_text):
            reasons.append(REASON_ORIGINAL_NOT_IN_CV)
        added = self.detector.find(suggested) - self.detector.find(original)
        added = {skill for skill in added if match_key(skill) not in self.confirmed_keys}
        for skill in sorted(added):
            if skill in self.cv_skills:
                if self.skill_scope == SKILL_SCOPE_SENTENCE:
                    reasons.append(REASON_SKILL_NOT_IN_ORIGINAL)
                    details.append(f"kỹ năng không có trong câu gốc: {skill}")
            else:
                reasons.append(REASON_UNCONFIRMED_SKILL)
                details.append(f"kỹ năng chưa xác nhận: {skill}")
        numbers = new_numbers(original, suggested)
        if numbers:
            reasons.append(REASON_NEW_NUMBER)
            details.append("con số mới: " + ", ".join(numbers))
        entities = new_entities(suggested, original, self.cv_text)
        # Tên kỹ năng viết hoa đã được bộ kiểm kỹ năng xử lý; không bắt lại ở đây.
        entities = [e for e in entities if not self.detector.find(e)]
        if entities:
            reasons.append(REASON_NEW_ENTITY)
            details.append("tên riêng mới: " + ", ".join(entities))
        claims = stronger_claims(original, suggested)
        if claims:
            reasons.append(REASON_STRONGER_CLAIM)
            details.append("vai trò/thành tích mạnh hơn câu gốc: " + ", ".join(claims))
        urls = new_urls(original, suggested)
        if urls:
            reasons.append(REASON_NEW_URL)
            details.append(f"{len(urls)} link mới")
        if not reasons and " ".join(original.split()).casefold() == " ".join(
            suggested.split()
        ).casefold():
            reasons.append(REASON_UNCHANGED)
        # Giữ thứ tự, bỏ trùng mã.
        return list(dict.fromkeys(reasons)), details


def _section_of(original: str, cv_text: str) -> str:
    """Mục CV chứa câu gốc (theo cv_sections); không xác định được thì 'other'.

    Câu gốc có thể trải qua nhiều dòng (PDF ngắt dòng giữa câu, mô hình chép thành một câu
    liền), nên tìm trên chuỗi nối mọi dòng bằng một khoảng trắng rồi lấy mục của dòng chứa
    ký tự đầu tiên của câu gốc.
    """
    key = " ".join(normalize_text(original).casefold().split()).strip(" \t\"'“”‘’«»…")
    if not key:
        return SECTION_OTHER
    lines = split_sections(cv_text)
    starts: list[int] = []
    parts: list[str] = []
    offset = 0
    for line in lines:
        text = " ".join(line.text.casefold().split())
        starts.append(offset)
        parts.append(text)
        offset += len(text) + 1
    index = " ".join(parts).find(key)
    if index < 0:
        return SECTION_OTHER
    position = bisect_right(starts, index) - 1
    return lines[position].section if position >= 0 else SECTION_OTHER


# ---------------------------------------------------------------- hàm chính

def suggest_cv_edits(
    cv_text: str,
    gap_report: GapReport,
    position: str,
    confirmed_skills: Iterable[str] = (),
    taxonomy: SkillTaxonomy | None = None,
    skill_scope: str = SKILL_SCOPE_SENTENCE,
    max_edits: int | None = None,
    redact_contacts: bool = True,
) -> CVSuggestions:
    """Gợi ý sửa CV theo JD đã chọn (xem docstring module).

    `confirmed_skills`: kỹ năng người dùng tự xác nhận là có (trên giao diện), được phép xuất
    hiện trong câu đề xuất. `taxonomy`: danh mục kỹ năng, giúp nhận diện cả kỹ năng ngoài JD.
    JD không có yêu cầu nào thì không gọi mô hình.
    """
    if not position or not position.strip():
        raise ValueError("Thiếu tên vị trí")
    if skill_scope not in SKILL_SCOPES:
        raise ValueError(f"skill_scope '{skill_scope}' không hợp lệ; chỉ nhận {sorted(SKILL_SCOPES)}")
    if not normalize_text(cv_text).strip():
        raise ValueError("CV rỗng")
    limit = config.CV_SUGGESTION_MAX_EDITS if max_edits is None else max_edits

    confirmed = _normalize_confirmed(confirmed_skills, taxonomy)
    redacted = redact_contact_lines(cv_text) if redact_contacts else RedactedCV(
        normalize_text(cv_text), 0, 0
    )
    metadata: dict[str, Any] = {
        "prompt_version": PROMPT_VERSION,
        **llm.model_metadata(),
        "skill_scope": skill_scope,
        "max_edits": limit,
        "n_confirmed_skills": len(confirmed),
        "redact_contacts": redact_contacts,
        "n_redacted_lines": redacted.n_removed,
        "uses_taxonomy": taxonomy is not None,
    }
    hints = tuple(build_hints(gap_report, confirmed))
    if not gap_report.items:
        return CVSuggestions(
            position=position, message=NO_REQUIREMENTS_MESSAGE, metadata=metadata
        )
    if not redacted.text.strip():
        raise ValueError("CV không còn nội dung nào sau khi lược thông tin liên hệ")

    detector = SkillDetector.build(gap_report, confirmed, taxonomy)
    checker = _Checker(
        cv_text=redacted.text,
        detector=detector,
        confirmed_keys=frozenset(match_key(skill) for skill in confirmed),
        skill_scope=skill_scope,
        cv_skills=frozenset(detector.find(cv_text)),
    )
    draft = llm.invoke_structured(
        build_prompt(redacted.text, gap_report, position, confirmed, limit),
        CVSuggestionDraft,
        CACHE_NAMESPACE,
        personal=True,  # prompt chứa văn bản CV: app không ghi cache đĩa
    )

    target_keys = {match_key(item.requirement.canonical): item.requirement.canonical
                   for item in gap_report.items}
    target_keys.update({match_key(skill): skill for skill in confirmed})
    edits: list[CVEdit] = []
    rejected: list[RejectedEdit] = []
    seen_originals: set[str] = set()
    for edit in draft.edits:
        original = " ".join(normalize_text(edit.original).split())
        suggested = " ".join(normalize_text(edit.suggested).split())
        reasons, details = checker.violations(original, suggested)
        key = original.casefold()
        if not reasons and key in seen_originals:
            reasons = [REASON_DUPLICATE]
        if reasons:
            rejected.append(RejectedEdit(original, suggested, tuple(reasons), tuple(details)))
            continue
        seen_originals.add(key)
        if len(edits) >= limit:
            continue  # vượt giới hạn: bỏ, không tính là lỗi bịa
        edits.append(CVEdit(
            section=_section_of(original, redacted.text),
            original=original,
            suggested=suggested,
            reason=" ".join(edit.reason.split()),
            target_skill=target_keys.get(match_key(edit.target_skill), ""),
        ))

    # Kiểm lại độc lập trên kết quả cuối: phải không còn lỗi bịa nào.
    kept_violations = tuple(
        (edit.original, reason)
        for edit in edits
        for reason in checker.violations(edit.original, edit.suggested)[0]
        if reason in FABRICATION_REASONS
    )
    # Nhận xét chung cũng không được nêu kỹ năng ngoài CV/chưa xác nhận hay chứa link.
    summary = " ".join(draft.summary.split())
    summary_skills = {
        skill for skill in detector.find(summary) - checker.cv_skills
        if match_key(skill) not in checker.confirmed_keys
    }
    summary_dropped = bool(summary_skills or extract_urls(summary))
    if summary_dropped:
        summary = ""
    metadata["summary_dropped"] = summary_dropped
    message = NO_SOURCES_MESSAGE if edits else ALL_REJECTED_MESSAGE
    return CVSuggestions(
        position=position,
        edits=tuple(edits),
        hints=hints,
        rejected=tuple(rejected),
        n_raw_edits=len(draft.edits),
        kept_violations=kept_violations,
        summary=summary,
        message=message,
        metadata=metadata,
    )
