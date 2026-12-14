"""Phần dùng chung của các trang Streamlit (trang trò chuyện và trang từng bước).

- Tài nguyên dùng chung giữa mọi phiên (danh mục kỹ năng, kỹ năng gần, kho học liệu) bọc bằng
  st.cache_resource. Không bao giờ cache dữ liệu cá nhân (CV, JD, câu trả lời) ở đây.
- show_error: hiện lỗi tiếng Việt an toàn, log chỉ ghi tên loại lỗi.
- clear_session: xóa toàn bộ dữ liệu phiên (CV, JD, kết quả, cuộc trò chuyện) và cache bộ nhớ
  của lần gọi mô hình có nội dung cá nhân; giữ cờ đã nhập mật khẩu (ui/access.py).
- render_password_gate: ô mật khẩu chung (quyết định 13/12/2026).
"""
from __future__ import annotations

import logging

import streamlit as st

from career_rag import errors, llm
from career_rag.ui import access, service, theme

logger = logging.getLogger(__name__)

#: Khóa phiên đổi giá trị sau mỗi lần xóa dữ liệu, để ô tải file trở về trống.
UPLOAD_NONCE = "upload_nonce"


@st.cache_resource(show_spinner=False)
def get_taxonomy():
    return service.load_app_taxonomy()


@st.cache_resource(show_spinner=False)
def get_related_skills():
    return service.load_app_related_skills(get_taxonomy())


@st.cache_resource(show_spinner=False)
def get_prerequisites():
    return service.prerequisites_from_taxonomy(get_taxonomy())


@st.cache_resource(show_spinner=False)
def get_collection():
    return service.open_knowledge_base()


def log_error(exc: BaseException, what: str = "xử lý yêu cầu") -> None:
    """Log tên loại lỗi và phân loại (không ghi nội dung, vì có thể chứa CV)."""
    logger.warning(
        "Lỗi khi %s: %s (phân loại: %s)",
        what, type(exc).__name__, errors.classify_provider_error(exc) or "khác",
    )


def show_error(exc: BaseException) -> None:
    """Hiện lỗi tiếng Việt an toàn; không in traceback."""
    log_error(exc)
    st.error(errors.to_user_message(exc))


def clear_session() -> None:
    """Xóa CV, JD, mọi kết quả và cuộc trò chuyện khỏi phiên, cùng cache bộ nhớ có dữ liệu cá nhân."""
    nonce = st.session_state.get(UPLOAD_NONCE, 0)
    kept = {key: st.session_state[key] for key in access.PRESERVED_KEYS if key in st.session_state}
    st.session_state.clear()
    st.session_state.update(kept)  # không bắt nhập lại mật khẩu sau khi xóa dữ liệu phiên
    st.session_state[UPLOAD_NONCE] = nonce + 1
    llm.clear_memory_cache()


def render_password_gate() -> bool:
    """Hiện ô mật khẩu chung nếu cổng bật và phiên chưa vào; trả True khi được dùng app."""
    if access.is_authenticated(st.session_state):
        return True
    # Thẻ trắng giữa trang theo bản thiết kế (CSS ở ui/theme.py, khóa password_gate_card).
    with st.container(key="password_gate_card"):
        st.markdown(theme.gate_header_html(), unsafe_allow_html=True)
        # clear_on_submit: ô mật khẩu được xóa sau mỗi lần gửi, không giữ mật khẩu trong phiên.
        with st.form("password_gate", clear_on_submit=True):
            entered = st.text_input("Mật khẩu truy cập", type="password")
            submitted = st.form_submit_button("Vào ứng dụng", type="primary")
        if submitted:
            result = access.try_password(st.session_state, entered)
            if result.ok:
                st.rerun()
            st.error(result.message)
    st.markdown(
        '<p class="cr-gate-note">CV và JD bạn gửi chỉ được giữ trong phiên làm việc này và sẽ mất '
        "khi đóng tab.</p>",
        unsafe_allow_html=True,
    )
    return False
