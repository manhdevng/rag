"""Giao diện riêng của trang "Trò chuyện" theo bản thiết kế Claude Design.

Phần chung (nền gradient, thanh bên kính mờ, thẻ) nằm ở career_rag/ui/theme.py. Phần này dựng
bằng CSS trên các thành phần có sẵn của Streamlit:

- Tin nhắn trợ lý: thẻ trắng mờ (rgba(255,255,255,0.78)), bo 16px, avatar la bàn nền tối.
- Tin nhắn người dùng: bong bóng tối #1F2023 nằm bên phải, bo 18px (góc dưới phải 6px).
- Ô nhập: nền #1F2023, viền #444444, bo 24px, bóng đổ; nút đính kèm và nút gửi tròn 32px.
- Nút gợi ý (lập lộ trình, sửa CV, phỏng vấn…) dạng viên thuốc nền tối rgba(31,32,35,0.94),
  viền và chữ theo màu chức năng, để đọc được trên nền gradient và ăn nhập với ô nhập.

Không lấy các phần nằm ngoài phạm vi khóa luận: ghi âm giọng nói, tải ảnh (CV dạng ảnh không
được hỗ trợ). Bộ chọn CSS dựa trên data-testid và lớp `st-key-<key>` của Streamlit 1.67;
nâng Streamlit thì cần kiểm tra lại.
"""
from __future__ import annotations

from career_rag.ui import theme

#: Màu viên thuốc theo khóa nút (key của st.button): (màu chữ, màu viền) trên nền tối.
PILL_COLORS: dict[str, tuple[str, str]] = {
    "chat_act_learning_path_reinforce": ("#4ADE80", "#22C55E"),
    "chat_act_learning_path": ("#67C8E6", "#1EAEDB"),
    "chat_act_cv_suggestions": ("#A78BFA", "#8B5CF6"),
    "chat_act_interview": ("#F97316", "#F97316"),
    "chat_act_new_jd": ("#D1D5DB", "#9CA3AF"),
    "chat_act_stop": ("#F87171", "#EF4444"),
}

