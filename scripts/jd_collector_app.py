"""Trang thu thập JD cho sinh viên: chạy trên máy, KHÔNG thuộc sản phẩm, KHÔNG deploy.

    .venv/bin/streamlit run scripts/jd_collector_app.py --server.port 8503

Cùng quy trình với scripts/import_jd_inbox.py (ADR 0001 mục 3.1, sửa đổi 14/12/2026), chỉ thêm
giao diện: sinh viên tự chọn tin trên trang tuyển dụng, dán link (hoặc link kèm nội dung tin), bấm
"Xem trước" để công cụ tải đúng link đó một lần hoặc tách nội dung đã dán, đọc lại rồi mới bấm "Lưu".
Nguyên văn JD không sửa được trên trang; chỉ tiêu đề, công ty, nguồn, ngôn ngữ là siêu dữ liệu nên
sửa được khi công cụ đoán sai. Trang không tự tìm tin, không mở trang danh sách.
"""
from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from career_rag import config  # noqa: E402
from career_rag.extraction import jd_fetch  # noqa: E402
from scripts.check_raw_data import MAX_JD_PER_COMPANY, Report, check_jd_file  # noqa: E402
from scripts.import_jd_inbox import (  # noqa: E402
    InboxBlock,
    JDDraft,
    _url_key,
    check_draft,
    collection_progress,
    existing_urls,
    prepare_block,
    save_draft,
    trim_paste,
)
from scripts.new_jd import NewJdError  # noqa: E402

JD_DIR = config.RAW_JD_DIR
TARGET_PER_SET = 10

POSITION_LABELS = {
    "backend": "Backend Developer (Fresher/Junior)",
    "data_analyst": "Data Analyst (Fresher/Junior)",
    "digital_mkt": "Digital Marketing Executive (≤ 2 năm)",
}
SET_LABELS = {"": "Tự động (tập đánh giá trước)", "eval": "Tập đánh giá (01–10)",
              "dev": "Tập phát triển (11–20)"}
KEYWORDS = {
    "backend": "Python Fresher · Java Junior · Backend Intern · Node.js Junior · PHP Fresher",
    "data_analyst": "Data Analyst Fresher · Junior Data Analyst · BI Analyst · Reporting Analyst",
    "digital_mkt": "Digital Marketing Executive · Performance Marketing · SEO Executive · Content Marketing",
}
SITES = (
    ("ITviec", "https://itviec.com", "Dán link là đủ, công cụ tự lấy nội dung."),
    ("TopCV", "https://www.topcv.vn", "Thử dán link; bị chặn thì dán thêm nội dung."),
    ("VietnamWorks", "https://www.vietnamworks.com", "Cần dán thêm nội dung (Ctrl+A, Ctrl+C)."),
)

DRAFT = "collector_draft"
DRAFT_POSITION = "collector_draft_position"
LAST_SAVED = "collector_last_saved"
# Khóa các ô siêu dữ liệu sửa được, nạp lại mỗi lần có bản xem trước mới.
FIELD_KEYS = {"title": "draft_title", "company": "draft_company", "source": "draft_source",
              "language": "draft_language"}


def sidebar_progress() -> None:
    st.sidebar.header("Tiến độ")
    progress = collection_progress(JD_DIR)
    total = sum(item.eval_count + item.dev_count for item in progress)
    st.sidebar.metric("Tổng số JD", f"{total}/60")
    for item in progress:
        st.sidebar.markdown(f"**{item.position}**")
        st.sidebar.progress(min(item.eval_count / TARGET_PER_SET, 1.0),
                            text=f"Tập đánh giá {item.eval_count}/{TARGET_PER_SET}")
        st.sidebar.progress(min(item.dev_count / TARGET_PER_SET, 1.0),
                            text=f"Tập phát triển {item.dev_count}/{TARGET_PER_SET}")
        if item.languages:
            st.sidebar.caption("Ngôn ngữ: " + ", ".join(f"{k} {v}" for k, v in sorted(item.languages.items())))
        full = [name for name, count in item.companies.items() if count >= MAX_JD_PER_COMPANY]
        if full:
            st.sidebar.caption("Đã đủ 2 tin: " + ", ".join(full))


