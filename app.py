"""Giao diện Streamlit theo luồng sản phẩm (roadmap tuần 9), một trang, bốn bước:

1. Nhập CV (PDF hoặc dán văn bản), chọn vị trí, dán JD → "Phân tích".
2. Mức phù hợp (chỉ để tự tham khảo) và bảng kỹ năng theo ba nhãn minh chứng, kèm cảnh báo.
3. Người dùng tích kỹ năng họ thực sự có mà CV chưa ghi (confirmed_skills); danh sách này đi
   vào cả ba bước ở tab 4 (gợi ý sửa CV, lộ trình học, phỏng vấn mô phỏng).
4. Ba tab: lộ trình học (bật/tắt RAG), gợi ý sửa CV, phỏng vấn mô phỏng.

File này chỉ vẽ giao diện và giữ trạng thái phiên. Logic nằm ở career_rag/ (pipeline,
generation) và career_rag/ui/ (hàm hiển thị thuần, phân tích có đường lui sang bộ luật).

Quyền riêng tư: CV chỉ nằm trong st.session_state của phiên, không ghi đĩa, không cache bằng
st.cache_data. st.cache_resource chỉ dùng cho tài nguyên chung (danh mục kỹ năng, kho học liệu).
Mọi lỗi hiển thị qua errors.to_user_message, không in traceback.
"""
from __future__ import annotations

import logging
from typing import Any

import streamlit as st

from career_rag import config, errors, llm
from career_rag.generation import cv_suggestions, learning_path, mock_interview
from career_rag.ui import display, service

logger = logging.getLogger(__name__)

# Khóa st.session_state.
ANALYSIS = "analysis"
LEARNING = "learning_path_result"
SUGGESTIONS = "cv_suggestions_result"
INTERVIEW = "interview_session"
INTERVIEW_NOTE = "interview_resource_note"
INTERVIEW_CONFIRMED = "interview_confirmed_skills"
UPLOAD_NONCE = "upload_nonce"
CV_MODE = "cv_mode"
CV_TEXT = "cv_text_input"
JD_TEXT = "jd_text_input"
SAMPLE_JD = "sample_jd"
CONFIRM_PREFIX = "confirm::"
GENERATED_KEYS = (LEARNING, SUGGESTIONS, INTERVIEW, INTERVIEW_NOTE, INTERVIEW_CONFIRMED)

MODE_PDF = "Tải file PDF"
MODE_TEXT = "Dán văn bản CV"


# ---------------------------------------------------------------- tài nguyên dùng chung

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


# ---------------------------------------------------------------- tiện ích phiên

def show_error(exc: BaseException) -> None:
    """Hiện lỗi tiếng Việt an toàn; log chỉ ghi tên loại lỗi (không ghi nội dung có thể chứa CV)."""
    logger.warning("Lỗi khi xử lý yêu cầu: %s", type(exc).__name__)
    st.error(errors.to_user_message(exc))


def clear_session() -> None:
    """Xóa CV, JD, mọi kết quả khỏi phiên và cache bộ nhớ của lần gọi mô hình có dữ liệu cá nhân."""
    nonce = st.session_state.get(UPLOAD_NONCE, 0)
    st.session_state.clear()
    st.session_state[UPLOAD_NONCE] = nonce + 1  # đổi khóa để ô tải file trở về trống
    llm.clear_memory_cache()


def reset_generated() -> None:
    for key in list(st.session_state.keys()):
        if key in GENERATED_KEYS or str(key).startswith(CONFIRM_PREFIX):
            del st.session_state[key]


def load_sample_jd() -> None:
    sample = st.session_state.get(SAMPLE_JD)
    if sample is not None:
        try:
            st.session_state[JD_TEXT] = service.read_sample_jd(sample)
        except Exception as exc:
            show_error(exc)


# ---------------------------------------------------------------- bước 1: nhập liệu

