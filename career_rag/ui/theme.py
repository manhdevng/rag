"""Giao diện chung của app theo bản thiết kế Claude Design (docs/design/he_thong_giao_dien.md).

Phong cách: nền gradient sáng (cam → hồng → xanh nhạt), thẻ trắng mờ, thanh bên kính mờ tối,
ô nhập tối. Chữ tiêu đề Space Grotesk, chữ nội dung Inter (khai báo font trong
.streamlit/config.toml, trình duyệt tải từ Google Fonts; không thêm thư viện Python nào).

Phần này chỉ là CSS và vài đoạn HTML tĩnh dựng trên thành phần có sẵn của Streamlit. Bộ chọn dựa
trên data-testid và lớp `st-key-<key>` của Streamlit 1.67; nâng Streamlit thì cần kiểm tra lại.
Mọi chữ do người dùng đưa vào (tên JD…) đều được escape trước khi chèn vào HTML.
"""
from __future__ import annotations

import html
from dataclasses import dataclass

from career_rag.ui import chat_flow as flow

# ---------------------------------------------------------------- token màu

PAGE_GRADIENT = (
    "radial-gradient(125% 125% at 50% 101%, rgba(245,87,2,1) 10.5%, rgba(245,120,2,1) 16%, "
    "rgba(245,140,2,1) 17.5%, rgba(245,170,100,1) 25%, rgba(238,174,202,1) 40%, "
    "rgba(202,179,214,1) 65%, rgba(148,201,233,1) 100%)"
)
CARD_BG = "rgba(255,255,255,0.78)"
CARD_BORDER = "rgba(23,24,28,0.12)"
INSET_BG = "rgba(23,24,28,0.06)"
DARK_SURFACE = "#1F2023"

TEXT_MAIN = "#17181C"
TEXT_BODY = "#26282E"
TEXT_MUTED = "#3A3C43"
TEXT_CAPTION = "#4A4C53"
TEXT_ON_DARK = "#ECEDEE"
TEXT_ON_DARK_MUTED = "#B6BAC2"
TEXT_ON_DARK_CAPTION = "#9CA3AF"

#: Màu nhấn theo chức năng: (bản đậm trên nền sáng, bản tươi trên nền tối).
ACCENT_PATH = ("#155E75", "#67C8E6")
ACCENT_CV = ("#6D28D9", "#A78BFA")
ACCENT_INTERVIEW = ("#9A3412", "#F97316")
ACCENT_OK = ("#166534", "#4ADE80")
ACCENT_ERROR = ("#B91C1C", "#F87171")
ACCENT_WARN = ("#92400E", "#FBBF24")

# Biểu tượng la bàn (avatar trợ lý, logo) vẽ bằng SVG, không cần tải ảnh.
COMPASS_SVG = (
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="9"></circle><path d="m15.5 8.5-2.1 4.9-4.9 2.1 2.1-4.9z"></path></svg>'
)
LOCK_SVG = (
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<rect x="4" y="11" width="16" height="10" rx="2"></rect><path d="M8 11V7a4 4 0 0 1 8 0v4"></path></svg>'
)

AVATAR_USER = ":material/person:"
AVATAR_ASSISTANT = ":material/explore:"

APP_NAME = "Trợ lý ứng tuyển"
APP_SUBTITLE = "Khóa luận tốt nghiệp"

PROVIDER_LABELS = {"google": "Google Gemini", "openai": "OpenAI"}


# ---------------------------------------------------------------- thanh trạng thái

#: Nhãn bước theo trạng thái của luồng trò chuyện (career_rag/ui/chat_flow.py).
STAGE_LABELS = {
    flow.STAGE_NEED_CV: "Bước 1/4 · Chờ CV",
    flow.STAGE_NEED_JD: "Bước 2/4 · Chờ JD",
    flow.STAGE_READY: "Bước 3/4 · Đã phân tích",
    flow.STAGE_INTERVIEW: "Bước 4/4 · Phỏng vấn thử",
}

TONE_STEP = "step"
TONE_OK = "ok"
TONE_NEUTRAL = "neutral"
TONE_OFF = "off"

JD_LABEL_MAX = 48


@dataclass(frozen=True)
class StatusItem:
    name: str  # "" với viên thuốc chỉ báo bước
    value: str
    tone: str


