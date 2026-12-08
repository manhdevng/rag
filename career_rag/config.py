"""Cấu hình chung của dự án, đọc từ biến môi trường trong .env."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "google").strip().lower()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# Đã chốt: embedding luôn qua Google API, bất kể LLM_PROVIDER sinh nội dung bằng gì.
# Lưu ý: "models/text-embedding-004" đã bị Google ngừng hỗ trợ (trả lỗi 404 NOT_FOUND
# cho embedContent), thay bằng "models/gemini-embedding-001" — xác nhận còn hoạt động
# qua ListModels ngày 2026-11-27.
EMBEDDING_PROVIDER = "google"
EMBEDDING_MODEL = "models/gemini-embedding-001"

# Lưu ý: "gemini-1.5-flash" đã bị Google loại khỏi danh sách model còn hỗ trợ
# generateContent (xác nhận qua ListModels ngày 2026-11-27), thay bằng "gemini-2.5-flash".
GOOGLE_CHAT_MODEL = "gemini-2.5-flash"
OPENAI_CHAT_MODEL = "gpt-4o-mini"

DATA_DIR = PROJECT_ROOT / "data"
RAW_CV_DIR = DATA_DIR / "raw" / "cv"
RAW_CV_PERSONA_DIR = DATA_DIR / "raw" / "cv_persona"
RAW_JD_DIR = DATA_DIR / "raw" / "jd"
PROCESSED_DIR = DATA_DIR / "processed"
# Danh mục kỹ năng chuẩn (ADR 0001 mục 3.3), sinh bằng scripts/build_skill_taxonomy.py.
SKILL_TAXONOMY_PATH = PROCESSED_DIR / "skill_taxonomy.csv"
GOLD_DIR = DATA_DIR / "gold"
CHROMA_DIR = DATA_DIR / "kb" / "chroma"

LLM_CACHE_DIR = PROJECT_ROOT / ".cache" / "llm"


def require_api_key() -> str:
    """Trả về khóa API cần cho LLM_PROVIDER hiện tại, báo lỗi rõ nếu thiếu hoặc sai."""
    if LLM_PROVIDER == "google":
        if not GOOGLE_API_KEY:
            raise RuntimeError("Thiếu GOOGLE_API_KEY trong .env khi LLM_PROVIDER=google.")
        return GOOGLE_API_KEY
    if LLM_PROVIDER == "openai":
        if not OPENAI_API_KEY:
            raise RuntimeError("Thiếu OPENAI_API_KEY trong .env khi LLM_PROVIDER=openai.")
        return OPENAI_API_KEY
    raise RuntimeError(
        f"LLM_PROVIDER không hợp lệ: {LLM_PROVIDER!r}. Chỉ nhận 'google' hoặc 'openai'."
    )


def require_embedding_key() -> str:
    """Khóa Google bắt buộc cho embedding, dù LLM_PROVIDER đang là gì."""
    if not GOOGLE_API_KEY:
        raise RuntimeError(
            "Thiếu GOOGLE_API_KEY trong .env — bắt buộc cho embedding dù LLM_PROVIDER là gì."
        )
    return GOOGLE_API_KEY
