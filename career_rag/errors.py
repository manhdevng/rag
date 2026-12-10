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


MISSING_KEY_MESSAGE = (
    "Chưa cấu hình khóa API cho mô hình ngôn ngữ ({detail}). "
    "Hãy thêm khóa vào file .env (khi chạy máy cá nhân) hoặc mục Secrets (khi chạy trên "
    "Streamlit Cloud) rồi tải lại trang."
)
KB_NOT_READY_MESSAGE = (
    "Kho học liệu chưa sẵn sàng nên chưa thể gợi ý học liệu có dẫn nguồn ({detail}). "
    "Người quản trị cần chạy: python scripts/ingest_learning.py"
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
GENERIC_MESSAGE = "Đã xảy ra lỗi khi xử lý ({kind}). Vui lòng thử lại sau."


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
        raise KnowledgeBaseNotReadyError(KB_NOT_READY_MESSAGE.format(detail=exc)) from exc
    if count == 0:
        raise KnowledgeBaseNotReadyError(KB_NOT_READY_MESSAGE.format(detail="kho không có tài liệu nào"))


def to_user_message(exc: BaseException) -> str:
    """Thông báo tiếng Việt cho một lỗi bất kỳ, an toàn để hiển thị.

    Lỗi lạ chỉ hiện tên loại lỗi, không hiện nội dung (có thể chứa khóa API, đường dẫn, CV).
    """
    if isinstance(exc, UserFacingError):
        return str(exc)
    from career_rag.rag.store import KnowledgeBaseError

    if isinstance(exc, KnowledgeBaseError):
        return KB_NOT_READY_MESSAGE.format(detail=exc)
    return GENERIC_MESSAGE.format(kind=type(exc).__name__)
