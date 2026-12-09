"""Tách và so khớp URL trích dẫn trong văn bản sinh ra.

Dùng cho chỉ số 6 (evaluation/retrieval_metrics.py) và cho bước sinh nội dung tuần 7 kiểm
tra đầu ra không dẫn link ngoài tài liệu đã truy xuất. Tất định, không gọi mô hình.

Quy ước so khớp (normalize_url): bỏ khoảng trắng, chữ thường phần scheme và tên miền, bỏ
một dấu '/' ở cuối. Đường dẫn và query giữ nguyên hoa thường. Dấu câu dính cuối URL
('.', ',', ')', ...) bị bỏ khi tách. URL có ngoặc đơn bên trong (kiểu Wikipedia) có thể bị
cắt ở dấu ')' — chấp nhận vì học liệu trong phạm vi hiếm gặp dạng này.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import urlsplit, urlunsplit

_URL_RE = re.compile(r"https?://[^\s<>()\[\]{}\"'`]+", re.IGNORECASE)
_TRAILING = ".,;:!?*_"


def normalize_url(url: str) -> str:
    """Dạng chuẩn để so hai URL (xem docstring module)."""
    url = (url or "").strip()
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    path = parts.path[:-1] if parts.path.endswith("/") else parts.path
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query,
                       parts.fragment))


def extract_urls(text: str) -> list[str]:
    """Các URL http(s) trong `text`, theo thứ tự xuất hiện, bỏ trùng (theo normalize_url)."""
    urls: list[str] = []
    seen: set[str] = set()
    for match in _URL_RE.finditer(text or ""):
        url = match.group(0).rstrip(_TRAILING)
        key = normalize_url(url)
        if key and key not in seen:
            seen.add(key)
            urls.append(url)
    return urls


def urls_outside(cited: Iterable[str], allowed: Iterable[str]) -> list[str]:
    """Các URL trong `cited` không có trong `allowed` (so theo normalize_url), giữ thứ tự."""
    allowed_keys = {normalize_url(url) for url in allowed}
    return [url for url in cited if normalize_url(url) not in allowed_keys]
