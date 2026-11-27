"""Test tối thiểu cho career_rag/extraction/cv_extractor.py.

Không cần mạng, không cần khóa API. Dữ liệu PDF dùng trong test là PDF tổng hợp
tự sinh bằng PyMuPDF ngay trong test (không phải CV thật của ai), chỉ để kiểm tra
hàm trích xuất văn bản hoạt động đúng.
"""
from __future__ import annotations

from pathlib import Path

import fitz

from career_rag.extraction.cv_extractor import extract_pages_from_pdf, extract_text_from_pdf


def _build_synthetic_cv_pdf(pages_text: list[str]) -> bytes:
    """Tạo một PDF tổng hợp nhiều trang từ danh sách văn bản, trả về nội dung dạng bytes.

    Chỉ dùng cho mục đích test — mô phỏng cấu trúc CV PDF đơn giản, không phải dữ liệu thật.
    """
    document = fitz.open()
    for text in pages_text:
        page = document.new_page()
        page.insert_text((72, 72), text)
    pdf_bytes = document.tobytes()
    document.close()
    return pdf_bytes


def test_extract_text_from_pdf_with_bytes_returns_all_content() -> None:
    pdf_bytes = _build_synthetic_cv_pdf(
        ["Nguyen Van A - Python Developer", "Ky nang: Python, SQL"]
    )
    text = extract_text_from_pdf(pdf_bytes)
    assert "Python Developer" in text
    assert "Ky nang" in text


def test_extract_text_from_pdf_with_file_path(tmp_path: Path) -> None:
    pdf_bytes = _build_synthetic_cv_pdf(["Noi dung CV thu nghiem"])
    pdf_path = tmp_path / "cv_synthetic.pdf"
    pdf_path.write_bytes(pdf_bytes)

    text = extract_text_from_pdf(pdf_path)
    assert "Noi dung CV thu nghiem" in text


def test_extract_pages_from_pdf_preserves_page_order() -> None:
    pdf_bytes = _build_synthetic_cv_pdf(["Trang mot", "Trang hai", "Trang ba"])
    pages = extract_pages_from_pdf(pdf_bytes)

    assert len(pages) == 3
    assert "Trang mot" in pages[0]
    assert "Trang hai" in pages[1]
    assert "Trang ba" in pages[2]


def test_extract_text_from_pdf_skips_blank_pages() -> None:
    # Trang trống (không có text) không được tạo thành đoạn rỗng xen giữa văn bản thật.
    pdf_bytes = _build_synthetic_cv_pdf(["Noi dung truoc", "", "Noi dung sau"])

    pages = extract_pages_from_pdf(pdf_bytes)
    assert len(pages) == 3

    text = extract_text_from_pdf(pdf_bytes)
    assert "Noi dung truoc" in text
    assert "Noi dung sau" in text