def guide_tab() -> None:
    st.subheader("Mỗi tin mất khoảng 1 phút")
    st.markdown(
        "1. Mở một trang tuyển dụng bên dưới, tìm theo từ khóa gợi ý.\n"
        "2. **Tự đọc và chọn tin** đạt đủ tiêu chí (bảng dưới).\n"
        "3. Copy link tin, sang thẻ **Nhập tin**, dán vào, bấm **Xem trước**.\n"
        "4. Đọc lại nội dung, sửa tên công ty hoặc tiêu đề nếu đoán sai, tích xác nhận, bấm **Lưu**."
    )
    st.markdown("**Tiêu chí chọn tin (ADR 0001 mục 3.1)**")
    st.markdown(
        "- Fresher, Junior, Intern hoặc không ghi cấp bậc; Digital Marketing tối đa 2 năm kinh nghiệm.\n"
        f"- Mỗi công ty tối đa {MAX_JD_PER_COMPANY} tin cho một vị trí.\n"
        "- Trộn tiếng Việt và tiếng Anh (khoảng 6–7 tin Việt, 3–4 tin Anh mỗi 10 tin).\n"
        "- Nhiều quy mô công ty: lớn, vừa, startup.\n"
        "- Chỉ lấy tin còn đăng, có mô tả công việc và yêu cầu rõ ràng."
    )
    st.markdown("**Từ khóa gợi ý**")
    for position, words in KEYWORDS.items():
        st.markdown(f"- `{position}`: {words}")
    st.markdown("**Trang tuyển dụng**")
    columns = st.columns(len(SITES))
    for column, (name, url, note) in zip(columns, SITES):
        with column:
            st.link_button(name, url, use_container_width=True)
            st.caption(note)


def preview(position: str, url: str, pasted: str, jd_set: str) -> None:
    fields = {"url": url.strip()}
    if jd_set:
        fields["set"] = jd_set
    block = InboxBlock(fields=fields, body=pasted.strip(), raw="")
    with st.spinner("Đang lấy nội dung tin..."):
        draft, reason = prepare_block(
            block, fetch=jd_fetch.fetch_jd, trim=trim_paste, known_urls=existing_urls(JD_DIR),
        )
    if draft is None:
        st.session_state.pop(DRAFT, None)
        st.error(reason.replace("dòng url: của khối này", "ô \"Nội dung tin\"")
                 .replace(" rồi chạy lại", " rồi bấm Xem trước lại"))
        return
    st.session_state[DRAFT] = draft
    st.session_state[DRAFT_POSITION] = position
    for attr, key in FIELD_KEYS.items():
        st.session_state[key] = getattr(draft, attr) if attr != "language" else (
            draft.language if draft.language in ("vi", "en") else "vi"
        )


