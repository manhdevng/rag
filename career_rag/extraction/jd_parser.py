"""Tách cấu trúc thô (rule-based) từ mô tả công việc (JD) dạng văn bản thuần.

Chỉ tách theo tiêu đề và gạch đầu dòng có sẵn trong JD (ví dụ "Yêu cầu:", "Ưu tiên:").

Thay đổi so với bản đầu (ghi lại vì đây là phương pháp rule-based của chỉ số 1b; số đo trước
và sau thay đổi này không so trực tiếp được): ngoài dòng kết thúc bằng ':', markdown heading
và dòng viết hoa toàn bộ, một dòng NGẮN đứng riêng (không gạch đầu dòng, không kết thúc bằng
dấu câu) mà CHỈ gồm cụm tiêu đề đã biết (KNOWN_HEADING_PHRASES) cộng vài từ đệm
(HEADING_FILLER_WORDS, ví dụ "công việc", "ứng viên", "chung") cũng là tiêu đề. Đây là kiểu
thường gặp khi chép JD từ TopCV/ITviec: "Mô tả công việc", "Yêu cầu", "Ưu tiên", "Quyền lợi"
mỗi cái một dòng. Dòng nội dung có từ khóa nhưng có thêm từ khác ("Ưu tiên ứng viên biết
Docker") KHÔNG phải tiêu đề.
KHÔNG chuẩn hóa hay so khớp kỹy năng ở đây — việc đó thuộc career_rag/matching/.
KHÔNG gọi LLM — nếu rule-based không đủ dùng cho một JD cụ thể, phải hỏi lại trước khi
đổi sang gọi mô hình qua career_rag/llm.py, không tự quyết trong module này.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Từ khóa nhận diện tiêu đề mục "yêu cầu bắt buộc" (so khớp không phân biệt hoa/thường).
_REQUIRED_KEYWORDS = (
    "yêu cầu công việc",
    "yêu cầu ứng viên",
    "yêu cầu bắt buộc",
    "kỹ năng yêu cầu",
    "kỹ năng bắt buộc",
    "yêu cầu",
    "requirements",
    "required skills",
    "required qualifications",
    "qualifications",
)

# Từ khóa nhận diện tiêu đề mục "ưu tiên / mong muốn".
_PREFERRED_KEYWORDS = (
    "ưu tiên",
    "điểm cộng",
    "lợi thế",
    "mong muốn",
    "nice to have",
    "preferred",
    "bonus",
    "plus",
)

# Tiêu đề mục mô tả công việc (đã casefold, so chứa chuỗi). Tiêu đề có từ trong
# NON_DESCRIPTION_KEYWORDS thì không phải mục mô tả, kể cả khi có "công việc".
# (jd_requirements dùng hai danh sách này để chọn dòng; đặt ở đây để jd_parser dùng lại khi
# nhận diện tiêu đề mà không phải import vòng.)
DESCRIPTION_KEYWORDS: tuple[str, ...] = (
    "mô tả công việc", "mô tả", "trách nhiệm", "nhiệm vụ", "công việc", "vai trò",
    "job description", "description", "responsibilities", "responsibility", "duties",
    "what you will do", "what you'll do", "your role", "the role",
)
NON_DESCRIPTION_KEYWORDS: tuple[str, ...] = (
    "quyền lợi", "phúc lợi", "đãi ngộ", "lương", "thu nhập", "chế độ", "địa điểm",
    "thời gian", "giới thiệu", "về chúng tôi", "về công ty", "benefit", "perks", "salary",
    "about us", "about the company", "why join", "location", "working time",
)

# Cụm tiêu đề đã biết, dùng nhận diện tiêu đề đứng riêng không có ':' (xem docstring module).
KNOWN_HEADING_PHRASES: tuple[str, ...] = tuple(sorted(
    set(_REQUIRED_KEYWORDS) | set(_PREFERRED_KEYWORDS) | set(DESCRIPTION_KEYWORDS)
    | set(NON_DESCRIPTION_KEYWORDS) | {"benefits", "what we offer", "kỹ năng", "kĩ năng"},
    key=len, reverse=True,
))
# Từ được phép đi kèm cụm tiêu đề mà dòng vẫn là tiêu đề ("Yêu cầu chung", "Quyền lợi ứng viên").
HEADING_FILLER_WORDS: frozenset[str] = frozenset({
    "công", "việc", "ứng", "viên", "chung", "chính", "khác", "thêm", "của", "bạn", "cho",
    "vị", "trí", "này", "mức", "làm", "và", "&", "/", "-", "–", "the", "and", "job", "of",
    "our", "your", "we", "offer", "skills", "kỹ", "năng", "kĩ", "được", "hưởng", "nhận",
})
_KNOWN_HEADING_PATTERNS = tuple(
    re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)") for phrase in KNOWN_HEADING_PHRASES
)
_MAX_STANDALONE_HEADING_WORDS = 6
# Dòng kết thúc bằng dấu câu kết thúc câu là nội dung, không phải tiêu đề.
_SENTENCE_END = (".", "!", "?", ";", ",", "…")

# Các ký tự gạch đầu dòng thường gặp trong JD.
_BULLET_PREFIX_RE = re.compile(r"^[\-\*•–‣▪►]+\s*|^\d+[\.\)]\s*")

# Loại bỏ ký tự markdown/heading thừa (##, **, ===...) khi nhận diện tiêu đề.
_HEADING_DECORATION_RE = re.compile(r"^[#\s]+|[#\s]+$|^\*+|\*+$")


@dataclass
class JDSections:
    """Kết quả tách cấu trúc thô của một JD.

    - required: các dòng dưới tiêu đề được nhận diện là yêu cầu bắt buộc.
    - preferred: các dòng dưới tiêu đề được nhận diện là ưu tiên/mong muốn.
    - other_sections: các mục còn lại, giữ nguyên tên tiêu đề gốc trong JD
      (ví dụ "Mô tả công việc", "Quyền lợi") vì không thuộc hai nhóm trên.
    - untitled: các dòng xuất hiện trước tiêu đề đầu tiên (nếu có), không rõ thuộc mục nào.
    """

    required: list[str] = field(default_factory=list)
    preferred: list[str] = field(default_factory=list)
    other_sections: dict[str, list[str]] = field(default_factory=dict)
    untitled: list[str] = field(default_factory=list)


def _strip_bullet(line: str) -> str:
    """Bỏ ký tự gạch đầu dòng hoặc số thứ tự ở đầu dòng, giữ lại nội dung."""
    return _BULLET_PREFIX_RE.sub("", line).strip()


def _normalize_heading_text(line: str) -> str:
    """Chuẩn hóa một dòng nghi là tiêu đề: bỏ trang trí markdown, bỏ dấu ':' cuối dòng."""
    text = _HEADING_DECORATION_RE.sub("", line).strip()
    if text.endswith(":"):
        text = text[:-1].strip()
    return text


def _is_heading_line(line: str) -> bool:
    """Nhận diện một dòng có khả năng là tiêu đề mục trong JD.

    Quy tắc đơn giản (rule-based): dòng được coi là tiêu đề khi nó ngắn (không phải
    một đoạn mô tả dài) và kết thúc bằng dấu ':', hoặc được viết dưới dạng markdown
    heading (bắt đầu bằng '#'), hoặc toàn bộ chữ cái đều viết hoa (từ hai từ trở lên,
    để không nhầm các từ viết tắt như "SQL", "AWS" trong nội dung gạch đầu dòng).
    Ngoài ra, dòng ngắn đứng riêng chỉ gồm cụm tiêu đề đã biết ("Yêu cầu", "Mô tả công
    việc") cũng là tiêu đề (xem _is_standalone_known_heading).
    Một dòng bắt đầu bằng ký tự gạch đầu dòng/số thứ tự luôn là nội dung, không phải
    tiêu đề, trừ khi đó là markdown heading ('#').
    """
    stripped = line.strip()
    if not stripped:
        return False
    if len(stripped) > 80:
        return False
    if stripped.startswith("#"):
        return True
    if len(stripped) > 4 and stripped.startswith("**") and stripped.endswith("**"):
        # Chữ đậm markdown ("**Yêu cầu**", "**Ưu tiên:**"): không phải gạch đầu dòng '*'.
        inner = stripped.strip("*").strip()
        return inner.endswith(":") or _is_standalone_known_heading(inner)
    if _BULLET_PREFIX_RE.match(stripped):
        return False
    if stripped.endswith(":"):
        return True
    if _is_standalone_known_heading(stripped):
        return True
    letters = [c for c in stripped if c.isalpha()]
    if letters and all(c.isupper() for c in letters) and len(letters) >= 3 and len(stripped.split()) >= 2:
        return True
    return False


def _is_standalone_known_heading(line: str) -> bool:
    """True nếu dòng ngắn chỉ gồm cụm tiêu đề đã biết cộng từ đệm ("Mô tả công việc", "Yêu cầu").

    Điều kiện: không quá _MAX_STANDALONE_HEADING_WORDS từ, không kết thúc bằng dấu câu kết
    thúc câu, có ít nhất một cụm trong KNOWN_HEADING_PHRASES (theo ranh giới từ), và sau khi
    bỏ các cụm đó thì mọi từ còn lại đều thuộc HEADING_FILLER_WORDS. Gạch đầu dòng đã bị loại
    ở _is_heading_line trước khi gọi hàm này.
    """
    text = " ".join(_HEADING_DECORATION_RE.sub("", line).casefold().split())
    if not text or text.endswith(_SENTENCE_END):
        return False
    if len(text.split()) > _MAX_STANDALONE_HEADING_WORDS:
        return False
    remaining = f" {text} "
    found = False
    for pattern in _KNOWN_HEADING_PATTERNS:
        remaining, count = pattern.subn(" ", remaining)
        found = found or count > 0
    if not found:
        return False
    return all(word in HEADING_FILLER_WORDS for word in remaining.split())


def _classify_heading(heading_text: str) -> str:
    """Phân loại tiêu đề đã chuẩn hóa vào 'required', 'preferred' hoặc trả về chính nó.

    Trả về "required"/"preferred" nếu khớp từ khóa đã biết; ngược lại trả về nguyên
    văn tiêu đề (đã chuẩn hóa) để lưu vào other_sections.
    """
    lowered = heading_text.lower()
    for keyword in _REQUIRED_KEYWORDS:
        if keyword in lowered:
            return "required"
    for keyword in _PREFERRED_KEYWORDS:
        if keyword in lowered:
            return "preferred"
    return heading_text


def parse_job_description(jd_text: str) -> JDSections:
    """Tách JD dạng văn bản thuần thành các mục có cấu trúc thô, dựa trên quy tắc.

    Đây là bước tách cấu trúc sơ bộ, không phải chuẩn hóa/so khớp kỹ năng (thuộc
    career_rag/matching/). Không gọi LLM. Nếu JD không có tiêu đề/gạch đầu dòng rõ ràng,
    toàn bộ nội dung sẽ nằm trong `untitled` — hàm không cố đoán cấu trúc.
    """
    sections = JDSections()
    current_key: str | None = None  # None = chưa gặp tiêu đề nào ("untitled")

    for raw_line in jd_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if _is_heading_line(line):
            heading = _normalize_heading_text(line)
            if not heading:
                continue
            classified = _classify_heading(heading)
            current_key = classified
            if classified not in ("required", "preferred"):
                sections.other_sections.setdefault(classified, [])
            continue

        item = _strip_bullet(line)
        if not item:
            continue

        if current_key is None:
            sections.untitled.append(item)
        elif current_key == "required":
            sections.required.append(item)
        elif current_key == "preferred":
            sections.preferred.append(item)
        else:
            sections.other_sections.setdefault(current_key, []).append(item)

    return sections
