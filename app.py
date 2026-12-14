"""Điểm vào của ứng dụng Streamlit: khung chung và hai trang.

- Trang "Trò chuyện" (views/chat.py, mặc định): dùng ứng dụng như một cuộc trò chuyện.
- Trang "Từng bước" (views/form.py): giao diện biểu mẫu bốn bước như trước.

Cả hai trang gọi cùng các hàm xử lý trong career_rag/, chỉ khác cách trình bày. File này chỉ dựng
khung: cấu hình trang, giao diện chung (ui/theme.py), cổng mật khẩu chung (ui/access.py), thông
báo quyền riêng tư, thanh bên (logo, điều hướng, nút cuộc trò chuyện mới).

Quyền riêng tư: CV chỉ nằm trong st.session_state của phiên, không ghi đĩa, không cache bằng
st.cache_data. st.cache_resource chỉ dùng cho tài nguyên chung (danh mục kỹ năng, kho học liệu).
Mọi lỗi hiển thị qua errors.to_user_message, không in traceback.
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from career_rag import config
from career_rag.ui import display, theme
from career_rag.ui.common import clear_session, render_password_gate

VIEWS_DIR = Path(__file__).resolve().parent / "views"


def main() -> None:
    st.set_page_config(
        page_title="AI hỗ trợ ứng tuyển & phát triển nghề nghiệp", page_icon=":material/explore:"
    )
    # Giao diện theo bản thiết kế (career_rag/ui/theme.py): nền gradient, thanh bên kính mờ.
    st.markdown(theme.base_css(), unsafe_allow_html=True)
    if not render_password_gate():
        return
    pages = [
        st.Page(VIEWS_DIR / "chat.py", title="Trò chuyện", icon=":material/chat_bubble:",
                default=True),
        st.Page(VIEWS_DIR / "form.py", title="Từng bước", icon=":material/format_list_bulleted:"),
    ]
    # Thanh điều hướng tự dựng trong thanh bên để logo nằm trên cùng như bản thiết kế.
    page = st.navigation(pages, position="hidden")
    with st.sidebar:
        st.markdown(theme.brand_html(), unsafe_allow_html=True)
        for item in pages:
            st.page_link(item)
        st.divider()
    with st.container(key="privacy_notice"):
        st.info(display.PRIVACY_NOTICE)
    page.run()
    # Phần cuối thanh bên vẽ sau trang, để nằm dưới các điều chỉnh riêng của từng trang.
    with st.sidebar:
        st.button("Cuộc trò chuyện mới", on_click=clear_session, icon=":material/add:",
                  help="Xóa CV, JD, mọi kết quả và cuộc trò chuyện trong phiên này",
                  key="btn_clear_session")
        st.markdown(theme.footer_html(config.LLM_PROVIDER), unsafe_allow_html=True)


main()
