"""Lỗi hiển thị được cho người dùng (tiếng Việt) và các bước kiểm tra trước khi chạy.

Giao diện chỉ cần bắt `UserFacingError` rồi hiện `str(exc)`; lỗi khác đi qua
`to_user_message()` để không lộ traceback hay khóa API ra màn hình.

Module chỉ định nghĩa lỗi và kiểm tra điều kiện; không đọc CV, không gọi mô hình.
"""
from __future__ import annotations

from typing import Any

from career_rag import config


class UserFacingError(Exception):
    """Lỗi có thông báo tiếng Việt, hiển thị nguyên văn cho người dùng được."""


class MissingAPIKeyError(UserFacingError):
    """Thiếu khóa API cho nhà cung cấp mô hình đang cấu hình (hoặc cho embedding)."""


class KnowledgeBaseNotReadyError(UserFacingError):
    """Kho học liệu chưa nạp, rỗng, hoặc nạp bằng embedding model khác cấu hình."""


class TaxonomyNotReadyError(UserFacingError):
    """Danh mục kỹ năng (skill_taxonomy.csv) chưa sinh hoặc không hợp lệ."""


class InvalidPDFError(UserFacingError):
    """File tải lên không mở được như một PDF."""


class PDFNoTextError(UserFacingError):
    """PDF không có (hoặc gần như không có) lớp chữ: thường là CV dạng ảnh/scan."""


class EmptyCVError(UserFacingError):
    """Văn bản CV rỗng."""


class EmptyJDError(UserFacingError):
    """Mô tả công việc rỗng."""


class UnsupportedPositionError(UserFacingError):
    """Mã vị trí không có trong danh mục kỹ năng."""


class JDFetchError(UserFacingError):
    """Không lấy được nội dung JD từ link người dùng dán (link sai, bị chặn, trang lỗi...)."""


class WebSearchError(UserFacingError):
    """Tìm kiếm web lỗi (mạng, hạn mức, cấu hình). Lộ trình bắt lỗi này và bỏ qua phần tìm web."""


MISSING_KEY_MESSAGE = (
    "Chưa cấu hình khóa API cho mô hình ngôn ngữ ({detail}). "
    "Hãy thêm khóa vào file .env (khi chạy máy cá nhân) hoặc mục Secrets (khi chạy trên "
    "Streamlit Cloud) rồi tải lại trang."
)
# Không chèn chi tiết của KnowledgeBaseError vào thông báo: chi tiết đó có đường dẫn tuyệt đối
# config.CHROMA_DIR trên máy chủ. Chi tiết vẫn nằm ở ngoại lệ gốc (__cause__) cho người phát triển.
KB_NOT_READY_MESSAGE = (
    "Kho học liệu chưa được nạp hoặc chưa sẵn sàng nên chưa thể gợi ý học liệu có dẫn nguồn. "
    "Người quản trị cần chạy: python scripts/ingest_learning.py"
)
KB_EMPTY_MESSAGE = (
    "Kho học liệu chưa có tài liệu nào nên chưa thể gợi ý học liệu có dẫn nguồn. "
    "Người quản trị cần chạy: python scripts/ingest_learning.py"
)
TAXONOMY_NOT_READY_MESSAGE = (
    "Danh mục kỹ năng chưa sẵn sàng nên chưa thể phân tích. "
    "Người quản trị cần chạy: python scripts/build_skill_taxonomy.py"
)
PDF_NO_TEXT_MESSAGE = (
    "Không đọc được chữ trong file PDF này. Có thể đây là CV dạng ảnh hoặc bản scan; "
    "ứng dụng chỉ hỗ trợ PDF có lớp chữ (xuất từ Word, Google Docs, Canva...). "
    "Hãy xuất lại CV ra PDF từ file gốc rồi tải lên lại."
)
INVALID_PDF_MESSAGE = "Không mở được file này dưới dạng PDF. Hãy kiểm tra lại file CV ({detail})."
EMPTY_CV_MESSAGE = "CV đang trống. Hãy tải lên file PDF hoặc dán nội dung CV."
EMPTY_JD_MESSAGE = "Mô tả công việc đang trống. Hãy dán nội dung tin tuyển dụng vào ô JD."
UNSUPPORTED_POSITION_MESSAGE = (
    "Vị trí '{position}' chưa được hỗ trợ. Các vị trí hiện có: {known}."
)
MISSING_CUSTOM_POSITION_MESSAGE = (
    "Bạn đã chọn \"Vị trí khác…\" nhưng chưa nhập tên vị trí. Hãy nhập tên vị trí muốn ứng tuyển."
)
GENERIC_MESSAGE = "Đã xảy ra lỗi khi xử lý ({kind}). Vui lòng thử lại sau."

