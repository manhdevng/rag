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
# Danh sách kỹ năng mà lộ trình (bật RAG) không tìm được học liệu trong kho, gộp theo kỹ năng và
# vị trí, để sinh viên bổ sung kho sau (career_rag/rag/kb_gaps.py). Không chứa dữ liệu cá nhân;
# nằm trong .gitignore vì là nhật ký sử dụng, không phải dữ liệu sinh lại được.
KB_GAPS_PATH = DATA_DIR / "kb" / "kb_gaps.csv"
KB_GAPS_MAX_WEB_CANDIDATES = 3
# Học liệu cho kho tri thức (ADR 0001 mục 3.4): mỗi vị trí một file <mã vị trí>.csv.
RAW_LEARNING_DIR = DATA_DIR / "raw" / "learning"
# File học liệu bổ sung: tên bắt đầu bằng tiền tố này, có cột `position` (rag/learning_io.py).
LEARNING_SUPPLEMENT_PREFIX = "bo_sung_"
# Tên collection Chroma chứa học liệu; đổi EMBEDDING_MODEL thì phải nạp lại kho.
CHROMA_COLLECTION = "learning_resources"
# Nơi đặt kho học liệu (ADR 0005): "chroma" (thư mục CHROMA_DIR trên máy) hoặc "supabase"
# (Postgres + pgvector, dùng khi deploy để kho không mất mỗi lần Streamlit Cloud khởi động lại).
KB_BACKEND = os.getenv("KB_BACKEND", "chroma").strip().lower()
KB_BACKENDS = ("chroma", "supabase")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
# Khóa publishable: app chỉ ĐỌC kho (RLS chặn ghi). Khóa secret: chỉ script nạp kho dùng.
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()
SUPABASE_SECRET_KEY = os.getenv("SUPABASE_SECRET_KEY", "").strip()
SUPABASE_TABLE = "learning_resources"
SUPABASE_MATCH_FUNCTION = "match_learning_resources"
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
# Độ dài tối đa (ký tự) của phần CV (mục Dự án / Kinh nghiệm / Hoạt động, đã lược liên hệ) đưa
# vào prompt sinh câu hỏi phỏng vấn; dài hơn thì cắt theo dòng và ghi metadata.
INTERVIEW_MAX_CV_CHARS = 4000

# Đọc CV PDF (career_rag/pipeline.py): ít hơn ngần này ký tự (không tính khoảng trắng) trên
# toàn file thì coi là PDF không có lớp chữ (CV ảnh/scan, ngoài phạm vi) và báo lỗi. Một CV
# thật dù ngắn nhất cũng có tên, liên hệ, học vấn, kỹ năng nên vượt xa ngưỡng này.
CV_MIN_TEXT_CHARS = 100
# Trang có ít hơn ngần này ký tự thì cảnh báo "trang có thể là ảnh" (không chặn).
CV_MIN_PAGE_TEXT_CHARS = 20

# Lấy JD từ link tin tuyển dụng (career_rag/extraction/jd_fetch.py). Chỉ tải đúng trang người
# dùng dán, một lần; không crawl (ADR 0001). User-Agent là tên client chung chung, trung thực,
# không giả trình duyệt. Giới hạn để một trang lạ không làm treo app hay phình RAM trên
# Streamlit Community Cloud.
JD_FETCH_USER_AGENT = "career-rag-demo/1.0"
JD_FETCH_TIMEOUT_SECONDS = 10.0
JD_FETCH_MAX_REDIRECTS = 3
JD_FETCH_MAX_BYTES = 2 * 1024 * 1024
# Chỉ nhận cổng mặc định của http/https: giảm rủi ro dùng app để dò dịch vụ ở cổng lạ.
JD_FETCH_ALLOWED_PORTS = (80, 443)
# Văn bản (không tính khoảng trắng) ít hơn ngần này thì coi là không lấy được nội dung JD
# (trang cần JavaScript, trang đăng nhập, trang lỗi...).
JD_FETCH_MIN_TEXT_CHARS = 150
# Văn bản trang đưa cho mô hình tách phần JD tối đa ngần này ký tự (phần sau bị cắt, có ghi chú).
JD_FETCH_MAX_PAGE_CHARS = 15000

