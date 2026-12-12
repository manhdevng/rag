"""Test lược thông tin liên hệ (career_rag/extraction/cv_redaction.py).

Không mạng, không khóa API. CV là dữ liệu hư cấu (tên, email, số điện thoại đều bịa).
"""
from __future__ import annotations

from career_rag.extraction.cv_redaction import RedactedCV, redact_contact_lines

CV = """Phạm Thị Giả Định
Ngày sinh: 01/01/2003
KỸ NĂNG
Python, SQL
DỰ ÁN
- Viết API quản lý thư viện bằng FastAPI
- Liên hệ hướng dẫn: gia.dinh@example.com
Zalo: 0900 000 003
"""


def test_redacts_header_and_contact_lines_and_keeps_content():
    redacted = redact_contact_lines(CV)
    assert isinstance(redacted, RedactedCV)
    for secret in ("Phạm Thị Giả Định", "01/01/2003", "gia.dinh@example.com", "0900 000 003"):
        assert secret not in redacted.text
    assert "Python, SQL" in redacted.text
    assert "Viết API quản lý thư viện bằng FastAPI" in redacted.text
    assert redacted.n_header_lines == 2 and redacted.n_contact_lines == 2
    assert redacted.n_removed == 4


def test_cv_without_heading_keeps_first_lines():
    redacted = redact_contact_lines("Viết API bằng FastAPI\nEmail: a@example.com")
    assert redacted.text == "Viết API bằng FastAPI"
    assert redacted.n_header_lines == 0 and redacted.n_contact_lines == 1