def render_inputs(taxonomy: Any) -> None:
    st.header("1. CV, vị trí và mô tả công việc")
    mode = st.radio("Cách nhập CV", [MODE_PDF, MODE_TEXT], horizontal=True, key=CV_MODE)
    uploaded = None
    if mode == MODE_PDF:
        uploaded = st.file_uploader(
            "CV dạng PDF (PDF có lớp chữ; CV dạng ảnh hoặc bản scan chưa được hỗ trợ)",
            type=["pdf"], key=f"cv_pdf_{st.session_state.get(UPLOAD_NONCE, 0)}",
        )
    else:
        st.text_area("Nội dung CV", key=CV_TEXT, height=220)

    options = display.position_options(taxonomy.positions)
    if not options:
        st.error("Danh mục kỹ năng chưa có vị trí nào nên chưa thể phân tích.")
        st.stop()
    position = st.selectbox(
        "Vị trí muốn ứng tuyển", options, format_func=display.position_label, key="position"
    )

    samples = service.list_sample_jds(position)
    if samples:  # chỉ hiện khi đã có JD mẫu của tập phát triển
        st.selectbox(
            "Chọn nhanh một JD mẫu (tùy chọn)", [None, *samples], key=SAMPLE_JD,
            format_func=lambda sample: "— Tự dán JD —" if sample is None else sample.label,
            on_change=load_sample_jd,
        )
    st.text_area("Mô tả công việc (JD)", key=JD_TEXT, height=220)

    if st.button("Phân tích", type="primary"):
        if mode == MODE_PDF:
            cv_source: bytes | str = uploaded.getvalue() if uploaded is not None else b""
        else:
            cv_source = st.session_state.get(CV_TEXT, "")
        try:
            with st.spinner("Đang phân tích CV và JD..."):
                outcome = service.run_analysis(
                    cv_source, st.session_state.get(JD_TEXT, ""), position, get_taxonomy(),
                    related_skills=get_related_skills(),
                )
        except Exception as exc:
            show_error(exc)
        else:
            reset_generated()
            st.session_state[ANALYSIS] = outcome


# ---------------------------------------------------------------- bước 2–3: kết quả, xác nhận

def render_analysis(outcome: service.AnalysisOutcome) -> tuple[str, ...]:
    result = outcome.result
    report = result.gap_report
    st.header("2. Mức phù hợp và khoảng cách kỹ năng")
    st.caption(
        f"Vị trí: {display.position_label(result.position)}. "
        f"Bộ phân loại minh chứng đang dùng: {display.classifier_label(outcome.classifier)}."
    )
    if outcome.fallback_reason:
        st.warning(outcome.fallback_reason)
    for warning in result.warnings:
        st.warning(warning)

    st.metric("Mức phù hợp (chỉ để bạn tự tham khảo)", display.fit_score_text(report))
    st.caption(display.fit_explanation(report))
    st.info(display.FIT_DISCLAIMER)

    for _, title, rows in display.evidence_sections(report):
        st.subheader(title)
        if rows:
            st.dataframe(rows, hide_index=True)
        else:
            st.caption("Không có kỹ năng nào.")

    st.header("3. Xác nhận kỹ năng bạn thực sự có")
    skills = display.confirmable_skills(report)
    if not skills:
        st.caption("CV đã có minh chứng cho mọi kỹ năng JD yêu cầu; không cần xác nhận thêm.")
        return ()
    st.caption(display.CONFIRM_HELP)
    columns = st.columns(2)
    for index, skill in enumerate(skills):
        with columns[index % 2]:
            st.checkbox(display.skill_option_label(report, skill), key=CONFIRM_PREFIX + skill)
    return tuple(skill for skill in skills if st.session_state.get(CONFIRM_PREFIX + skill))


# ---------------------------------------------------------------- bước 4: ba tab

