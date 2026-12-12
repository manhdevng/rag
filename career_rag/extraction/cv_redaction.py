"""Lược thông tin liên hệ khỏi văn bản CV trước khi gửi cho mô hình ngôn ngữ.

Dùng chung cho mọi bước gửi văn bản CV tới mô hình (phân loại minh chứng bằng LLM ở
career_rag/matching/evidence_llm.py, gợi ý sửa CV ở career_rag/generation/cv_suggestions.py).
Thuần rule-based, không gọi mô hình.

Bỏ (1) khối đầu CV trước tiêu đề mục đầu tiên (thường là họ tên, ngày sinh, địa chỉ, liên hệ)
khi CV có ít nhất một tiêu đề mục, (2) khối dưới tiêu đề "Thông tin cá nhân"/"Liên hệ"/...,
(3) mọi dòng có email hoặc số điện thoại, (4) mọi dòng bắt đầu bằng nhãn liên hệ ("Email:",
"SĐT:", "Địa chỉ:", "Ngày sinh:", "LinkedIn:", ...). RedactedCV chỉ ghi SỐ dòng đã lược,
không giữ nội dung của chúng.

Hệ quả cho bên gọi: mọi kiểm tra trích dẫn (cv_sections.quote_in_text) phải chạy trên chính
`RedactedCV.text` đã gửi cho mô hình, không phải CV gốc.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from career_rag.matching.cv_sections import SECTION_OTHER, split_sections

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
