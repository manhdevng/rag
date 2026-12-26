"""Trang thu thập JD cho sinh viên: chạy trên máy, KHÔNG thuộc sản phẩm, KHÔNG deploy.

    .venv/bin/streamlit run scripts/jd_collector_app.py --server.port 8503

Cùng quy trình với scripts/import_jd_inbox.py (ADR 0001 mục 3.1, sửa đổi 14/12/2026): sinh viên tự
chọn tin, dán link (hoặc dán nội dung khi trang bị chặn), xem trước, xác nhận rồi mới lưu. Trang
không tự tìm tin, không mở trang danh sách.

Giao diện dùng chung với ứng dụng chính (career_rag/ui/theme.py): nền gradient, thanh bên tối có
logo và khối trạng thái, hàng viên thuốc tiến độ, thẻ viền bo có ô biểu tượng, nút có icon Material.
Hướng dẫn chi tiết nằm trong tooltip (?) của từng trường để trang gọn.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from career_rag import config  # noqa: E402
from career_rag.extraction import jd_fetch  # noqa: E402
from career_rag.ui import theme  # noqa: E402
from evaluation import gold_schema  # noqa: E402
from scripts.check_raw_data import MAX_JD_PER_COMPANY, Report, check_jd_file  # noqa: E402
from scripts.import_jd_inbox import (  # noqa: E402
    INBOX_DIR,
    InboxBlock,
    JDDraft,
    _url_key,
    check_draft,
    duplicate_problem,
    clean_url,
    collection_progress,
    existing_urls,
    link_problem,
    load_suggestions,
    planned_filename,
    prepare_block,
    save_draft,
    skip_suggestion,
    trim_paste,
)
from scripts.new_jd import SOURCE_BY_DOMAIN, NewJdError  # noqa: E402

JD_DIR = config.RAW_JD_DIR
TARGET_PER_SET = 10
PER_POSITION = 2 * TARGET_PER_SET
SET_LABELS = {"": "Tự động", "eval": "Đánh giá (01–10)", "dev": "Phát triển (11–20)"}
LANGUAGE_LABELS = {"vi": "Tiếng Việt", "en": "Tiếng Anh"}
KNOWN_SOURCES = list(dict.fromkeys([*SOURCE_BY_DOMAIN.values(), "Nhóm Zalo"]))
SUGGESTION_LIMIT = 15
SITES = (
    ("ITviec", "https://itviec.com"),
    ("TopCV", "https://www.topcv.vn"),
    ("VietnamWorks", "https://www.vietnamworks.com"),
)

URL_HELP = ("Mở trang chi tiết của MỘT tin rồi copy link trên thanh địa chỉ. Bài trong nhóm Facebook: "
            "bấm vào thời gian đăng để lấy link bài, rồi dán thêm nội dung bài. "
            "Mã theo dõi (utm_…, gclid…) được tự bỏ.")
PASTE_HELP = ("Cần khi trang bị chặn (thường là VietnamWorks) và với bài trong nhóm: Ctrl+A, Ctrl+C rồi "
              "dán vào. Mô hình chỉ chọn các dòng thuộc tin, không viết lại chữ nào. Số điện thoại và "
              "email được tự che.")
SET_HELP = "Tự động: điền tập đánh giá 01–10 trước, đủ thì sang 11–20."
CRITERIA_HELP = ("Fresher/Junior/Intern hoặc không ghi cấp bậc (Digital Marketing ≤ 2 năm); "
                 f"mỗi công ty tối đa {MAX_JD_PER_COMPANY} tin một vị trí; trộn khoảng 6–7 tin Việt, "
                 "3–4 tin Anh mỗi 10 tin; nhiều quy mô công ty (ADR 0001 mục 3.1).")
NEW_POSITION_HELP = ("Vị trí mới vào bộ đánh giá: cần 20 JD và 3 CV persona như các vị trí khác. "
                     "Mã file tự tạo từ tên (bỏ dấu), ví dụ 'Kế toán tổng hợp' -> ke_toan_tong_hop.")
CONFIRM_LABEL = "Tin đúng vị trí, đúng cấp bậc và đủ nội dung"

DRAFT = "collector_draft"
DRAFT_POSITION = "collector_draft_position"
LAST_SAVED = "collector_last_saved"
CLEAR_INPUT = "collector_clear_input"
CONFIRM_KEY = "confirm_draft"
PICKED = "collector_picked_url"
POSITION_KEY = "input_position"
PENDING_POSITION = "collector_pending_position"
NEW_POSITION_KEY = "new_position_label"
FIELD_KEYS = {"title": "draft_title", "company": "draft_company", "source": "draft_source",
              "language": "draft_language"}

# Biểu tượng đầu thẻ, cùng nét vẽ với các thẻ của ứng dụng chính.
CARD_ICONS = {
    "link": theme._icon('<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"></path>'
                        '<path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"></path>'),
    "mail": theme._icon('<rect x="3" y="5" width="18" height="14" rx="2"></rect>'
                        '<path d="m3 7 9 6 9-6"></path>'),
    "doc": theme._icon('<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"></path>'
                       '<path d="M14 3v6h6"></path><path d="M8 13h8"></path><path d="M8 17h5"></path>'),
}
BRIEFCASE_SVG = (
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<rect x="3" y="7" width="18" height="13" rx="2"></rect><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2">'
    '</path><path d="M3 13h18"></path></svg>'
)


def position_labels() -> dict[str, str]:
    """Đọc lại danh sách mỗi lần chạy: vị trí vừa thêm hiện ngay."""
    return gold_schema.load_positions()


def html_block(fragment: str) -> None:
    st.markdown(fragment, unsafe_allow_html=True)


def card_header(title: str, icon: str, pill: str = "", pill_tone: str = "path") -> str:
    pill_html = f'<span class="cr-tag cr-tag--{pill_tone}">{html.escape(pill)}</span>' if pill else ""
    return (f'<div class="cr-card-head"><span class="cr-card-icon cr-tone--path">{CARD_ICONS[icon]}'
            f'</span><p class="cr-card-title">{html.escape(title)}</p>{pill_html}</div>')


# ---------------------------------------------------------------- thanh bên và đầu trang

def render_sidebar(progress, labels: dict[str, str]) -> None:
    total = sum(item.eval_count + item.dev_count for item in progress)
    rows = [theme.StatusItem("", f"Đã có {total}/{PER_POSITION * len(progress)} JD", theme.TONE_STEP)]
    for item in progress:
        done = item.eval_count >= TARGET_PER_SET and item.dev_count >= TARGET_PER_SET
        rows.append(theme.StatusItem(
            labels.get(item.position, item.position),
            f"{item.eval_count}/{TARGET_PER_SET} · {item.dev_count}/{TARGET_PER_SET}",
            theme.TONE_OK if done else theme.TONE_NEUTRAL,
        ))
    with st.sidebar:
        html_block(
            '<div class="cr-brand"><div class="cr-brand-icon">' + BRIEFCASE_SVG + "</div>"
            '<div><p class="cr-brand-name">Thu thập JD</p>'
            '<p class="cr-brand-sub">Công cụ dữ liệu · chạy trên máy</p></div></div>'
        )
        html_block(theme.sidebar_status_html(rows))
        st.caption("Đánh giá · phát triển")
        st.divider()
        for name, url in SITES:
            st.link_button(name, url, icon=":material/open_in_new:", use_container_width=True)
        st.caption("Tiêu chí chọn tin", help=CRITERIA_HELP)


def status_bar(progress, labels: dict[str, str]) -> None:
    pills = []
    for item in progress:
        count = item.eval_count + item.dev_count
        tone = theme.TONE_OK if count >= PER_POSITION else theme.TONE_NEUTRAL
        pills.append(theme.StatusItem(labels.get(item.position, item.position), f"{count}/{PER_POSITION}", tone))
    html_block(theme.status_bar_html(pills))


# ---------------------------------------------------------------- thẻ nhập link

def new_position_popover(column) -> None:
    with column.popover("Vị trí mới", icon=":material/add:", use_container_width=True):
        label = st.text_input("Tên vị trí", key=NEW_POSITION_KEY, help=NEW_POSITION_HELP,
                              placeholder="Ví dụ: Kế toán tổng hợp")
        code = gold_schema.make_position_code(label)
        if code:
            st.caption(f"Mã file: {code}_01.txt …")
        if st.button("Thêm vị trí", type="primary", icon=":material/add:", key="add_position",
                     disabled=not code):
            try:
                added = gold_schema.add_position(label)
            except gold_schema.PositionError as exc:
                st.error(str(exc).capitalize() + ".", icon=":material/error:")
                return
            st.session_state[PENDING_POSITION] = added
            st.rerun()


def input_card(labels: dict[str, str]) -> None:
    pending = st.session_state.pop(PENDING_POSITION, None)
    if pending in labels:
        st.session_state[POSITION_KEY] = pending
        st.session_state[NEW_POSITION_KEY] = ""
        st.toast(f"Đã thêm vị trí {labels[pending]}.", icon=":material/check_circle:")
    if st.session_state.get(POSITION_KEY) not in labels:
        st.session_state.pop(POSITION_KEY, None)
    with st.container(border=True):
        html_block(card_header("Tin tuyển dụng", "link"))
        pick, add = st.columns([3, 1], vertical_alignment="bottom")
        position = pick.selectbox("Vị trí", list(labels), format_func=lambda code: labels.get(code, code),
                                  key=POSITION_KEY)
        new_position_popover(add)
        with st.form("collector_input", border=False):
            jd_set = st.selectbox("Tập", list(SET_LABELS), format_func=SET_LABELS.get,
                                  key="input_set", help=SET_HELP)
            url = st.text_input("Link tin", key="input_url", help=URL_HELP,
                                placeholder="https://itviec.com/it-jobs/...")
            with st.expander("Trang bị chặn hoặc bài trong nhóm? Dán nội dung"):
                pasted = st.text_area("Nội dung tin", key="input_paste", height=140, help=PASTE_HELP,
                                      label_visibility="collapsed",
                                      placeholder="Dán toàn bộ nội dung trang tin vào đây")
            submitted = st.form_submit_button("Xem trước", type="primary", icon=":material/visibility:")
    if submitted:
        load_draft(position, jd_set, url, pasted)


def load_draft(position: str, jd_set: str, url: str, pasted: str) -> None:
    st.session_state.pop(DRAFT, None)
    problem = link_problem(url)
    if not problem and _url_key(clean_url(url)) in existing_urls(JD_DIR):
        problem = "Link này đã có trong bộ dữ liệu."
    if problem:
        st.error(problem, icon=":material/link_off:")
        return
    block = InboxBlock(fields={"url": url.strip(), "set": jd_set}, body=pasted.strip(), raw="")
    with st.spinner("Đang lấy nội dung tin..."):
        draft, reason = prepare_block(
            block, fetch=jd_fetch.fetch_jd, trim=trim_paste, known_urls=existing_urls(JD_DIR),
        )
    if draft is None:
        st.error(reason.replace("dòng url: của khối này", "mục \"Dán nội dung\" bên trên")
                 .replace(" rồi chạy lại", " rồi bấm Xem trước lại"), icon=":material/error:")
        return
    st.session_state[DRAFT] = draft
    st.session_state[DRAFT_POSITION] = position
    st.session_state[FIELD_KEYS["title"]] = draft.title
    st.session_state[FIELD_KEYS["company"]] = draft.company
    st.session_state[FIELD_KEYS["source"]] = draft.source
    st.session_state[FIELD_KEYS["language"]] = draft.language if draft.language in LANGUAGE_LABELS else "vi"
    st.session_state[CONFIRM_KEY] = False


# ---------------------------------------------------------------- thẻ tin gợi ý từ email

def pick_suggestion(url: str) -> None:
    st.session_state["input_url"] = url
    st.session_state[PICKED] = url


def suggestions_card() -> None:
    """Link lấy từ email Job Alert (data/jd_inbox/goi_y.jsonl); sinh viên chọn tin nào xem trước."""
    items = load_suggestions(known_urls=existing_urls(JD_DIR))
    if not items:
        return
    with st.container(border=True):
        html_block(card_header("Tin gợi ý từ email", "mail", pill=f"{len(items)} tin"))
        st.caption("Đặt Vị trí và Tập ở thẻ Tin tuyển dụng phía trên trước, rồi bấm Chọn để xem trước tin.")
        for item in items[:SUGGESTION_LIMIT]:
            key = hashlib.md5(item.url.encode("utf-8")).hexdigest()[:10]
            text, pick, skip = st.columns([5, 1.2, 1.2], vertical_alignment="center")
            meta = " · ".join(part for part in (item.company, item.source, item.received) if part)
            text.markdown(
                f'<p style="margin:0;font-weight:600">{html.escape(item.title or item.url)}</p>'
                f'<p style="margin:0;font-size:12.5px;opacity:.75">{html.escape(meta)}</p>',
                unsafe_allow_html=True,
            )
            pick.button("Chọn", key=f"pick_{key}", icon=":material/check:", on_click=pick_suggestion,
                        args=(item.url,), use_container_width=True)
            skip.button("Bỏ qua", key=f"skip_{key}", icon=":material/close:", on_click=skip_suggestion,
                        args=(item.url,), use_container_width=True)
        if len(items) > SUGGESTION_LIMIT:
            st.caption(f"Còn {len(items) - SUGGESTION_LIMIT} tin nữa, hiện sau khi xử lý các tin trên.")


# ---------------------------------------------------------------- thẻ xem trước

def company_count(position: str, company: str) -> int:
    key = " ".join(company.split()).casefold()
    item = {entry.position: entry for entry in collection_progress(JD_DIR)}[position]
    return sum(count for name, count in item.companies.items() if name.casefold() == key)


def preview_card(draft: JDDraft, position: str) -> None:
    filename = planned_filename(draft, position, JD_DIR)
    reject, cautions = check_draft(draft)
    problems: list[str] = []
    with st.container(border=True):
        html_block(card_header("Xem trước", "doc", pill=filename or "Tập đã đủ",
                               pill_tone="path" if filename else "interview"))
        st.caption(f"{position_labels().get(position, position)} · {draft.url} · lấy ngày {dt.date.today().isoformat()}")
        if not filename:
            problems.append("full")

        left, right = st.columns(2)
        title = left.text_input("Tiêu đề", key=FIELD_KEYS["title"], max_chars=150)
        company = right.text_input("Công ty", key=FIELD_KEYS["company"])
        sources = KNOWN_SOURCES + ([draft.source] if draft.source not in KNOWN_SOURCES else [])
        left.selectbox("Nguồn", sources, key=FIELD_KEYS["source"], accept_new_options=True)
        right.selectbox("Ngôn ngữ", list(LANGUAGE_LABELS), format_func=LANGUAGE_LABELS.get,
                        key=FIELD_KEYS["language"])

        if not title.strip():
            problems.append("Cần tiêu đề vị trí.")
        if not company.strip():
            problems.append("Cần tên công ty.")
        elif company_count(position, company) >= MAX_JD_PER_COMPANY:
            problems.append(f"Công ty này đã đủ {MAX_JD_PER_COMPANY} tin ở vị trí này.")
        if reject and "Fresher/Junior" in reject:
            problems.append(reject)
        duplicate = duplicate_problem(draft, JD_DIR, INBOX_DIR)
        if duplicate:
            problems.append(f"Tin này {duplicate}.")

        draft.title = " ".join(title.split())
        draft.company = " ".join(company.split())
        draft.source = " ".join(str(st.session_state.get(FIELD_KEYS["source"]) or "").split())
        draft.language = st.session_state.get(FIELD_KEYS["language"], "vi")
        if not draft.source:
            problems.append("Cần nguồn.")

        lines = sum(1 for line in draft.body.splitlines() if line.strip())
        st.text_area(f"Nguyên văn JD · {lines} dòng", draft.body, height=280, disabled=True,
                     help="Dữ liệu gốc, lưu đúng như trên trang. Sai hoặc lẫn tin khác thì bấm Bỏ tin.")
        for message in problems:
            if message != "full":
                st.error(message, icon=":material/error:")
        for warning in draft.warnings + cautions:
            st.warning(warning, icon=":material/warning:")

        confirmed = st.checkbox(CONFIRM_LABEL, key=CONFIRM_KEY, help=CRITERIA_HELP)
        _, discard_col, save_col = st.columns([3, 1, 1])
        if discard_col.button("Bỏ tin", icon=":material/close:", use_container_width=True):
            st.session_state.pop(DRAFT, None)
            st.rerun()
        if save_col.button("Lưu", type="primary", icon=":material/save:", use_container_width=True,
                           disabled=bool(problems) or not confirmed):
            save(draft, position)


def save(draft: JDDraft, position: str) -> None:
    try:
        path = save_draft(draft, position, JD_DIR)
    except NewJdError as exc:
        st.error(f"Không lưu được: {exc}", icon=":material/error:")
        return
    report = Report()
    check_jd_file(path, position, report)
    st.session_state[LAST_SAVED] = (path.name, report.errors + report.warnings)
    st.session_state.pop(DRAFT, None)
    st.session_state[CLEAR_INPUT] = True  # xóa ô link ở lần chạy sau, trước khi vẽ ô
    st.rerun()


# ---------------------------------------------------------------- các thẻ trang

def collect_tab(labels: dict[str, str]) -> None:
    if st.session_state.pop(CLEAR_INPUT, False):
        st.session_state["input_url"] = ""
        st.session_state["input_paste"] = ""
    saved = st.session_state.pop(LAST_SAVED, None)
    if saved:
        name, problems = saved
        st.success(f"Đã lưu {name}.", icon=":material/check_circle:")
        for line in problems:
            st.warning(line, icon=":material/warning:")
    # Thẻ nhập ở trên cùng: tin gợi ý lấy Vị trí và Tập từ thẻ này. Xem trước hiện ngay dưới thẻ
    # nhập; danh sách gợi ý ẩn khi đang xem trước để thẻ xem trước không bị đẩy xuống cuối trang.
    input_card(labels)
    picked = st.session_state.pop(PICKED, None)
    if picked:
        load_draft(st.session_state[POSITION_KEY], st.session_state.get("input_set", ""), picked, "")
    draft = st.session_state.get(DRAFT)
    if draft is not None:
        preview_card(draft, st.session_state[DRAFT_POSITION])
    else:
        suggestions_card()


def saved_tab(progress, labels: dict[str, str]) -> None:
    rows = [
        {"Vị trí": labels.get(item.position, item.position), "File": name,
         "Tập": "đánh giá" if int(name[-6:-4]) <= 10 else "phát triển",
         "Tiêu đề": meta.get("title", ""), "Công ty": meta.get("company", ""),
         "Nguồn": meta.get("source", ""), "Ngôn ngữ": meta.get("language", ""),
         "Ngày lấy": meta.get("accessed", "")}
        for item in progress for name, meta in item.files
    ]
    with st.container(border=True):
        html_block(card_header("JD đã lưu", "doc", pill=f"{len(rows)}/{PER_POSITION * len(progress)}"))
        if rows:
            st.dataframe(rows, hide_index=True, use_container_width=True)
            st.caption("Lưu nhầm: xóa file trong data/raw/jd/ trước khi gán nhãn.")
        else:
            st.caption("Chưa có JD nào.")


def main() -> None:
    st.set_page_config(page_title="Thu thập JD", page_icon=":material/work:")
    html_block(theme.base_css())
    labels = position_labels()
    progress = collection_progress(JD_DIR)
    render_sidebar(progress, labels)
    status_bar(progress, labels)
    collect, saved = st.tabs([":material/add_link: Nhập tin", ":material/folder_open: Đã lưu"])
    with collect:
        collect_tab(labels)
    with saved:
        saved_tab(progress, labels)


main()