def status_items(stage: str, has_cv: bool, jd_label: str | None, use_rag: bool) -> list[StatusItem]:
    """Các viên thuốc trạng thái: bước hiện tại, CV, JD, RAG (dùng ở đầu trang và thanh bên)."""
    jd_value = "chưa có"
    if jd_label is not None:
        jd_value = (jd_label.strip() or "đã nhận")
        if len(jd_value) > JD_LABEL_MAX:
            jd_value = jd_value[: JD_LABEL_MAX - 1].rstrip() + "…"
    return [
        StatusItem("", STAGE_LABELS.get(stage, STAGE_LABELS[flow.STAGE_NEED_CV]), TONE_STEP),
        StatusItem("CV", "đã nhận" if has_cv else "chưa có", TONE_OK if has_cv else TONE_NEUTRAL),
        StatusItem("JD", jd_value, TONE_NEUTRAL),
        StatusItem("RAG", "bật" if use_rag else "tắt", TONE_OK if use_rag else TONE_OFF),
    ]


def status_bar_html(items: list[StatusItem]) -> str:
    """Hàng viên thuốc trên nền sáng, đặt ở đầu luồng trò chuyện."""
    pills = []
    for item in items:
        text = html.escape(f"{item.name}: {item.value}" if item.name else item.value)
        pills.append(f'<span class="cr-pill cr-pill--{item.tone}">{text}</span>')
    return f'<div class="cr-statusbar">{"".join(pills)}</div>'


def sidebar_status_html(items: list[StatusItem]) -> str:
    """Khối trạng thái trong thanh bên tối: viên thuốc bước + bảng CV / JD / RAG."""
    step = next((item for item in items if not item.name), None)
    rows = "".join(
        f'<div class="cr-side-row"><span>{html.escape(item.name)}</span>'
        f'<span class="cr-side-val cr-side-val--{item.tone}">{html.escape(item.value)}</span></div>'
        for item in items if item.name
    )
    head = f'<p class="cr-side-step">{html.escape(step.value)}</p>' if step else ""
    return f'<div class="cr-side-status">{head}{rows}</div>'


def brand_html() -> str:
    """Logo và tên ứng dụng ở đầu thanh bên."""
    return (
        '<div class="cr-brand"><div class="cr-brand-icon">' + COMPASS_SVG + "</div>"
        f'<div><p class="cr-brand-name">{APP_NAME}</p>'
        f'<p class="cr-brand-sub">{APP_SUBTITLE}</p></div></div>'
    )


def gate_header_html() -> str:
    """Phần đầu thẻ cổng mật khẩu."""
    return (
        '<div class="cr-gate-head"><div class="cr-gate-icon">' + LOCK_SVG + "</div>"
        f'<div><h1 class="cr-gate-title">{APP_NAME}</h1>'
        f'<p class="cr-gate-sub">{APP_SUBTITLE} · bản demo</p></div></div>'
        '<p class="cr-gate-text">Nhập mật khẩu chung để vào ứng dụng. Không cần đăng ký tài khoản.</p>'
    )


def footer_html(provider: str) -> str:
    label = PROVIDER_LABELS.get(provider, provider)
    return (
        '<div class="cr-side-footer">'
        f"<p>Mô hình: {html.escape(label)}</p>"
        "<p>Khóa luận: AI hỗ trợ ứng tuyển &amp; phát triển nghề nghiệp — Nguyễn Ngọc Mạnh</p></div>"
    )


# ---------------------------------------------------------------- thẻ nội dung

def _icon(paths: str) -> str:
    return (
        '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        + paths + "</svg>"
    )


#: Biểu tượng đầu thẻ theo loại nội dung.
ICONS = {
    "analysis": _icon('<path d="m9 11 3 3 6-6"></path>'
                      '<path d="M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h9"></path>'),
    "path": _icon('<circle cx="6" cy="19" r="3"></circle><circle cx="18" cy="5" r="3"></circle>'
                  '<path d="M9 19h5a4 4 0 0 0 0-8H10a4 4 0 0 1 0-8h5"></path>'),
    "cv": _icon('<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"></path>'
                '<path d="M14 3v6h6"></path><path d="m9 15 5-5 2 2-5 5H9z"></path>'),
    "interview": _icon('<path d="M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z"></path>'
                       '<path d="M18 11a6 6 0 0 1-12 0"></path><path d="M12 17v4"></path>'),
}

#: Tông màu (tên lớp CSS) của từng loại thẻ, khớp bảng "Màu theo loại thẻ" của bản thiết kế.
CARD_TONES = {"analysis": "path", "path": "path", "cv": "cv", "interview": "interview"}