def render_learning_path(outcome: service.AnalysisOutcome, confirmed: tuple[str, ...]) -> None:
    use_rag = st.toggle(
        "Dùng RAG: truy xuất học liệu từ kho và dẫn nguồn", value=True, key="use_rag"
    )
    if st.button("Lập lộ trình học", key="btn_learning_path"):
        try:
            with st.spinner("Đang lập lộ trình học..."):
                collection = service.prepare_generation(use_rag, get_collection)
                path = learning_path.build_learning_path(
                    outcome.result.gap_report, outcome.result.position, use_rag=use_rag,
                    prerequisites=get_prerequisites(), collection=collection,
                    confirmed_skills=confirmed, taxonomy=get_taxonomy(),
                )
            st.session_state[LEARNING] = (path, confirmed)
        except Exception as exc:
            show_error(exc)

    stored = st.session_state.get(LEARNING)
    if stored is None:
        return
    path, used_confirmed = stored
    if used_confirmed != confirmed:
        st.warning(display.CONFIRMED_CHANGED_WARNING.format(what="lộ trình", button="Lập lộ trình học"))
    st.caption("Chế độ: " + ("có RAG (học liệu từ kho)" if path.use_rag else "không dùng RAG"))
    if path.message:
        st.info(path.message)
    if path.is_empty:
        return
    st.markdown(display.learning_path_markdown(path))
    st.markdown("##### Nguồn đã dùng")
    st.markdown(display.sources_markdown(path.sources))


def render_cv_suggestions(outcome: service.AnalysisOutcome, confirmed: tuple[str, ...]) -> None:
    st.caption(
        "Căn cứ của gợi ý: chính nội dung CV bạn đưa vào và JD đã chọn, không dùng tài liệu "
        "ngoài. Mỗi gợi ý kèm câu gốc trích từ CV; ứng dụng không thêm kỹ năng hay kinh nghiệm "
        "bạn chưa xác nhận ở bước 3."
    )
    if st.button("Tạo gợi ý sửa CV", key="btn_cv_suggestions"):
        try:
            with st.spinner("Đang tạo gợi ý sửa CV..."):
                service.prepare_generation(False, get_collection)
                suggestions = cv_suggestions.suggest_cv_edits(
                    outcome.result.cv_text, outcome.result.gap_report, outcome.result.position,
                    confirmed_skills=confirmed, taxonomy=get_taxonomy(),
                )
            st.session_state[SUGGESTIONS] = (suggestions, confirmed)
        except Exception as exc:
            show_error(exc)

    stored = st.session_state.get(SUGGESTIONS)
    if stored is None:
        return
    suggestions, used_confirmed = stored
    if used_confirmed != confirmed:
        st.warning(display.CONFIRMED_CHANGED_WARNING.format(what="gợi ý", button="Tạo gợi ý sửa CV"))
    if suggestions.message:
        st.info(suggestions.message)
    if suggestions.summary:
        st.markdown(suggestions.summary)
    for block in display.cv_edit_blocks(suggestions):
        st.markdown(block)
    note = display.rejected_note(suggestions)
    if note:
        st.caption(note)
    if suggestions.hints:
        st.markdown("##### Lời nhắc bổ sung minh chứng")
        st.markdown("\n".join(f"- {hint.text}" for hint in suggestions.hints))