# Lấy JD từ link (career_rag/extraction/jd_fetch.py). Mọi thông báo đều kết thúc bằng lời mời
# dán văn bản JD, vì đó luôn là cách thay thế chắc chắn.
PASTE_JD_HINT = (
    "Bạn có thể mở tin tuyển dụng trên trình duyệt, sao chép phần mô tả công việc rồi chọn "
    "\"Dán văn bản JD\" để dán vào."
)
JD_URL_INVALID_MESSAGE = (
    "Link chưa hợp lệ: cần một địa chỉ đầy đủ bắt đầu bằng http:// hoặc https://. " + PASTE_JD_HINT
)
JD_URL_BLOCKED_MESSAGE = (
    "Không thể lấy nội dung từ link này ({reason}). Ứng dụng chỉ tải trang công khai trên "
    "Internet. " + PASTE_JD_HINT
)
JD_URL_DNS_MESSAGE = "Không tìm thấy tên miền của link này. Hãy kiểm tra lại link. " + PASTE_JD_HINT
JD_FETCH_FORBIDDEN_MESSAGE = (
    "Trang tuyển dụng từ chối cho ứng dụng truy cập (mã {status}). Nhiều trang chặn công cụ tự "
    "động; ứng dụng không tìm cách vượt qua. " + PASTE_JD_HINT
)
JD_FETCH_HTTP_MESSAGE = "Trang trả về lỗi (mã {status}) nên không lấy được nội dung. " + PASTE_JD_HINT
JD_FETCH_TOO_MANY_REDIRECTS_MESSAGE = (
    "Link chuyển hướng quá nhiều lần nên ứng dụng dừng lại. " + PASTE_JD_HINT
)
JD_FETCH_TIMEOUT_MESSAGE = (
    "Trang phản hồi quá chậm (quá {seconds:g} giây) nên ứng dụng dừng tải. " + PASTE_JD_HINT
)
JD_FETCH_NETWORK_MESSAGE = "Không kết nối được tới trang ({kind}). " + PASTE_JD_HINT
JD_FETCH_TOO_LARGE_MESSAGE = (
    "Trang quá lớn (hơn {limit_mb:g} MB) nên ứng dụng không tải. " + PASTE_JD_HINT
)
JD_FETCH_NOT_HTML_MESSAGE = (
    "Link không trỏ tới một trang web dạng văn bản (loại nội dung: {content_type}). "
    "Ứng dụng chưa đọc được file PDF hay ảnh từ link. " + PASTE_JD_HINT
)
JD_FETCH_NO_CONTENT_MESSAGE = (
    "Không tìm thấy nội dung mô tả công việc trên trang này. Có thể trang cần JavaScript hoặc "
    "đăng nhập mới hiện nội dung, hoặc link không phải một tin tuyển dụng. " + PASTE_JD_HINT
)
JD_FETCH_NEEDS_MODEL_MESSAGE = (
    "Trang này không có dữ liệu tin tuyển dụng có cấu trúc, cần mô hình ngôn ngữ để tách phần "
    "mô tả công việc nhưng {reason}. " + PASTE_JD_HINT
)

# Tìm kiếm web (career_rag/rag/web_search.py). Thông báo không bao giờ chứa khóa API hay nội dung
# trả về của nhà cung cấp.
WEB_SEARCH_UNKNOWN_PROVIDER_MESSAGE = (
    "WEB_SEARCH_PROVIDER chỉ nhận 'tavily' hoặc 'none', nhận {provider!r}; tìm kiếm web đang tắt."
)
WEB_SEARCH_HTTP_MESSAGE = "Dịch vụ tìm kiếm web trả về lỗi (mã {status})."
WEB_SEARCH_QUOTA_MESSAGE = "Dịch vụ tìm kiếm web từ chối yêu cầu (mã {status}), có thể do hết hạn mức hoặc khóa sai."
WEB_SEARCH_NETWORK_MESSAGE = "Không kết nối được dịch vụ tìm kiếm web ({kind})."
WEB_SEARCH_BAD_RESPONSE_MESSAGE = "Dịch vụ tìm kiếm web trả về dữ liệu không đọc được."


def check_api_key() -> None:
    """Báo MissingAPIKeyError nếu thiếu khóa cho LLM_PROVIDER hiện tại."""
    try:
        config.require_api_key()
    except RuntimeError as exc:
        raise MissingAPIKeyError(MISSING_KEY_MESSAGE.format(detail=exc)) from exc


def check_embedding_key() -> None:
    """Báo MissingAPIKeyError nếu thiếu khóa Google dùng cho embedding (bắt buộc với RAG)."""
    try:
        config.require_embedding_key()
    except RuntimeError as exc:
        raise MissingAPIKeyError(MISSING_KEY_MESSAGE.format(detail=exc)) from exc


def check_knowledge_base(collection: Any = None) -> None:
    """Báo KnowledgeBaseNotReadyError nếu kho học liệu chưa nạp hoặc rỗng.

    `collection` truyền vào để test; mặc định mở kho tại config.CHROMA_DIR (không tạo mới).
    """
    from career_rag.rag.store import KnowledgeBaseError, open_collection

    try:
        collection = collection if collection is not None else open_collection(create=False)
        count = collection.count()
    except KnowledgeBaseError as exc:
        raise KnowledgeBaseNotReadyError(KB_NOT_READY_MESSAGE) from exc
    if count == 0:
        raise KnowledgeBaseNotReadyError(KB_EMPTY_MESSAGE)