def draft_form(draft: JDDraft, position: str) -> None:
    st.divider()
    st.subheader("Xem trước")
    st.caption(f"Vị trí: **{position}** · Link: {draft.url}")
    left, right = st.columns(2)
    left.text_input("Tiêu đề vị trí", key=FIELD_KEYS["title"])
    right.text_input("Công ty", key=FIELD_KEYS["company"])
    left.text_input("Nguồn", key=FIELD_KEYS["source"])
    right.selectbox("Ngôn ngữ của JD", ["vi", "en"], key=FIELD_KEYS["language"])
    for attr, key in FIELD_KEYS.items():
        setattr(draft, attr, " ".join(str(st.session_state.get(key, "")).split()))
    st.text_area("Nguyên văn JD sẽ được lưu (không sửa ở đây)", draft.body, height=320, disabled=True)

    reject, cautions = check_draft(draft)
    for warning in draft.warnings + cautions:
        st.warning(warning)
    company_key = " ".join(draft.company.split()).casefold()
    progress = {item.position: item for item in collection_progress(JD_DIR)}[position]
    used = sum(count for name, count in progress.companies.items() if name.casefold() == company_key)
    if used >= MAX_JD_PER_COMPANY:
        st.error(f"Công ty này đã có {used} tin ở vị trí {position}; chọn tin của công ty khác.")
        return
    if reject:
        st.error(reject)
        return
    confirmed = st.checkbox("Tôi đã đọc tin này: đúng vị trí, đúng cấp Fresher/Junior, nội dung đầy đủ.")
    save, discard = st.columns(2)
    if save.button("Lưu vào data/raw/jd", type="primary", disabled=not confirmed,
                   use_container_width=True):
        try:
            path = save_draft(draft, position, JD_DIR)
        except NewJdError as exc:
            st.error(f"Không lưu được: {exc}")
            return
        report = Report()
        check_jd_file(path, position, report)
        st.session_state[LAST_SAVED] = (path.name, report.errors + report.warnings)
        st.session_state.pop(DRAFT, None)
        st.rerun()
    if discard.button("Bỏ tin này", use_container_width=True):
        st.session_state.pop(DRAFT, None)
        st.rerun()


def import_tab() -> None:
    saved = st.session_state.pop(LAST_SAVED, None)
    if saved:
        name, problems = saved
        st.success(f"Đã lưu {name}.")
        for line in problems:
            st.warning(line)
    with st.form("collector_input", clear_on_submit=False):
        position = st.selectbox("Vị trí", list(POSITION_LABELS), format_func=POSITION_LABELS.get)
        url = st.text_input("Link tin tuyển dụng", placeholder="https://itviec.com/it-jobs/...")
        pasted = st.text_area(
            "Nội dung tin (chỉ cần khi trang bị chặn, ví dụ VietnamWorks: Ctrl+A, Ctrl+C trên trang tin rồi dán)",
            height=140,
        )
        jd_set = st.selectbox("Đưa vào tập", list(SET_LABELS), format_func=SET_LABELS.get)
        submitted = st.form_submit_button("Xem trước", type="primary")
    if submitted:
        if not url.strip():
            st.error("Cần dán link tin tuyển dụng.")
        elif _url_key(url) in existing_urls(JD_DIR):
            st.info("Link này đã có trong data/raw/jd/.")
        else:
            preview(position, url, pasted, jd_set)
    draft = st.session_state.get(DRAFT)
    if draft is not None:
        draft_form(draft, st.session_state[DRAFT_POSITION])


def existing_tab() -> None:
    for item in collection_progress(JD_DIR):
        st.markdown(f"**{item.position}** · {len(item.files)} JD")
        if not item.files:
            st.caption("Chưa có JD nào.")
            continue
        rows = [
            {"File": name, "Tập": "đánh giá" if int(name[-6:-4]) <= 10 else "phát triển",
             "Tiêu đề": meta.get("title", ""), "Công ty": meta.get("company", ""),
             "Nguồn": meta.get("source", ""), "Ngôn ngữ": meta.get("language", ""),
             "Ngày lấy": meta.get("accessed", "")}
            for name, meta in item.files
        ]
        st.dataframe(rows, hide_index=True, use_container_width=True)
    st.caption("Lưu nhầm một tin: xóa file đó trong data/raw/jd/ (chỉ ngay sau khi lưu, trước khi gán nhãn).")


def main() -> None:
    st.set_page_config(page_title="Thu thập JD", page_icon=":material/work:", layout="wide")
    st.title("Thu thập JD cho bộ dữ liệu")
    st.caption("Công cụ cho sinh viên, chạy trên máy, không thuộc ứng dụng. Bạn chọn tin; công cụ "
               "chỉ tải đúng link bạn dán, một lần, rồi chờ bạn xem trước và bấm lưu.")
    sidebar_progress()
    guide, collect, existing = st.tabs(["1. Hướng dẫn và tiêu chí", "2. Nhập tin", "3. JD đã có"])
    with guide:
        guide_tab()
    with collect:
        import_tab()
    with existing:
        existing_tab()


main()