def render_interview(outcome: service.AnalysisOutcome, confirmed: tuple[str, ...]) -> None:
    st.caption(mock_interview.FEEDBACK_DISCLAIMER)
    session = st.session_state.get(INTERVIEW)
    if session is None:
        n_questions = st.slider(
            "Số câu hỏi", 1, config.INTERVIEW_MAX_QUESTIONS, config.INTERVIEW_DEFAULT_QUESTIONS,
            key="n_questions",
        )
        if st.button("Bắt đầu phỏng vấn", key="btn_start_interview"):
            try:
                with st.spinner("Đang chuẩn bị câu hỏi..."):
                    service.prepare_generation(False, get_collection)
                    collection, resource_note = service.optional_resources(get_collection)
                    st.session_state[INTERVIEW] = mock_interview.start_interview(
                        outcome.result.gap_report, outcome.result.position,
                        n_questions=n_questions, attach_resources=collection is not None,
                        collection=collection, confirmed_skills=confirmed, taxonomy=get_taxonomy(),
                    )
                st.session_state[INTERVIEW_NOTE] = resource_note
                st.session_state[INTERVIEW_CONFIRMED] = confirmed
            except Exception as exc:
                show_error(exc)
        session = st.session_state.get(INTERVIEW)
        if session is None:
            return

    if session.message:
        st.info(session.message)
    if st.session_state.get(INTERVIEW_CONFIRMED, confirmed) != confirmed:
        st.warning(display.CONFIRMED_CHANGED_WARNING.format(
            what="bộ câu hỏi", button="Phỏng vấn lại từ đầu"
        ))
    if st.session_state.get(INTERVIEW_NOTE):
        st.caption("Câu hỏi không kèm học liệu tham khảo. " + st.session_state[INTERVIEW_NOTE])
    total = len(session.questions)
    for turn in session.turns:
        question = session.questions[turn.question_index]
        with st.expander(display.question_heading(question, total)):
            st.markdown(question.text)
            st.markdown(f"**Câu trả lời của bạn:** {turn.answer}")
            st.markdown(turn.feedback.to_markdown())

    current = session.current_question
    if current is not None:
        st.markdown(f"#### {display.question_heading(current, total)}")
        st.markdown(current.text)
        if current.sources:
            st.markdown("Học liệu tham khảo:\n" + display.sources_markdown(current.sources))
        elif current.note:
            st.caption(current.note)
        with st.form(f"answer_form_{current.index}", clear_on_submit=True):
            answer = st.text_area(
                "Câu trả lời của bạn", max_chars=config.INTERVIEW_MAX_ANSWER_CHARS, height=180
            )
            submitted = st.form_submit_button("Gửi câu trả lời")
        if submitted:
            try:
                errors.check_api_key()
                with st.spinner("Đang nhận xét câu trả lời..."):
                    new_session, feedback = mock_interview.submit_answer(session, answer)
            except Exception as exc:
                show_error(exc)
            else:
                if new_session is session:  # câu trả lời rỗng: không ghi thành một lượt
                    st.warning(feedback.message)
                else:
                    st.session_state[INTERVIEW] = new_session
                    st.rerun()
    elif total:
        st.success(mock_interview.FINISHED_MESSAGE)
        st.markdown("##### Học liệu tham khảo của phiên")
        st.markdown(display.sources_markdown(session.sources))

    if st.button("Phỏng vấn lại từ đầu", key="btn_reset_interview"):
        st.session_state.pop(INTERVIEW, None)
        st.session_state.pop(INTERVIEW_NOTE, None)
        st.session_state.pop(INTERVIEW_CONFIRMED, None)
        st.rerun()


# ---------------------------------------------------------------- trang

def main() -> None:
    st.set_page_config(page_title="AI hỗ trợ ứng tuyển & phát triển nghề nghiệp", page_icon="🧭")
    st.title("AI hỗ trợ ứng tuyển & phát triển nghề nghiệp")
    st.info(display.PRIVACY_NOTICE)
    with st.sidebar:
        st.button("Xóa dữ liệu phiên", on_click=clear_session, type="secondary")
        st.caption(f"Nhà cung cấp mô hình: {config.LLM_PROVIDER}")
        st.caption("Khóa luận tốt nghiệp — Nguyễn Ngọc Mạnh")

    try:
        taxonomy = get_taxonomy()
    except Exception as exc:
        show_error(exc)
        return

    render_inputs(taxonomy)
    outcome = st.session_state.get(ANALYSIS)
    if outcome is None:
        return
    confirmed = render_analysis(outcome)

    st.header("4. Lộ trình, gợi ý sửa CV và phỏng vấn mô phỏng")
    tab_path, tab_cv, tab_interview = st.tabs(["Lộ trình học", "Gợi ý sửa CV", "Phỏng vấn mô phỏng"])
    with tab_path:
        render_learning_path(outcome, confirmed)
    with tab_cv:
        render_cv_suggestions(outcome, confirmed)
    with tab_interview:
        render_interview(outcome, confirmed)


main()