def to_user_message(exc: BaseException) -> str:
    """Thông báo tiếng Việt cho một lỗi bất kỳ, an toàn để hiển thị.

    Lỗi lạ chỉ hiện tên loại lỗi, không hiện nội dung (có thể chứa khóa API, đường dẫn, CV).
    Lỗi kho học liệu hiện thông báo chung, không hiện đường dẫn kho trên máy chủ.
    """
    if isinstance(exc, UserFacingError):
        return str(exc)
    from career_rag.rag.store import KnowledgeBaseError

    if isinstance(exc, KnowledgeBaseError):
        return KB_NOT_READY_MESSAGE
    kind = classify_provider_error(exc)
    if kind is not None:
        return PROVIDER_ERROR_MESSAGES[kind]
    return GENERIC_MESSAGE.format(kind=type(exc).__name__)


# ---------------------------------------------------------------- lỗi từ nhà cung cấp mô hình

PROVIDER_RATE_LIMIT = "rate_limit"
PROVIDER_UNAVAILABLE = "unavailable"
PROVIDER_TIMEOUT = "timeout"
PROVIDER_AUTH = "auth"

PROVIDER_ERROR_MESSAGES: dict[str, str] = {
    PROVIDER_RATE_LIMIT: (
        "Nhà cung cấp mô hình đang giới hạn số lượt gọi (tạm hết hạn mức). Vui lòng đợi khoảng "
        "1 phút rồi thử lại. Nếu vẫn lỗi, có thể đã hết hạn mức trong ngày của gói miễn phí."
    ),
    PROVIDER_UNAVAILABLE: (
        "Máy chủ mô hình đang quá tải hoặc tạm thời không phản hồi. Vui lòng thử lại sau ít phút."
    ),
    PROVIDER_TIMEOUT: "Mô hình phản hồi quá lâu nên yêu cầu bị dừng. Vui lòng thử lại.",
    PROVIDER_AUTH: (
        "Khóa API của nhà cung cấp mô hình không hợp lệ hoặc không có quyền. Hãy kiểm tra khóa "
        "trong file .env (hoặc Secrets khi deploy) rồi khởi động lại ứng dụng."
    ),
}

_STATUS_KINDS: dict[int, str] = {
    429: PROVIDER_RATE_LIMIT,
    500: PROVIDER_UNAVAILABLE,
    502: PROVIDER_UNAVAILABLE,
    503: PROVIDER_UNAVAILABLE,
    504: PROVIDER_TIMEOUT,
    401: PROVIDER_AUTH,
    403: PROVIDER_AUTH,
}
# Dấu hiệu trong nội dung lỗi (chỉ dùng để phân loại, KHÔNG BAO GIỜ hiển thị nội dung lỗi).
# Thứ tự quan trọng: kiểm hạn mức trước, vì thông báo 429 của Google có cả chữ "quota" lẫn mã.
_TEXT_MARKERS: tuple[tuple[str, str], ...] = (
    ("resource_exhausted", PROVIDER_RATE_LIMIT),
    ("rate limit", PROVIDER_RATE_LIMIT),
    ("ratelimit", PROVIDER_RATE_LIMIT),
    ("quota", PROVIDER_RATE_LIMIT),
    ("unavailable", PROVIDER_UNAVAILABLE),
    ("overloaded", PROVIDER_UNAVAILABLE),
    ("deadline_exceeded", PROVIDER_TIMEOUT),
    ("timed out", PROVIDER_TIMEOUT),
    ("api_key_invalid", PROVIDER_AUTH),
    ("api key not valid", PROVIDER_AUTH),
    ("permission_denied", PROVIDER_AUTH),
    ("invalid_api_key", PROVIDER_AUTH),
)
_MAX_CHAIN = 6


def _status_of(exc: BaseException) -> int | None:
    for attr in ("status_code", "code", "status"):
        value = getattr(exc, attr, None)
        if isinstance(value, int) and 100 <= value <= 599:
            return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


def classify_provider_error(exc: BaseException) -> str | None:
    """Phân loại lỗi gọi API mô hình (Google, OpenAI) thành hạn mức / quá tải / quá giờ / khóa.

    Đi dọc chuỗi __cause__/__context__ (LangChain thường bọc lỗi gốc của SDK). Không import thư
    viện của nhà cung cấp: chỉ dựa vào mã HTTP, tên loại lỗi và vài dấu hiệu trong nội dung lỗi.
    Trả None nếu không nhận ra, để to_user_message dùng thông báo chung.
    """
    seen: set[int] = set()
    current: BaseException | None = exc
    for _ in range(_MAX_CHAIN):
        if current is None or id(current) in seen:
            break
        seen.add(id(current))
        status = _status_of(current)
        if status in _STATUS_KINDS:
            return _STATUS_KINDS[status]
        name = type(current).__name__.lower()
        if isinstance(current, TimeoutError) or "timeout" in name:
            return PROVIDER_TIMEOUT
        if "ratelimit" in name:
            return PROVIDER_RATE_LIMIT
        text = str(current).lower()
        for marker, kind in _TEXT_MARKERS:
            if marker in text:
                return kind
        current = current.__cause__ or current.__context__
    return None
