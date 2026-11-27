"""Trích xuất văn bản thô từ CV dạng PDF bằng PyMuPDF.

Chỉ xử lý PDF có lớp văn bản (text layer) sẵn có — không OCR, không xử lý
CV dạng ảnh/scan (đã loại khỏi phạm vi đồ án theo CLAUDE.md).
"""
from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF


def extract_pages_from_pdf(source: str | Path | bytes) -> list[str]:
    """Trích văn bản thô theo từng trang của một file PDF.

    Tham số `source` nhận đường dẫn file (str/Path) hoặc nội dung PDF dạng bytes
    (phục vụ trường hợp Streamlit nhận file upload trong bộ nhớ, không cần ghi ra đĩa).

    Trả về danh sách văn bản thô, mỗi phần tử ứng với một trang, theo đúng thứ tự trang.
    Trả về danh sách rỗng nếu PDF không có trang nào.
    """
    if isinstance(source, bytes):
        document = fitz.open(stream=source, filetype="pdf")
    else:
        document = fitz.open(str(source))

    try:
        return [page.get_text() for page in document]
    finally:
        document.close()


def extract_text_from_pdf(source: str | Path | bytes) -> str:
    """Trích toàn bộ văn bản thô của một file CV PDF, nối các trang bằng dấu xuống dòng kép.

    Dùng cho các bước xử lý sau (so khớp kỹ năng, RAG) không cần phân biệt theo trang.
    Trả về chuỗi rỗng nếu không trích được văn bản nào.
    """
    pages = extract_pages_from_pdf(source)
    return "\n\n".join(page.strip() for page in pages if page.strip())
