"""Cấu hình chung của dự án, đọc từ biến môi trường trong .env."""
from __future__ import annotations

import os
from collections.abc import Mapping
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


def read_llm_temperature(environ: Mapping[str, str] | None = None) -> float:
    """Đọc nhiệt độ sinh từ biến LLM_TEMPERATURE; không đặt thì là 0.

    ADR 0001 mục 4: cố định model và nhiệt độ 0 khi đo, để chạy lại cùng cấu hình cho
    cùng số liệu. Giá trị không phải số hoặc âm thì báo lỗi rõ, không âm thầm dùng mặc định.
    """
    env = os.environ if environ is None else environ
    raw = (env.get("LLM_TEMPERATURE") or "").strip()
    if not raw:
        return 0.0
    try:
        value = float(raw)
    except ValueError as exc:
        raise RuntimeError(f"LLM_TEMPERATURE không phải số: {raw!r}.") from exc
    if value < 0:
        raise RuntimeError(f"LLM_TEMPERATURE không được âm: {raw!r}.")
    return value


# Nhiệt độ dùng cho mọi lần gọi chat model (cả google và openai); nằm trong khóa cache.
LLM_TEMPERATURE = read_llm_temperature()

DATA_DIR = PROJECT_ROOT / "data"
RAW_CV_DIR = DATA_DIR / "raw" / "cv"
RAW_CV_PERSONA_DIR = DATA_DIR / "raw" / "cv_persona"
RAW_JD_DIR = DATA_DIR / "raw" / "jd"
# Số thứ tự JD thuộc tập PHÁT TRIỂN (ADR 0001 mục 3.1: 01–10 là tập đánh giá, 11–20 là tập
# phát triển). Giao diện chỉ được mở JD trong khoảng này làm "JD mẫu"; JD tập đánh giá không bao
# giờ được đọc. Phải là phần bù của evaluation/gold_schema.EVAL_JD_NUMBERS (có test kiểm tra).
DEV_JD_NUMBERS = range(11, 21)
PROCESSED_DIR = DATA_DIR / "processed"
# Danh mục kỹ năng chuẩn (ADR 0001 mục 3.3), sinh bằng scripts/build_skill_taxonomy.py.
SKILL_TAXONOMY_PATH = PROCESSED_DIR / "skill_taxonomy.csv"
GOLD_DIR = DATA_DIR / "gold"
# Cặp kỹ năng gần (thay thế được cho nhau) do sinh viên điền tay; đọc bằng
# career_rag/matching/related_skills.py. File chỉ có tiêu đề hoặc chưa có thì không xét kỹ năng gần.
RELATED_SKILLS_PATH = GOLD_DIR / "skills" / "related_skills.csv"
CHROMA_DIR = DATA_DIR / "kb" / "chroma"
# Học liệu cho kho tri thức (ADR 0001 mục 3.4): mỗi vị trí một file <mã vị trí>.csv.
RAW_LEARNING_DIR = DATA_DIR / "raw" / "learning"
# Tên collection Chroma chứa học liệu; đổi EMBEDDING_MODEL thì phải nạp lại kho.
CHROMA_COLLECTION = "learning_resources"
# Số tài liệu truy xuất mặc định (khớp Hit@5, MRR@5 của ADR 0001 mục 4).
RETRIEVAL_TOP_K = 5
# Số học liệu truy xuất cho MỖI kỹ năng khi lập lộ trình (career_rag/generation/learning_path.py).
# Nhỏ hơn RETRIEVAL_TOP_K vì một lộ trình gom nhiều kỹ năng vào một prompt; 3 tài liệu/kỹ năng
# đủ cho mỗi bước có lựa chọn mà prompt không quá dài.
LEARNING_PATH_DOCS_PER_SKILL = 3
# Số gợi ý sửa CV tối đa xin mô hình trong một lần (career_rag/generation/cv_suggestions.py).
# Giới hạn để người dùng đọc hết được và prompt/đầu ra không quá dài.
CV_SUGGESTION_MAX_EDITS = 8
# Phỏng vấn mô phỏng (career_rag/generation/mock_interview.py): số câu hỏi mặc định và tối đa,
# số học liệu tham khảo gắn kèm mỗi câu hỏi, độ dài tối đa của một câu trả lời (ký tự) để
# một câu trả lời quá dài không đốt hạn mức.
INTERVIEW_DEFAULT_QUESTIONS = 5
INTERVIEW_MAX_QUESTIONS = 10
INTERVIEW_DOCS_PER_QUESTION = 2
INTERVIEW_MAX_ANSWER_CHARS = 4000

# Đọc CV PDF (career_rag/pipeline.py): ít hơn ngần này ký tự (không tính khoảng trắng) trên
# toàn file thì coi là PDF không có lớp chữ (CV ảnh/scan, ngoài phạm vi) và báo lỗi. Một CV
# thật dù ngắn nhất cũng có tên, liên hệ, học vấn, kỹ năng nên vượt xa ngưỡng này.
CV_MIN_TEXT_CHARS = 100
# Trang có ít hơn ngần này ký tự thì cảnh báo "trang có thể là ảnh" (không chặn).
CV_MIN_PAGE_TEXT_CHARS = 20

LLM_CACHE_DIR = PROJECT_ROOT / ".cache" / "llm"


def read_bool_env(name: str, default: bool, environ: Mapping[str, str] | None = None) -> bool:
    """Đọc biến môi trường kiểu bật/tắt (1/0, true/false, yes/no, on/off); sai giá trị thì báo lỗi."""
    env = os.environ if environ is None else environ
    raw = (env.get(name) or "").strip().casefold()
    if not raw:
        return default
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    raise RuntimeError(f"{name} phải là 1/0 hoặc true/false, nhận {raw!r}.")


# Cache lần gọi mô hình có NỘI DUNG CÁ NHÂN (văn bản CV, câu trả lời phỏng vấn):
# - False (mặc định, áp cho app Streamlit): chỉ cache trong bộ nhớ tiến trình, không ghi đĩa.
# - True (bật khi chạy script đo ở evaluation/ hoặc scripts/, bằng LLM_DISK_CACHE_PERSONAL=1
#   trong môi trường): ghi .cache/llm/ như mọi lần gọi khác, để chạy lại cho đúng số liệu.
#   Chỉ dùng với CV persona tự soạn, không dùng với CV thật.
# Lần gọi không có nội dung cá nhân (trích kỹ năng từ JD, lộ trình, câu hỏi phỏng vấn,
# embedding) luôn cache đĩa.
LLM_DISK_CACHE_PERSONAL = read_bool_env("LLM_DISK_CACHE_PERSONAL", False)
# Số kết quả tối đa giữ trong cache bộ nhớ (bỏ mục cũ nhất khi đầy) để không phình RAM.
LLM_MEMORY_CACHE_MAX_ITEMS = 256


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
