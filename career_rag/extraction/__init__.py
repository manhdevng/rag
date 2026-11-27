"""Nhóm module trích xuất: đọc văn bản từ CV PDF và tách cấu trúc thô từ JD."""
from career_rag.extraction.cv_extractor import extract_pages_from_pdf, extract_text_from_pdf
from career_rag.extraction.jd_parser import JDSections, parse_job_description

__all__ = [
    "extract_pages_from_pdf",
    "extract_text_from_pdf",
    "JDSections",
    "parse_job_description",
]
