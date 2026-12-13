"""Kiểm tra văn bản sinh ra không thêm con số hay tên riêng không có căn cứ (dùng chung).

Tách từ career_rag/generation/cv_suggestions.py để phỏng vấn mô phỏng (mock_interview.py) dùng
cùng luật khi kiểm câu hỏi bám CV. Thuần rule-based, không gọi mô hình.

- new_numbers(original, suggested): con số trong `suggested` không có trong `original`.
- new_entities(suggested, original, cv_text): từ viết hoa kiểu tên riêng trong `suggested` không
  có trong `original` lẫn `cv_text`; bỏ qua từ đứng đầu câu.
Cả hai bỏ qua chỗ trống trong ngoặc vuông ("[X]%", "[tên dự án]"): đó là lời nhắc người dùng tự
điền, không phải khẳng định. Giới hạn (ghi ở docstring cv_suggestions): số viết bằng chữ và tên
riêng viết thường không bị phát hiện; từ viết tắt hợp lệ chưa có trong văn bản gốc bị coi là tên
riêng mới (thiên về an toàn).
"""
from __future__ import annotations

import re

from career_rag.matching.cv_sections import normalize_text

PLACEHOLDER_RE = re.compile(r"\[[^\[\]]*\]")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
TOKEN_RE = re.compile(r"[^\W\d_][\w.#+&\-]*")
SENTENCE_BREAK_RE = re.compile(r"(?:^|[.!?:;]\s+|\n)\s*[\-\*•–‣▪►·]*\s*")


def strip_placeholders(text: str) -> str:
    """Thay mọi chỗ trống [...] bằng khoảng trắng."""
    return PLACEHOLDER_RE.sub(" ", text)


def number_keys(text: str) -> set[str]:
    """Con số trong văn bản, bỏ dấu phân cách để '2.000' và '2000' là một."""
    return {re.sub(r"[.,]", "", number) for number in NUMBER_RE.findall(text)}


def new_numbers(original: str, suggested: str) -> list[str]:
    """Con số có trong `suggested` mà không có trong `original` (bỏ qua chỗ trống [...])."""
    allowed = number_keys(original)
    found: list[str] = []
    for number in NUMBER_RE.findall(strip_placeholders(suggested)):
        if re.sub(r"[.,]", "", number) not in allowed and number not in found:
            found.append(number)
    return found


def word_set(text: str) -> set[str]:
    """Tập từ (đã casefold) của một văn bản, dùng để tra tên riêng đã biết."""
    return {token.casefold().strip(".-") for token in TOKEN_RE.findall(normalize_text(text))}


def new_entities(suggested: str, original: str, cv_text: str) -> list[str]:
    """Từ viết hoa kiểu tên riêng trong `suggested` mà không có trong `original` lẫn `cv_text`.

    Bỏ qua từ đứng đầu câu (sau dấu câu kết thúc hoặc gạch đầu dòng) và chỗ trống [...].
    """
    text = normalize_text(strip_placeholders(suggested))
    sentence_starts = {match.end() for match in SENTENCE_BREAK_RE.finditer(text)}
    known = word_set(original) | word_set(cv_text)
    found: list[str] = []
    for match in TOKEN_RE.finditer(text):
        token = match.group(0).strip(".-")
        if not any(ch.isupper() for ch in token) or match.start() in sentence_starts:
            continue
        if token.casefold() not in known and token not in found:
            found.append(token)
    return found
