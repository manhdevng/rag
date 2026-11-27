"""Test tối thiểu cho career_rag/extraction/jd_parser.py.

Không cần mạng, không cần khóa API. Các đoạn JD dùng trong test là văn bản mẫu viết tay
để test (không phải JD thật của một công ty nào), chỉ nhằm kiểm tra việc tách cấu trúc
thô theo tiêu đề/gạch đầu dòng.
"""
from __future__ import annotations

from career_rag.extraction.jd_parser import parse_job_description

_SAMPLE_JD = """\
Mô tả công việc:
Phát triển và duy trì hệ thống backend cho sản phẩm.
Phối hợp với nhóm sản phẩm để làm rõ yêu cầu.

Yêu cầu:
- Có ít nhất 2 năm kinh nghiệm với Python
- Thành thạo SQL
- Hiểu biết về REST API

Ưu tiên:
- Có kinh nghiệm với Docker
- Biết AWS

Quyền lợi:
- Lương thỏa thuận
- Bảo hiểm đầy đủ
"""


def test_parse_job_description_splits_required_and_preferred() -> None:
    sections = parse_job_description(_SAMPLE_JD)

    assert sections.required == [
        "Có ít nhất 2 năm kinh nghiệm với Python",
        "Thành thạo SQL",
        "Hiểu biết về REST API",
    ]
    assert sections.preferred == [
        "Có kinh nghiệm với Docker",
        "Biết AWS",
    ]


def test_parse_job_description_keeps_other_headings_as_is() -> None:
    sections = parse_job_description(_SAMPLE_JD)

    assert sections.other_sections["Mô tả công việc"] == [
        "Phát triển và duy trì hệ thống backend cho sản phẩm.",
        "Phối hợp với nhóm sản phẩm để làm rõ yêu cầu.",
    ]
    assert sections.other_sections["Quyền lợi"] == [
        "Lương thỏa thuận",
        "Bảo hiểm đầy đủ",
    ]
    assert sections.untitled == []


def test_parse_job_description_recognizes_markdown_heading_and_bullets() -> None:
    jd_text = """\
## Yêu cầu
* Python
* SQL
"""
    sections = parse_job_description(jd_text)
    assert sections.required == ["Python", "SQL"]


def test_parse_job_description_without_headings_goes_to_untitled() -> None:
    jd_text = "Công việc tự do, không có tiêu đề rõ ràng trong JD này."
    sections = parse_job_description(jd_text)

    assert sections.untitled == [jd_text.strip()]
    assert sections.required == []
    assert sections.preferred == []
    assert sections.other_sections == {}


def test_parse_job_description_english_headings() -> None:
    jd_text = """\
Requirements:
- 3+ years of experience with Java
Preferred:
- Experience with Kubernetes
"""
    sections = parse_job_description(jd_text)

    assert sections.required == ["3+ years of experience with Java"]
    assert sections.preferred == ["Experience with Kubernetes"]
