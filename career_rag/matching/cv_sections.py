"""Tách văn bản CV thành các dòng gắn mục (kỹ năng, dự án, kinh nghiệm, ...) và tìm chỗ nhắc kỹ năng.

Thuần rule-based, không gọi mô hình ngôn ngữ. Dùng cho bộ phân loại minh chứng rule-based
(evidence_rules.py) và để kiểm tra quote của bản LLM có thật trong CV hay không.

Văn bản CV được chuẩn hóa Unicode NFC trước khi xử lý (PDF đôi khi trả chữ tiếng Việt ở
dạng dựng sẵn hoặc tổ hợp). Mọi quote trả ra là chuỗi con của NFC(cv_text).
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

SECTION_SKILLS = "skills"
SECTION_COURSEWORK = "coursework"
SECTION_PROJECTS = "projects"
SECTION_EXPERIENCE = "experience"
SECTION_CERTIFICATIONS = "certifications"
SECTION_EDUCATION = "education"
SECTION_OTHER = "other"

# Mục mô tả việc đã làm: dòng "Nhãn: nội dung" ở trong các mục này là chi tiết của một dự án
# hay một công việc ("Công nghệ: ...", "Vai trò: ..."), không phải tiêu đề mục mới.
WORK_SECTIONS = frozenset({SECTION_PROJECTS, SECTION_EXPERIENCE})

# Từ khóa tiêu đề mục (đã casefold). Có cả biến thể bỏ dấu kiểu cũ ("khoá", "kĩ").
_HEADING_KEYWORDS: dict[str, tuple[str, ...]] = {
    SECTION_SKILLS: ("kỹ năng", "kĩ năng", "skills", "technical skills", "skill"),
    SECTION_COURSEWORK: (
        "môn học", "khóa học", "khoá học", "courses", "coursework", "relevant courses",
    ),
    SECTION_PROJECTS: ("dự án", "đồ án", "projects", "project"),
    SECTION_EXPERIENCE: (
        "kinh nghiệm", "experience", "work experience", "hoạt động", "activities",
        "thực tập", "internship",
    ),
    SECTION_CERTIFICATIONS: (
        "chứng chỉ", "chứng nhận", "certifications", "certificates", "certification",
    ),
    SECTION_EDUCATION: ("học vấn", "trình độ học vấn", "education"),
    SECTION_OTHER: (
        "mục tiêu", "mục tiêu nghề nghiệp", "objective", "summary", "giới thiệu",
        "thông tin cá nhân", "sở thích", "interests", "người tham chiếu", "references",
    ),
}
_MAX_HEADING_WORDS = 6
_BULLET_RE = re.compile(r"^[\-\*•–‣▪►·+]+\s*")
_HEADING_TRIM = " \t-–—•*#|.:"

# Chiều dài tối đa của quote; dòng dài hơn thì cắt quanh chỗ nhắc kỹ năng.
MAX_QUOTE_CHARS = 200


@dataclass(frozen=True)
class CVLine:
    """Một dòng không rỗng của CV (đã bỏ khoảng trắng hai đầu) và mục chứa nó."""

    text: str
    section: str
    is_heading: bool = False


def normalize_text(text: str) -> str:
    """Chuẩn hóa Unicode NFC; mọi xử lý trong nhóm matching dùng dạng này."""
    return unicodedata.normalize("NFC", text or "")


def _detect_heading(line: str) -> tuple[str | None, bool]:
    """Trả về (mục, có nội dung sau dấu hai chấm hay không); mục None nếu không phải tiêu đề."""
    body = _BULLET_RE.sub("", line)
    head, sep, rest = body.partition(":")
    key = " ".join(head.casefold().strip(_HEADING_TRIM).split())
    if not key or len(key.split()) > _MAX_HEADING_WORDS:
        return None, False
    for section, keywords in _HEADING_KEYWORDS.items():
        for keyword in keywords:
            if key == keyword or key.startswith(keyword + " "):
                return section, bool(sep and rest.strip())
    return None, False


def split_sections(cv_text: str) -> list[CVLine]:
    """Gắn mỗi dòng không rỗng của CV với mục chứa nó.

    Quy tắc:
    - Dòng tiêu đề đứng riêng ("KỸ NĂNG", "Dự án cá nhân") mở mục mới.
    - Dòng "Nhãn: nội dung" ("Kỹ năng: Docker, Git") mở mục mới và chính nó thuộc mục đó,
      TRỪ KHI đang ở mục dự án/kinh nghiệm: khi đó coi là chi tiết của dự án hay công việc.
    - Dòng trước tiêu đề đầu tiên (họ tên, liên hệ, ...) thuộc mục "other".
    """
    lines: list[CVLine] = []
    current = SECTION_OTHER
    for raw_line in normalize_text(cv_text).splitlines():
        line = raw_line.strip()
        if not line:
            continue
        section, has_content = _detect_heading(line)
        if section is None:
            lines.append(CVLine(line, current))
        elif has_content:
            if current not in WORK_SECTIONS:
                current = section
            lines.append(CVLine(line, current))
        else:
            current = section
            lines.append(CVLine(line, current, is_heading=True))
    return lines


def term_pattern(term: str) -> re.Pattern[str]:
    """Biểu thức tìm một cách viết kỹ năng như một từ trọn vẹn.

    Không khớp khi dính chữ, '#' hoặc '+' ở hai bên: 'Java' không khớp 'JavaScript',
    'C' không khớp 'C#' hay 'C++'. Tên ngắn (từ 2 ký tự trở xuống như 'R', 'Go') so khớp
    phân biệt hoa thường để tránh bắt nhầm chữ thường trong câu.
    """
    escaped = re.escape(normalize_text(term).strip())
    flags = 0 if len(term.strip()) <= 2 else re.IGNORECASE
    return re.compile(rf"(?<![\w#+]){escaped}(?![\w#+])", flags)


def find_mentions(lines: Iterable[CVLine], terms: Iterable[str]) -> list[tuple[CVLine, re.Match[str]]]:
    """Mọi dòng có nhắc ít nhất một cách viết trong `terms`, theo thứ tự xuất hiện trong CV."""
    patterns = [term_pattern(term) for term in terms if term and term.strip()]
    found: list[tuple[CVLine, re.Match[str]]] = []
    for line in lines:
        for pattern in patterns:
            match = pattern.search(line.text)
            if match:
                found.append((line, match))
                break
    return found


def quote_from_line(line: str, match: re.Match[str] | None = None) -> str:
    """Quote từ một dòng: cả dòng nếu đủ ngắn, không thì cắt quanh chỗ nhắc kỹ năng.

    Luôn là chuỗi con của dòng, nên vẫn là chuỗi con của CV.
    """
    if len(line) <= MAX_QUOTE_CHARS:
        return line
    center = match.start() if match else 0
    start = max(0, min(center - MAX_QUOTE_CHARS // 2, len(line) - MAX_QUOTE_CHARS))
    return line[start:start + MAX_QUOTE_CHARS].strip()


_QUOTE_EDGES = " \t\"'“”‘’«»…."


def _quote_key(text: str) -> str:
    return " ".join(normalize_text(text).casefold().split())


def quote_in_text(quote: str, cv_text: str) -> bool:
    """True nếu `quote` thật sự xuất hiện trong CV.

    So sau khi chuẩn hóa NFC, gộp khoảng trắng (PDF hay ngắt dòng giữa câu) và không phân
    biệt hoa thường. Bỏ dấu nháy và dấu ba chấm ở hai đầu quote (người/mô hình hay thêm
    "..." khi chép ngắn). Không so khớp gần đúng: diễn đạt lại là KHÔNG được tính.
    """
    key = _quote_key(quote).strip(_QUOTE_EDGES)
    return bool(key) and key in _quote_key(cv_text)