def card_header_html(title: str, kind: str, pill: str = "", pill_tone: str = "") -> str:
    """Đầu thẻ: ô biểu tượng màu theo loại, tiêu đề, viên thuốc tùy chọn ở bên phải."""
    tone = CARD_TONES.get(kind, "path")
    pill_html = ""
    if pill:
        pill_html = f'<span class="cr-tag cr-tag--{pill_tone or tone}">{html.escape(pill)}</span>'
    return (
        f'<div class="cr-card-head"><span class="cr-card-icon cr-tone--{tone}">'
        f'{ICONS.get(kind, "")}</span><p class="cr-card-title">{html.escape(title)}</p>'
        f"{pill_html}</div>"
    )


def group_label_html(text: str, tone: str) -> str:
    """Nhãn nhóm viết hoa có màu (ví dụ "Đã có minh chứng trong CV")."""
    return f'<p class="cr-group-label cr-text--{tone}">{html.escape(text)}</p>'


def stage_header_html(number: int, title: str, weeks: int | None) -> str:
    """Đầu một giai đoạn lộ trình: số trong vòng tròn, tên, số tuần."""
    weeks_html = f'<span class="cr-stage-weeks">khoảng {weeks} tuần</span>' if weeks else ""
    return (
        f'<div class="cr-stage"><span class="cr-stage-num">{number}</span>'
        f'<p class="cr-stage-title">{html.escape(title)}</p>{weeks_html}</div>'
    )


def question_head_html(number: int, total: int, skill: str, kind_label: str, current: bool) -> str:
    """Đầu thẻ câu hỏi phỏng vấn: viên thuốc "Câu n / N" và dòng kỹ năng liên quan."""
    marker = " cr-q-current" if current else ""
    return (
        f'<div class="cr-q-head{marker}"><span class="cr-tag cr-tag--interview">Câu {number} / {total}'
        f'</span><span class="cr-q-skill">Kỹ năng: {html.escape(skill)} · {html.escape(kind_label)}'
        "</span></div>"
    )


# ---------------------------------------------------------------- CSS chung