_BASE_CSS = f"""
/* ---- Tin nhắn ---- */
[data-testid="stChatMessage"] {{
  background: transparent !important;
  padding: 0 !important;
  gap: 12px;
  margin-bottom: 4px;
}}
[data-testid="stChatMessage"] [data-testid="stChatMessageContent"] {{
  box-sizing: border-box;
  padding: 16px 20px;
  border: 1px solid {theme.CARD_BORDER};
  border-radius: 16px;
  background: {theme.CARD_BG};
  backdrop-filter: blur(6px);
  -webkit-backdrop-filter: blur(6px);
  color: {theme.TEXT_BODY};
  font-size: 14.5px;
  line-height: 23px;
  min-width: 0;
}}
[data-testid="stChatMessage"] [data-testid="stChatMessageContent"] strong {{ color: {theme.TEXT_MAIN}; }}

/* Avatar tròn nền tối */
[data-testid="stChatMessage"] [data-testid^="stChatMessageAvatar"] {{
  width: 32px; height: 32px; border-radius: 999px;
  background: {theme.DARK_SURFACE}; color: #FFFFFF;
  border: 1px solid rgba(23,24,28,0.18);
}}
[data-testid="stChatMessage"] [data-testid^="stChatMessageAvatar"] [data-testid="stIconMaterial"],
[data-testid="stChatMessage"] [data-testid^="stChatMessageAvatar"] span {{ color: #FFFFFF !important; }}

/* Tin người dùng: nằm bên phải, bong bóng tối */
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]),
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]),
[data-testid="stChatMessage"].cr-user {{
  flex-direction: row-reverse;
}}
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) [data-testid="stChatMessageContent"],
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stChatMessageContent"] {{
  flex: 0 1 auto;
  max-width: 78%;
  margin-left: auto !important;
  margin-right: 0 !important;
  padding: 12px 16px;
  border: none;
  border-radius: 18px 18px 6px 18px;
  background: {theme.DARK_SURFACE};
  color: {theme.TEXT_ON_DARK};
}}
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) [data-testid="stChatMessageContent"] *,
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) [data-testid="stChatMessageContent"] * {{
  color: {theme.TEXT_ON_DARK};
}}

/* ---- Ô nhập ---- */
[data-testid="stChatInput"] > div {{
  background: {theme.DARK_SURFACE} !important;
  border: 1px solid #444444 !important;
  border-radius: 24px !important;
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.24);
  padding: 6px 8px !important;
  transition: border-color 0.3s ease, box-shadow 0.3s ease;
}}
[data-testid="stChatInput"] > div:focus-within {{
  border-color: #6B6B6B !important;
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.32);
}}
[data-testid="stChatInputTextArea"] {{
  color: {theme.TEXT_ON_DARK} !important;
  caret-color: {theme.TEXT_ON_DARK};
  font-size: 15px !important;
  background: transparent !important;
}}
[data-testid="stChatInputTextArea"]::placeholder {{ color: {theme.TEXT_ON_DARK_CAPTION} !important; }}
[data-testid="stChatInputTextArea"]::-webkit-scrollbar {{ width: 6px; }}
[data-testid="stChatInputTextArea"]::-webkit-scrollbar-track {{ background: transparent; }}
[data-testid="stChatInputTextArea"]::-webkit-scrollbar-thumb {{ background: #444444; border-radius: 3px; }}

/* Ẩn bộ đếm ký tự cho gọn */
[data-testid="stChatInput"] [data-testid="InputInstructions"] {{ display: none !important; }}

/* Nút đính kèm: tròn, xám, sáng lên khi rê chuột */
[data-testid="stChatInputFileUploadButton"] button,
[data-testid="stChatInputFileUploadButton"] {{
  border-radius: 9999px !important;
  color: {theme.TEXT_ON_DARK_CAPTION} !important;
}}
[data-testid="stChatInputFileUploadButton"]:hover {{
  background: rgba(75, 85, 99, 0.3) !important;
  color: #D1D5DB !important;
}}
/* File đã đính kèm hiện trong ô nhập */
[data-testid="stChatInput"] [data-testid="stChatInputFile"],
[data-testid="stChatInput"] [data-testid="stChatInputFile"] * {{ color: #D1D5DB !important; }}

/* Nút gửi: tròn 32px; có nội dung thì nền trắng, mũi tên tối */
[data-testid="stChatInputSubmitButton"] {{
  width: 32px !important;
  height: 32px !important;
  min-width: 32px !important;
  border-radius: 9999px !important;
  background: #FFFFFF !important;
  color: {theme.DARK_SURFACE} !important;
  transition: all 0.2s ease;
}}
[data-testid="stChatInputSubmitButton"]:hover:not(:disabled) {{ background: rgba(255, 255, 255, 0.8) !important; }}
[data-testid="stChatInputSubmitButton"]:disabled {{
  background: #2E3033 !important;
  color: #6B7280 !important;
}}
[data-testid="stChatInputSubmitButton"] svg {{ fill: currentColor !important; }}

/* ---- Nút gợi ý dạng viên thuốc nền tối ---- */
.st-key-chat_actions {{ gap: 0.4rem !important; flex-wrap: wrap; }}
.st-key-chat_actions button {{
  border-radius: 9999px !important;
  min-height: 32px !important;
  padding: 0.15rem 0.85rem !important;
  font-size: 0.85rem !important;
  font-weight: 500;
  background: rgba(31,32,35,0.94) !important;
  transition: all 0.2s ease;
}}
"""


def pill_css(key: str, colors: tuple[str, str]) -> str:
    """CSS cho một nút viên thuốc: chữ màu tươi, viền màu chức năng, nền tối sáng nhẹ khi rê chuột."""
    text, border = colors
    return f"""
.st-key-{key} button {{
  border: 1px solid {border}B3 !important;
  color: {text} !important;
}}
.st-key-{key} button p, .st-key-{key} button span {{ color: {text} !important; }}
.st-key-{key} button:hover {{
  background: #2A2C30 !important;
  border-color: {border} !important;
}}
"""


def chat_css() -> str:
    """Toàn bộ CSS của trang trò chuyện, bọc trong thẻ <style>."""
    pills = "".join(pill_css(key, colors) for key, colors in PILL_COLORS.items())
    return f"<style>{_BASE_CSS}{pills}</style>"