# Nhận diện vị trí từ JD (career_rag/extraction/position_detect.py): số đoạn đầu JD đưa cho mô
# hình và số kỹ năng tiêu biểu mỗi vị trí trong danh mục liệt kê trong prompt.
POSITION_DETECT_MAX_JD_CHARS = 6000
POSITION_DETECT_SKILLS_PER_POSITION = 12
# Đường lui bằng luật khi không gọi được mô hình: vị trí dẫn đầu phải có ít nhất ngần này kỹ
# năng của danh mục xuất hiện trong JD, và gấp ít nhất POSITION_RULE_MIN_RATIO lần vị trí thứ hai.
# Phép so "gấp" chỉ tính kỹ năng riêng (gắn đúng một vị trí), và vị trí dẫn đầu phải có ít nhất
# POSITION_RULE_MIN_EXCLUSIVE kỹ năng riêng: kỹ năng dùng chung (SQL, Tiếng Anh, kỹ năng mềm)
# không giúp phân biệt vị trí.
POSITION_RULE_MIN_SKILLS = 3
POSITION_RULE_MIN_EXCLUSIVE = 2
POSITION_RULE_MIN_RATIO = 2.0

# Cảnh báo JD có quá ít kỹ năng (career_rag/pipeline.py): số yêu cầu kỹ năng tách được (sau
# chuẩn hóa, tức số kỹ năng đi vào bảng khoảng cách) nhỏ hơn ngần này thì cảnh báo ở bước 2 rằng
# mức phù hợp chỉ tính trên vài kỹ năng nên kém tin cậy. Áp dụng cho mọi vị trí.
JD_MIN_SKILLS_WARNING = 4

LLM_CACHE_DIR = PROJECT_ROOT / ".cache" / "llm"

# Tìm học liệu bằng tìm kiếm web khi kho không có (career_rag/rag/web_search.py, dùng trong lộ trình
# học bật RAG). Nhà cung cấp chọn bằng WEB_SEARCH_PROVIDER: "tavily" hoặc "none" (mặc định, tắt).
# Thiếu khóa hoặc "none" thì tính năng tắt, lộ trình chạy như trước. Không in khóa ra đâu cả.
WEB_SEARCH_PROVIDER = os.getenv("WEB_SEARCH_PROVIDER", "none").strip().lower() or "none"
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
TAVILY_SEARCH_URL = "https://api.tavily.com/search"
# Số kỹ năng (không có học liệu trong kho) được tìm trên web cho MỘT lộ trình, và số kết quả giữ
# lại cho mỗi kỹ năng: giới hạn hạn mức tìm kiếm và độ dài prompt.
WEB_SEARCH_MAX_SKILLS = 5
WEB_SEARCH_RESULTS_PER_SKILL = 3
WEB_SEARCH_TIMEOUT_SECONDS = 10.0
# Đoạn trích (snippet) của mỗi kết quả đưa vào prompt và hiển thị tối đa ngần này ký tự.
WEB_SEARCH_SNIPPET_CHARS = 300
# Kết quả tìm kiếm không chứa dữ liệu cá nhân (truy vấn chỉ gồm tên kỹ năng và tên vị trí) nên cache
# đĩa để tiết kiệm hạn mức.
WEB_SEARCH_CACHE_DIR = PROJECT_ROOT / ".cache" / "web_search"
# Tên miền trang tuyển dụng và mạng xã hội rõ ràng không phải học liệu: kết quả thuộc các tên miền
# này (kể cả tên miền con) bị bỏ.
WEB_SEARCH_BLOCKED_DOMAINS: tuple[str, ...] = (
    "topcv.vn", "itviec.com", "vietnamworks.com", "careerviet.vn", "careerlink.vn",
    "timviecnhanh.com", "vieclam24h.vn", "glints.com", "indeed.com", "glassdoor.com",
    "linkedin.com", "facebook.com", "instagram.com", "tiktok.com", "twitter.com", "x.com",
    "threads.net", "pinterest.com",
)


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


#: Mật khẩu chung để vào app (quyết định 13/12/2026, không phải tài khoản hay phân quyền).
#: Để trống thì app không hỏi mật khẩu (chạy trên máy). Khi deploy đặt trong Secrets của
#: Streamlit Community Cloud; khóa ở cấp gốc của Secrets cũng được đưa vào biến môi trường.
APP_PASSWORD = os.getenv("APP_PASSWORD", "")
#: Số lần nhập sai liên tiếp trong một phiên trước khi phải chờ, và thời gian chờ (giây).
APP_PASSWORD_MAX_ATTEMPTS = 5
APP_PASSWORD_LOCK_SECONDS = 30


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