_BASE_CSS = f"""
/* ---- Nền gradient, đầu trang trong suốt ---- */
[data-testid="stAppViewContainer"] {{
  background: {PAGE_GRADIENT};
  background-attachment: fixed;
}}
[data-testid="stHeader"] {{ background: transparent !important; }}
[data-testid="stBottom"], [data-testid="stBottom"] > div,
[data-testid="stBottomBlockContainer"] {{ background: transparent !important; }}
[data-testid="stMain"] {{ color: {TEXT_MAIN}; }}

h1, h2, h3, h4 {{ letter-spacing: -0.015em; }}
[data-testid="stMain"] a {{ color: {ACCENT_PATH[0]}; }}
[data-testid="stMain"] a:hover {{ color: #0C4455; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ color: {TEXT_CAPTION}; }}

/* ---- Thanh bên kính mờ ---- */
[data-testid="stSidebar"] {{
  background: rgba(23,24,28,0.72) !important;
  backdrop-filter: blur(28px) saturate(140%);
  -webkit-backdrop-filter: blur(28px) saturate(140%);
  border-right: 1px solid rgba(255,255,255,0.14);
}}
[data-testid="stSidebar"] > div {{ background: transparent !important; }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{ color: {TEXT_ON_DARK_CAPTION}; }}
[data-testid="stSidebar"] hr {{ border-color: rgba(255,255,255,0.14); margin: 0.4rem 0; }}

.cr-brand {{ display: flex; align-items: center; gap: 10px; margin-bottom: 4px; }}
.cr-brand-icon {{
  flex: 0 0 auto; width: 32px; height: 32px; border-radius: 10px;
  border: 1px solid rgba(255,255,255,0.18); background: rgba(255,255,255,0.09);
  color: {ACCENT_PATH[1]}; display: flex; align-items: center; justify-content: center;
}}
.cr-brand-name {{ margin: 0 !important; font-size: 13.5px; font-weight: 600; color: {TEXT_ON_DARK}; }}
.cr-brand-sub {{ margin: 1px 0 0 !important; font-size: 11.5px; color: {TEXT_ON_DARK_CAPTION}; }}

/* Liên kết trang trong thanh bên */
[data-testid="stSidebar"] [data-testid="stPageLink"] a {{
  border-radius: 10px; padding: 6px 11px; color: {TEXT_ON_DARK_MUTED};
}}
[data-testid="stSidebar"] [data-testid="stPageLink"] a:hover {{ background: rgba(255,255,255,0.06); }}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="page"],
[data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] {{
  background: rgba(30,174,219,0.14);
}}
[data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] p,
[data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] span {{
  color: {ACCENT_PATH[1]} !important; font-weight: 500;
}}

.cr-side-status {{
  padding: 12px; border: 1px solid rgba(255,255,255,0.12); border-radius: 12px;
  background: rgba(255,255,255,0.07); margin-bottom: 4px;
}}
.cr-side-step {{
  display: inline-flex; margin: 0 0 10px !important; padding: 3px 9px; border-radius: 999px;
  border: 1px solid rgba(30,174,219,0.5); background: rgba(30,174,219,0.14);
  color: {ACCENT_PATH[1]}; font-size: 11.5px; font-weight: 600;
}}
.cr-side-row {{ display: flex; justify-content: space-between; gap: 8px; padding: 4px 0; font-size: 12px; }}
.cr-side-row > span:first-child {{ color: {TEXT_ON_DARK_CAPTION}; }}
.cr-side-val {{ color: {TEXT_ON_DARK_MUTED}; text-align: right; min-width: 0; overflow-wrap: anywhere; }}
.cr-side-val--ok {{ color: {ACCENT_OK[1]}; }}
.cr-side-val--off {{ color: {ACCENT_ERROR[1]}; }}

.cr-side-footer {{ border-top: 1px solid rgba(255,255,255,0.14); padding-top: 12px; margin-top: 8px; }}
.cr-side-footer p {{ margin: 0 0 4px !important; font-size: 11px; line-height: 16px; color: {TEXT_ON_DARK_CAPTION}; }}

/* Nút trong thanh bên: viền mờ, nền kính */
[data-testid="stSidebar"] .stButton button {{
  width: 100%; border-radius: 10px; border: 1px solid rgba(255,255,255,0.2);
  background: rgba(255,255,255,0.07); color: #D1D5DB;
}}
[data-testid="stSidebar"] .stButton button:hover {{
  background: rgba(255,255,255,0.12); border-color: rgba(255,255,255,0.32); color: {TEXT_ON_DARK};
}}

/* ---- Viên thuốc trạng thái trên nền sáng ---- */
.cr-statusbar {{
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px;
  padding-bottom: 12px; margin-bottom: 4px; border-bottom: 1px solid {CARD_BORDER};
}}
.cr-pill {{
  display: inline-flex; align-items: center; padding: 4px 10px; border-radius: 999px;
  border: 1px solid rgba(23,24,28,0.14); background: rgba(255,255,255,0.52);
  color: #3F4149; font-size: 12px; line-height: 18px;
}}
.cr-pill--step {{
  border-color: rgba(21,94,117,0.45); background: rgba(255,255,255,0.68);
  color: {ACCENT_PATH[0]}; font-weight: 600;
}}
.cr-pill--ok {{ border-color: rgba(22,101,52,0.4); color: {ACCENT_OK[0]}; }}
.cr-pill--off {{ border-color: rgba(185,28,28,0.35); color: {ACCENT_ERROR[0]}; }}

/* ---- Thẻ nội dung, khối thu gọn, bảng ---- */
[data-testid="stMain"] [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{
  border-radius: 16px;
}}
[data-testid="stMain"] [data-testid="stExpander"] details {{
  background: {INSET_BG}; border: 1px solid {CARD_BORDER}; border-radius: 12px;
}}
[data-testid="stMain"] [data-testid="stExpander"] summary:hover {{ color: {ACCENT_PATH[0]}; }}
[data-testid="stMain"] [data-testid="stDataFrame"] {{ border-radius: 12px; overflow: hidden; }}
[data-testid="stMain"] [data-testid="stAlert"] {{ border-radius: 12px; }}
[data-testid="stMain"] [data-testid="stMetricValue"] {{ font-weight: 600; }}

/* Nút thường và nút chính trên nền sáng */
[data-testid="stMain"] .stButton button[kind="primary"],
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"] {{
  background: {DARK_SURFACE}; border: none; color: #FFFFFF; border-radius: 12px; font-weight: 600;
}}
[data-testid="stMain"] .stButton button[kind="primary"]:hover,
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"]:hover {{
  background: #2E3033; color: #FFFFFF;
}}

/* Thông báo quyền riêng tư: kính mờ nhẹ, không lấn nội dung */
.st-key-privacy_notice [data-testid="stAlert"] > div {{
  background: rgba(255,255,255,0.52); color: {TEXT_MUTED};
  border: 1px solid rgba(255,255,255,0.6); padding: 10px 14px;
}}
.st-key-privacy_notice [data-testid="stAlert"] p {{ font-size: 12.5px; line-height: 19px; }}

/* ---- Thẻ nội dung trong khung chat ---- */
.cr-card-head {{ display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 4px; }}
.cr-card-icon {{
  flex: 0 0 auto; width: 28px; height: 28px; border-radius: 8px;
  display: flex; align-items: center; justify-content: center;
}}
.cr-card-title {{
  flex: 1 1 auto; margin: 0 !important; font-family: 'Space Grotesk', Inter, sans-serif;
  font-size: 16px; font-weight: 600; letter-spacing: -0.01em; color: {TEXT_MAIN};
}}
.cr-tone--path {{ background: rgba(21,94,117,0.14); color: {ACCENT_PATH[0]}; }}
.cr-tone--cv {{ background: rgba(109,40,217,0.12); color: {ACCENT_CV[0]}; }}
.cr-tone--interview {{ background: rgba(154,52,18,0.13); color: {ACCENT_INTERVIEW[0]}; }}
.cr-tag {{
  display: inline-flex; align-items: center; padding: 3px 10px; border-radius: 999px;
  font-size: 12px; font-weight: 600; line-height: 18px; white-space: nowrap;
}}
.cr-tag--path {{ border: 1px solid rgba(21,94,117,0.45); background: rgba(21,94,117,0.12); color: {ACCENT_PATH[0]}; }}
.cr-tag--ok {{ border: 1px solid rgba(22,101,52,0.45); background: rgba(22,101,52,0.12); color: {ACCENT_OK[0]}; }}
.cr-tag--cv {{ border: 1px solid rgba(109,40,217,0.4); background: rgba(109,40,217,0.1); color: {ACCENT_CV[0]}; }}
.cr-tag--interview {{ border: 1px solid rgba(154,52,18,0.4); background: rgba(154,52,18,0.1); color: {ACCENT_INTERVIEW[0]}; }}
.cr-group-label {{
  margin: 10px 0 2px !important; font-size: 11.5px; font-weight: 600; letter-spacing: 0.05em;
  text-transform: uppercase;
}}
.cr-text--ok {{ color: {ACCENT_OK[0]}; }}
.cr-text--warn {{ color: {ACCENT_WARN[0]}; }}
.cr-text--error {{ color: {ACCENT_ERROR[0]}; }}
.cr-text--path {{ color: {ACCENT_PATH[0]}; }}
.cr-text--cv {{ color: {ACCENT_CV[0]}; }}
.cr-text--neutral {{ color: {TEXT_CAPTION}; }}

/* Khối lõm trong thẻ: container có khóa bắt đầu bằng cr_inset */
[class*="st-key-cr_inset"] {{
  background: {INSET_BG}; border-radius: 12px; padding: 10px 14px; gap: 0.35rem;
}}
[class*="st-key-cr_inset"] h4 {{ font-size: 15px; padding: 0 0 2px; }}
[class*="st-key-cr_inset"] .cr-group-label {{ margin-top: 2px !important; }}
/* Ẩn biểu tượng liên kết neo cạnh tiêu đề trong khung chat */
[data-testid="stChatMessageContent"] [data-testid="stHeaderActionElements"] {{ display: none; }}
[class*="st-key-cr_inset"] p, [class*="st-key-cr_inset"] li {{ font-size: 14px; }}
/* Hàng kỹ năng có ô tích bên phải */
[class*="st-key-cr_skillrow"] {{
  background: {INSET_BG}; border-radius: 10px; padding: 6px 12px; align-items: center;
  flex-wrap: nowrap !important; gap: 12px;
}}
[class*="st-key-cr_skillrow"] > div:first-child {{ flex: 1 1 auto; min-width: 0; }}
[class*="st-key-cr_skillrow"] > div:last-child {{ flex: 0 0 auto; width: auto !important; }}
[class*="st-key-cr_skillrow"] p {{ font-size: 14px; margin: 0; }}
[class*="st-key-cr_skillrow"] [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
[class*="st-key-cr_skillrow"] [data-testid="stCheckbox"] p {{ font-size: 12.5px; color: {TEXT_MUTED}; }}

/* Giai đoạn lộ trình */
.cr-stage {{ display: flex; align-items: center; gap: 10px; margin: 12px 0 2px; }}
.cr-stage-num {{
  flex: 0 0 auto; width: 26px; height: 26px; border-radius: 999px; background: {ACCENT_PATH[0]};
  color: #FFFFFF; font-size: 13px; font-weight: 600; display: flex; align-items: center; justify-content: center;
}}
.cr-stage-title {{ flex: 1 1 auto; margin: 0 !important; font-size: 15px; font-weight: 600; color: {TEXT_MAIN}; }}
.cr-stage-weeks {{ font-size: 12px; color: {TEXT_CAPTION}; }}

/* Câu hỏi phỏng vấn: câu đang hỏi có viền cam */
.cr-q-head {{ display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 4px; }}
.cr-q-skill {{ font-size: 12.5px; color: {TEXT_CAPTION}; }}
[data-testid="stChatMessageContent"]:has(.cr-q-current) {{
  border: 1px solid rgba(154,52,18,0.4) !important;
  box-shadow: 0 0 0 3px rgba(249,115,22,0.10);
}}
[class*="st-key-cr_question"] p {{ font-size: 16px; line-height: 25px; font-weight: 600; color: {TEXT_MAIN}; }}

/* Hàng nút dưới câu trả lời */
[class*="st-key-cr_actions"] {{ gap: 0.5rem; align-items: center; margin-top: 4px; }}
[class*="st-key-cr_actions"] [data-testid="stDownloadButton"] button {{
  min-height: 30px; padding: 2px 12px; border-radius: 999px; font-size: 12.5px;
  background: rgba(255,255,255,0.6); border: 1px solid rgba(23,24,28,0.16);
}}

/* Nút hỏi nhanh dưới thẻ kết quả */
[class*="st-key-cr_quickask"] {{ gap: 0.4rem; flex-wrap: wrap; align-items: center; }}
[class*="st-key-cr_quickask"] button {{
  min-height: 30px; padding: 2px 12px; border-radius: 999px; font-size: 12.5px;
  background: rgba(255,255,255,0.6); border: 1px solid rgba(21,94,117,0.3); color: {ACCENT_PATH[0]};
}}
[class*="st-key-cr_quickask"] button:hover {{ background: rgba(255,255,255,0.9); border-color: {ACCENT_PATH[0]}; }}

/* ---- Cổng mật khẩu: thẻ trắng giữa trang ---- */
.st-key-password_gate_card {{
  max-width: 420px; margin: 8vh auto 0; padding: 30px 28px; box-sizing: border-box;
  border: 1px solid rgba(255,255,255,0.6); border-radius: 22px; background: {CARD_BG};
  box-shadow: 0 18px 50px rgba(0,0,0,0.18);
}}
.st-key-password_gate_card [data-testid="stForm"] {{ border: none; padding: 0; }}
.st-key-password_gate_card input {{ font-size: 14px; }}
.st-key-password_gate_card [data-testid="stFormSubmitButton"] button {{ width: 100%; height: 44px; }}
.cr-gate-head {{ display: flex; align-items: center; gap: 11px; margin-bottom: 16px; }}
.cr-gate-icon {{
  width: 38px; height: 38px; border-radius: 11px; background: {DARK_SURFACE}; color: #FFFFFF;
  display: flex; align-items: center; justify-content: center; flex: 0 0 auto;
}}
.cr-gate-title {{ margin: 0 !important; padding: 0 !important; font-size: 17px !important; font-weight: 600; color: {TEXT_MAIN}; }}
.cr-gate-sub {{ margin: 2px 0 0 !important; font-size: 12px; color: {TEXT_CAPTION}; }}
.cr-gate-text {{ margin: 0 0 6px !important; font-size: 13.5px; line-height: 21px; color: {TEXT_MUTED}; }}
.cr-gate-note {{
  max-width: 420px; margin: 14px auto 0; text-align: center; font-size: 11.5px; line-height: 18px;
  color: {TEXT_MAIN};
}}
"""


def base_css() -> str:
    """CSS chung cho mọi trang (nền, thanh bên, thẻ, cổng mật khẩu), bọc trong thẻ <style>."""
    return f"<style>{_BASE_CSS}</style>"
