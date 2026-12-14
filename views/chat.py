"""Trang "Trò chuyện": dùng ứng dụng như một cuộc trò chuyện (trang chính).

Luồng do code điều khiển (career_rag/ui/chat_flow.py): gửi CV → gửi JD (link hoặc văn bản) →
kết quả phân tích ngay trong khung chat (tích kỹ năng bạn có, đổi vị trí) → lệnh lập lộ trình
học, gợi ý sửa CV, phỏng vấn thử, hoặc câu hỏi thêm (generation/chat_answer.py, chỉ dựa trên
kết quả phân tích và kho học liệu, có dẫn nguồn).

Mọi bước gọi lại đúng các hàm của trang "Từng bước" (service, learning_path, cv_suggestions,
mock_interview), nên kết quả đo ở Chương 3 không phụ thuộc giao diện.

Quyền riêng tư: CV, JD, tin nhắn chỉ nằm trong st.session_state của phiên (khóa có tiền tố
"chat_"), không ghi đĩa, không có tài khoản, không lưu lịch sử giữa các lần dùng.
"""
from __future__ import annotations

import dataclasses
import logging
import time
from typing import Any

import streamlit as st

from career_rag import config, errors, pipeline
from career_rag.extraction import jd_fetch
from career_rag.generation import chat_answer, cv_suggestions, learning_path, mock_interview
from career_rag.rag import kb_gaps
from career_rag.ui import chat_flow as flow
from career_rag.ui import chat_style, display, service, theme
from career_rag.ui.common import (
    get_collection, get_prerequisites, get_related_skills, get_taxonomy, log_error,
)

logger = logging.getLogger(__name__)

# Khóa st.session_state (tiền tố chat_ để không đụng trang "Từng bước").
MESSAGES = "chat_messages"
STAGE = "chat_stage"
CV_TEXT = "chat_cv_text"
JD_TEXT = "chat_jd_text"
JD_SOURCE = "chat_jd_source"
ANALYSIS = "chat_analysis"
ANALYSIS_ID = "chat_analysis_id"  # tăng mỗi lần phân tích; khóa ô tích theo lần phân tích
INTERVIEW = "chat_interview"
INTERVIEW_ID = "chat_interview_id"
PENDING = "chat_pending_action"
USE_RAG = "chat_use_rag"
N_QUESTIONS = "chat_n_questions"
REPOSITION = "chat_reposition"
REPOSITION_TITLE = "chat_reposition_title"
ASK_PREFIX = "ask::"  # hành động của nút hỏi nhanh: "ask::<câu hỏi>"
KIND_ANSWER = "answer"  # tin trả lời câu hỏi thêm (có hàng nút đánh giá)

#: Loại tin có dòng "Đã chạy xong … giây".
TIMED_KINDS = ("analysis", "learning_path", "cv_suggestions")

ACTION_LABELS = {
    flow.INTENT_LEARNING_PATH: "Lập lộ trình học",
    flow.INTENT_CV_SUGGESTIONS: "Gợi ý sửa CV",
    flow.INTENT_INTERVIEW: "Phỏng vấn thử",
    flow.INTENT_NEW_JD: "Phân tích JD khác",
}
ACTION_REINFORCE = "learning_path_reinforce"
ACTION_ICONS = {
    flow.INTENT_LEARNING_PATH: ":material/route:",
    flow.INTENT_CV_SUGGESTIONS: ":material/edit_document:",
    flow.INTENT_INTERVIEW: ":material/record_voice_over:",
    flow.INTENT_NEW_JD: ":material/swap_horiz:",
    ACTION_REINFORCE: ":material/update:",
}
#: Nhãn tiến trình (st.status) theo việc đang làm.
STATUS_LABELS = {
    flow.STAGE_NEED_CV: "Đang đọc CV…",
    flow.STAGE_NEED_JD: "Đang đọc JD, nhận diện vị trí và so khớp kỹ năng…",
    flow.STAGE_INTERVIEW: "Đang nhận xét câu trả lời…",
    flow.INTENT_LEARNING_PATH: "Đang truy xuất học liệu và lập lộ trình học…",
    ACTION_REINFORCE: "Đang cập nhật lộ trình theo kết quả phỏng vấn…",
    flow.INTENT_CV_SUGGESTIONS: "Đang soạn và hậu kiểm gợi ý sửa CV…",
    flow.INTENT_INTERVIEW: "Đang soạn câu hỏi phỏng vấn…",
    "reanalyze": "Đang phân tích lại với vị trí đã chọn…",
}


# ---------------------------------------------------------------- trạng thái

def init_state() -> None:
    if MESSAGES not in st.session_state:
        st.session_state[MESSAGES] = [flow.ChatMessage("assistant", text=flow.WELCOME_MESSAGE)]
        st.session_state[STAGE] = flow.STAGE_NEED_CV


def messages() -> list[flow.ChatMessage]:
    return st.session_state[MESSAGES]


def say(text: str = "", kind: str = "text", payload: Any = None,
        notes: tuple[str, ...] = (), sources: tuple[dict[str, str], ...] = ()) -> None:
    messages().append(flow.ChatMessage("assistant", kind, text, payload, notes, tuple(sources)))


def say_error(exc: BaseException) -> None:
    log_error(exc)
    say(errors.to_user_message(exc), kind="error")


def confirm_key(skill: str) -> str:
    return f"chat_confirm::{st.session_state.get(ANALYSIS_ID, 0)}::{skill}"


def reinforce_key(skill: str) -> str:
    return f"chat_reinforce::{st.session_state.get(INTERVIEW_ID, 0)}::{skill}"


def confirmed_skills() -> tuple[str, ...]:
    outcome = st.session_state.get(ANALYSIS)
    if outcome is None:
        return ()
    skills = display.confirmable_skills(outcome.result.gap_report)
    return tuple(skill for skill in skills if st.session_state.get(confirm_key(skill)))


def reinforce_skills() -> tuple[str, ...]:
    """Kỹ năng người dùng chọn đưa vào lộ trình sau phỏng vấn (mặc định: câu cần củng cố)."""
    session = st.session_state.get(INTERVIEW)
    chosen = []
    for skill, needs_work in display.reinforce_candidates(session):
        if st.session_state.get(reinforce_key(skill), needs_work):
            chosen.append(skill)
    return tuple(chosen)


def custom_kwargs(outcome: service.AnalysisOutcome) -> dict[str, bool]:
    return {"custom_position": True} if outcome.result.custom_position else {}


def queue_action(action: str) -> None:
    """Callback của nút gợi ý: ghi hành động để xử lý ở cuối lần chạy trang."""
    st.session_state[PENDING] = action


# ---------------------------------------------------------------- xử lý từng bước

def receive_cv(text: str, files: list[Any]) -> None:
    if files:
        if len(files) > 1:
            say(flow.ONLY_ONE_PDF_MESSAGE)
        source: bytes | str = files[0].getvalue()
    elif len(text.strip()) >= flow.MIN_CV_CHARS:
        source = text
    else:
        say(flow.NEED_CV_MESSAGE)
        return
    try:
        cv = pipeline.read_cv(source)  # CV lỗi (PDF ảnh, rỗng) thì báo ngay ở bước này
    except Exception as exc:
        say_error(exc)
        return
    st.session_state[CV_TEXT] = cv.text  # chỉ giữ văn bản trong phiên, không giữ file
    st.session_state[STAGE] = flow.STAGE_NEED_JD
    say(flow.ASK_JD_MESSAGE)


def receive_jd(text: str) -> None:
    source = None
    if flow.is_url(text):
        try:
            source = jd_fetch.fetch_jd(text.strip())
        except Exception as exc:
            say_error(exc)
            say(flow.NEED_JD_MESSAGE)
            return
        jd_text = source.text
    elif len(text.strip()) >= flow.MIN_JD_CHARS:
        jd_text = text
    else:
        say(flow.NEED_JD_MESSAGE)
        return
    run_analysis(display.POSITION_AUTO, jd_text, source)


def run_analysis(choice: str, jd_text: str, source: Any = None, custom_title: str = "") -> None:
    try:
        detection = service.resolve_position(
            choice, jd_text, get_taxonomy(), custom_title=custom_title,
            title_hint=source.title if source is not None else "",
        )
        outcome = service.analyze_for_position(
            st.session_state[CV_TEXT], jd_text, detection, get_taxonomy(),
            related_skills=get_related_skills(),
        )
    except Exception as exc:
        say_error(exc)
        if st.session_state.get(ANALYSIS) is None:
            say(flow.NEED_JD_MESSAGE)
        return
    st.session_state[ANALYSIS] = outcome
    st.session_state[ANALYSIS_ID] = st.session_state.get(ANALYSIS_ID, 0) + 1
    st.session_state[JD_TEXT] = jd_text
    st.session_state[JD_SOURCE] = source
    st.session_state.pop(INTERVIEW, None)
    st.session_state[STAGE] = flow.STAGE_READY
    notes = ()
    if source is not None:
        notes = (f"Nguồn JD: {source.title or 'Tin tuyển dụng'} — {source.url}", *source.notes)
    say(kind="analysis", payload=(outcome, st.session_state[ANALYSIS_ID]), notes=tuple(notes))
    say(flow.READY_MESSAGE)


def build_learning_path(with_reinforce: bool = False) -> None:
    outcome = st.session_state[ANALYSIS]
    use_rag = st.session_state.get(USE_RAG, True)
    confirmed = confirmed_skills()
    reinforce = reinforce_skills() if with_reinforce else ()
    searcher, web_note = service.web_searcher() if use_rag else (None, "")
    try:
        collection = service.prepare_generation(use_rag, get_collection)
        path = learning_path.build_learning_path(
            outcome.result.gap_report, outcome.result.position, use_rag=use_rag,
            prerequisites=get_prerequisites(), collection=collection,
            confirmed_skills=confirmed, taxonomy=get_taxonomy(), reinforce_skills=reinforce,
            web_search=searcher, **custom_kwargs(outcome),
        )
    except Exception as exc:
        say_error(exc)
        return
    kb_gaps.record_learning_gaps(path, get_taxonomy(), custom_position=outcome.result.custom_position)
    notes = tuple(note for note in (web_note,) if note)
    if outcome.result.custom_position:
        notes = (display.NO_MILESTONES_NOTE, *notes)
    say(kind="learning_path", payload=path, notes=notes)


def build_cv_suggestions() -> None:
    outcome = st.session_state[ANALYSIS]
    try:
        service.prepare_generation(False, get_collection)
        suggestions = cv_suggestions.suggest_cv_edits(
            outcome.result.cv_text, outcome.result.gap_report, outcome.result.position,
            confirmed_skills=confirmed_skills(), taxonomy=get_taxonomy(),
        )
    except Exception as exc:
        say_error(exc)
        return
    say(kind="cv_suggestions", payload=suggestions)


def start_interview() -> None:
    outcome = st.session_state[ANALYSIS]
    try:
        service.prepare_generation(False, get_collection)
        collection, resource_note = service.optional_resources(get_collection)
        session = mock_interview.start_interview(
            outcome.result.gap_report, outcome.result.position,
            n_questions=st.session_state.get(N_QUESTIONS, config.INTERVIEW_DEFAULT_QUESTIONS),
            attach_resources=collection is not None, collection=collection,
            confirmed_skills=confirmed_skills(), taxonomy=get_taxonomy(),
            cv_text=outcome.result.cv_text, **custom_kwargs(outcome),
        )
    except Exception as exc:
        say_error(exc)
        return
    st.session_state[INTERVIEW_ID] = st.session_state.get(INTERVIEW_ID, 0) + 1
    st.session_state[INTERVIEW] = session
    notes = [mock_interview.FEEDBACK_DISCLAIMER]
    if resource_note:
        notes.append("Câu hỏi không kèm học liệu tham khảo. " + resource_note)
    if session.message:
        say(session.message)
    if session.current_question is None:
        return
    say("Bắt đầu phỏng vấn thử. Gõ câu trả lời vào ô bên dưới; gõ \"dừng phỏng vấn\" để thoát.",
        notes=tuple(notes))
    st.session_state[STAGE] = flow.STAGE_INTERVIEW
    ask_current_question(session)


def ask_current_question(session: mock_interview.InterviewSession) -> None:
    question = session.current_question
    if question is not None:
        say(kind="interview_question", payload=(question, len(session.questions)))


def answer_interview(answer: str) -> None:
    session = st.session_state[INTERVIEW]
    try:
        errors.check_api_key()
        new_session, feedback = mock_interview.submit_answer(
            session, answer[: config.INTERVIEW_MAX_ANSWER_CHARS]
        )
    except Exception as exc:
        say_error(exc)
        return
    if new_session is session:  # câu trả lời rỗng: không ghi thành một lượt
        say(feedback.message)
        return
    st.session_state[INTERVIEW] = new_session
    turn = new_session.turns[-1]
    question = new_session.questions[turn.question_index]
    say(kind="interview_feedback", payload=(question, turn, st.session_state[INTERVIEW_ID]))
    if new_session.current_question is not None:
        ask_current_question(new_session)
        return
    st.session_state[STAGE] = flow.STAGE_READY
    say(mock_interview.FINISHED_MESSAGE, sources=tuple(new_session.sources))
    if reinforce_skills():
        say("Các kỹ năng đã tích \"Đưa vào lộ trình học\" sẽ được thêm khi bạn bấm "
            f"\"{display.REINFORCE_BUTTON}\".")


def answer_question(question: str) -> None:
    outcome = st.session_state[ANALYSIS]
    use_rag = st.session_state.get(USE_RAG, True)
    try:
        errors.check_api_key()
        collection = None
        if use_rag:
            collection, _ = service.optional_resources(get_collection)
        reply = chat_answer.answer_question(
            question, outcome.result.gap_report, outcome.result.position,
            confirmed_skills=confirmed_skills(), taxonomy=get_taxonomy(),
            collection=collection, custom_position=outcome.result.custom_position,
        )
    except Exception as exc:
        say_error(exc)
        return
    say(reply.answer, kind=KIND_ANSWER, notes=reply.notes,
        sources=reply.sources if reply.in_scope else ())


def handle_action(action: str) -> None:
    """Thực hiện một lệnh (từ nút gợi ý hoặc từ tin nhắn đã nhận diện)."""
    stage = st.session_state[STAGE]
    if action == flow.INTENT_HELP:
        say(flow.HELP_MESSAGE)
    elif action == flow.INTENT_NEW_CV:
        keep_rag = st.session_state.get(USE_RAG, True)
        for key in (CV_TEXT, JD_TEXT, JD_SOURCE, ANALYSIS, INTERVIEW):
            st.session_state.pop(key, None)
        st.session_state[USE_RAG] = keep_rag
        st.session_state[STAGE] = flow.STAGE_NEED_CV
        say(flow.ASK_NEW_CV_MESSAGE)
    elif action == flow.INTENT_STOP_INTERVIEW:
        if stage == flow.STAGE_INTERVIEW:
            st.session_state[STAGE] = flow.STAGE_READY
            say(flow.INTERVIEW_STOPPED_MESSAGE)
        else:
            say(flow.NOT_INTERVIEWING_MESSAGE)
    elif stage in (flow.STAGE_NEED_CV, flow.STAGE_NEED_JD):
        say(flow.NEED_CV_MESSAGE if stage == flow.STAGE_NEED_CV else flow.NEED_JD_MESSAGE)
    elif action == flow.INTENT_NEW_JD:
        st.session_state.pop(INTERVIEW, None)
        st.session_state[STAGE] = flow.STAGE_NEED_JD
        say(flow.ASK_NEW_JD_MESSAGE)
    elif action == flow.INTENT_LEARNING_PATH:
        build_learning_path()
    elif action == ACTION_REINFORCE:
        build_learning_path(with_reinforce=True)
    elif action == flow.INTENT_CV_SUGGESTIONS:
        build_cv_suggestions()
    elif action == flow.INTENT_INTERVIEW:
        start_interview()


def handle_message(text: str, files: list[Any]) -> None:
    stage = st.session_state[STAGE]
    shown = text if text else ""
    if files:
        shown = (shown + "\n\n" if shown else "") + f"📎 {files[0].name}"
    messages().append(flow.ChatMessage("user", text=shown))

    intent = flow.detect_intent(text, stage)
    if intent in (flow.INTENT_HELP, flow.INTENT_NEW_CV, flow.INTENT_STOP_INTERVIEW) or (
        intent != flow.INTENT_QUESTION and stage == flow.STAGE_READY
    ):
        handle_action(intent)
    elif stage == flow.STAGE_NEED_CV:
        receive_cv(text, files)
    elif stage == flow.STAGE_NEED_JD:
        receive_jd(text)
    elif stage == flow.STAGE_INTERVIEW:
        answer_interview(text)
    else:
        answer_question(text)


# ---------------------------------------------------------------- vẽ tin nhắn

def render_notes(message: flow.ChatMessage) -> None:
    for note in message.notes:
        st.caption(note)
    if message.sources:
        st.markdown(theme.group_label_html("Nguồn", "neutral"), unsafe_allow_html=True)
        st.markdown(display.sources_markdown(message.sources))


def html_block(fragment: str) -> None:
    st.markdown(fragment, unsafe_allow_html=True)


def render_analysis(outcome: service.AnalysisOutcome, analysis_id: int, latest: bool,
                    index: int) -> None:
    result = outcome.result
    report = result.gap_report
    detection = outcome.detection
    html_block(theme.card_header_html(
        "Kết quả so khớp CV với JD", "analysis", pill=display.fit_pill_text(report),
    ))
    with st.container(key=f"cr_inset_pos_{index}"):
        st.markdown(f"**{md_position(result)}**")
        st.caption(
            display.detection_caption(
                result.position, result.custom_position, detection.method if detection else None
            )
            + f" Bộ phân loại minh chứng: {display.classifier_label(outcome.classifier)}."
        )
    if detection is not None and detection.note:
        st.warning(detection.note)
    if result.custom_position:
        st.warning(display.UNEVALUATED_POSITION_NOTE)
    if outcome.fallback_reason:
        st.warning(outcome.fallback_reason)
    for warning in result.warnings:
        st.warning(warning)
    st.markdown(display.analysis_summary(report))
    st.caption(display.FIT_DISCLAIMER)
    tones = {"evidenced": "ok", "partial": "warn", "missing": "error"}
    has_confirmable = False
    for label, title in display.EVIDENCE_GROUP_TITLES.items():
        items = display.skill_group(report, label)
        if not items:
            continue
        html_block(theme.group_label_html(f"{title} · {len(items)}", tones[label]))
        for row, item in enumerate(items):
            line = display.skill_line(item)
            if label == "evidenced" or not latest:
                st.markdown(line)
                continue
            has_confirmable = True
            skill = item.requirement.canonical
            with st.container(horizontal=True, key=f"cr_skillrow_{index}_{label}_{row}"):
                st.markdown(line, width="stretch")
                st.checkbox("Tôi có kỹ năng này", key=confirm_key(skill), width="content",
                            help=display.skill_option_label(report, skill))
    if has_confirmable:
        st.caption(display.CONFIRM_SHORT_HELP)
    with st.expander("Bảng kỹ năng theo minh chứng (đầy đủ trích dẫn và điểm)"):
        st.caption(
            f"Mức phù hợp {display.fit_score_text(report)}. " + display.fit_explanation(report)
        )
        for _, title, rows in display.evidence_sections(report):
            st.markdown(f"**{title}**")
            if rows:
                st.dataframe(rows, hide_index=True)
            else:
                st.caption("Không có kỹ năng nào.")
    if not latest:
        st.caption("Đây là kết quả của lần phân tích trước.")
        return
    render_reposition(outcome)
    render_quick_asks(report)


def md_position(result: Any) -> str:
    return display.md_escape(display.result_position_label(result.position, result.custom_position))


def quick_questions(report: Any) -> list[str]:
    """Câu hỏi nhanh gợi ý dưới thẻ kết quả, dựng từ kỹ năng còn thiếu."""
    missing = [item.requirement.canonical for item in display.skill_group(report, "missing")]
    partial = [item.requirement.canonical for item in display.skill_group(report, "partial")]
    questions = []
    if missing:
        questions.append(f"Vì sao tôi thiếu {missing[0]}?")
    target = (missing[1:] or partial or missing)[:1]
    if target:
        questions.append(f"Nên học {target[0]} ở đâu?")
    if missing or partial:
        questions.append("Kỹ năng nào nên học trước?")
    return questions


def render_quick_asks(report: Any) -> None:
    questions = quick_questions(report)
    if not questions or st.session_state.get(STAGE) != flow.STAGE_READY:
        return
    with st.container(horizontal=True, key="cr_quickask"):
        st.caption("Hỏi nhanh:")
        for number, question in enumerate(questions):
            st.button(question, key=f"chat_quickask_{number}", on_click=queue_action,
                      args=(ASK_PREFIX + question,))


def render_reposition(outcome: service.AnalysisOutcome) -> None:
    result = outcome.result
    with st.expander("Đổi vị trí rồi phân tích lại"):
        choices = display.position_choice_options(get_taxonomy().positions, include_auto=False)
        current = display.POSITION_OTHER if result.custom_position else result.position
        choice = st.selectbox(
            "Vị trí", choices, index=choices.index(current) if current in choices else 0,
            format_func=display.position_choice_label, key=REPOSITION,
        )
        if choice == display.POSITION_OTHER:
            st.text_input("Tên vị trí", value=result.position if result.custom_position else "",
                          key=REPOSITION_TITLE)
        if st.button("Phân tích lại với vị trí này", key="chat_btn_reanalyze"):
            st.session_state[PENDING] = "reanalyze"


def render_answer_actions(index: int, document: str = "", file_name: str = "") -> None:
    """Hàng nút dưới câu trả lời: tải về Markdown (nếu có) và đánh giá 👍/👎 (chỉ lưu trong phiên)."""
    with st.container(horizontal=True, key=f"cr_actions_{index}"):
        if document:
            st.download_button("Tải về (.md)", document, file_name=file_name,
                               mime="text/markdown", icon=":material/download:",
                               key=f"chat_dl_{index}", on_click="ignore")
        st.feedback("thumbs", key=f"chat_fb_{index}")


def render_learning_path(path: learning_path.LearningPath, index: int) -> None:
    label = display.position_label(path.position)
    weeks = display.path_total_weeks(path)
    html_block(theme.card_header_html(
        f"Lộ trình học — {label}", "path", pill=f"khoảng {weeks} tuần" if weeks else "",
    ))
    st.caption("Chế độ: " + ("có RAG (học liệu từ kho)" if path.use_rag else "không dùng RAG"))
    if path.message:
        st.info(path.message)
    if path.is_empty:
        return
    for line in display.learning_intro_lines(path):
        st.markdown(line)
    current_stage = None
    for step in path.steps:
        if step.stage != current_stage:
            current_stage = step.stage
            stage = display.find_stage(path, step.stage)
            if stage is not None:
                html_block(theme.stage_header_html(stage.number, stage.title, stage.total_weeks))
                if stage.goal:
                    st.markdown(f"**Mục tiêu đầu ra:** {stage.goal}")
        with st.container(key=f"cr_inset_step_{index}_{step.order}"):
            st.markdown(display.learning_step_markdown(step))
    count = len({(s.get("url") or s.get("title")) for s in (*path.sources, *path.web_sources)})
    html_block(theme.group_label_html(f"Nguồn đã dùng ({count})", "neutral"))
    with st.container(key=f"cr_inset_src_{index}"):
        st.markdown(display.path_sources_markdown(path))
    render_answer_actions(index, display.learning_path_document(path, label), "lo-trinh-hoc.md")


def render_cv_suggestions(suggestions: cv_suggestions.CVSuggestions, index: int) -> None:
    html_block(theme.card_header_html("Gợi ý sửa CV cho vị trí này", "cv"))
    st.caption(
        "Căn cứ: nội dung CV bạn đưa vào và JD đã chọn. Mỗi gợi ý kèm câu gốc trích từ CV; ứng "
        "dụng không thêm kỹ năng hay kinh nghiệm bạn chưa xác nhận."
    )
    if suggestions.message:
        st.info(suggestions.message)
    if suggestions.summary:
        st.markdown(suggestions.summary)
    for number, edit in enumerate(suggestions.edits, start=1):
        with st.container(key=f"cr_inset_cv_{index}_{number}"):
            html_block(theme.group_label_html(
                f"Gợi ý {number} · Mục {display.cv_section_label(edit.section)}", "cv"
            ))
            st.markdown(display.cv_edit_body(edit))
    note = display.rejected_note(suggestions)
    if note:
        st.caption(note)
    if suggestions.hints:
        html_block(theme.group_label_html("Lời nhắc bổ sung minh chứng", "cv"))
        st.markdown("\n".join(f"- {hint.text}" for hint in suggestions.hints))
    if suggestions.edits or suggestions.hints:
        document = display.cv_suggestions_document(
            suggestions, display.position_label(suggestions.position)
        )
        render_answer_actions(index, document, "goi-y-sua-cv.md")


def render_question(question: mock_interview.InterviewQuestion, total: int, current: bool) -> None:
    kind = mock_interview.QUESTION_KIND_DISPLAY.get(question.kind, question.kind)
    html_block(theme.question_head_html(question.index + 1, total, question.skill, kind, current))
    with st.container(key=f"cr_question_{question.index}"):
        st.markdown(question.text)
    if question.cv_quote:
        st.caption(display.cv_quote_line(question))
    if question.sources:
        st.markdown("Học liệu tham khảo:\n" + display.sources_markdown(question.sources))
    elif question.note:
        st.caption(question.note)
    if current:
        st.caption("Trả lời bằng cách gõ vào ô bên dưới. Không có đồng hồ đếm giờ — cứ viết như "
                   "đang nói.")


def render_feedback(question: mock_interview.InterviewQuestion, turn: Any, interview_id: int) -> None:
    feedback = turn.feedback
    html_block(theme.card_header_html(f"Nhận xét câu {question.index + 1}", "interview"))
    if feedback.message:
        st.markdown(f"_{feedback.message}_")
    for tone, title, body in display.feedback_sections(feedback):
        html_block(theme.group_label_html(title, tone))
        st.markdown(body)
    st.caption(mock_interview.FEEDBACK_DISCLAIMER)
    if interview_id != st.session_state.get(INTERVIEW_ID):
        return  # phiên phỏng vấn cũ: chỉ hiện nhận xét
    skill = question.skill
    needs_work = feedback.needs_work
    if needs_work:
        st.caption(display.reinforce_hint(skill))
    st.checkbox(display.REINFORCE_CHECKBOX_LABEL.format(skill=skill), value=needs_work,
                key=reinforce_key(skill))


def render_message(message: flow.ChatMessage, index: int, latest_analysis_id: int,
                   current_question: int) -> None:
    avatar = theme.AVATAR_USER if message.role == "user" else theme.AVATAR_ASSISTANT
    with st.chat_message(message.role, avatar=avatar):
        if message.kind == "error":
            st.error(message.text)
        elif message.kind == "analysis":
            outcome, analysis_id = message.payload
            render_analysis(outcome, analysis_id, analysis_id == latest_analysis_id, index)
        elif message.kind == "learning_path":
            render_learning_path(message.payload, index)
        elif message.kind == "cv_suggestions":
            render_cv_suggestions(message.payload, index)
        elif message.kind == "interview_question":
            render_question(*message.payload, current=index == current_question)
        elif message.kind == "interview_feedback":
            render_feedback(*message.payload)
        elif message.text:
            st.markdown(message.text)
        render_notes(message)
        if message.kind == KIND_ANSWER:
            render_answer_actions(index)


def render_quick_actions() -> None:
    """Nút gợi ý dạng viên thuốc màu (career_rag/ui/chat_style.py), xếp ngang ngay trên ô nhập."""
    stage = st.session_state[STAGE]
    if stage == flow.STAGE_INTERVIEW:
        with st.container(horizontal=True, key="chat_actions"):
            st.button("Dừng phỏng vấn", key="chat_act_stop", icon=":material/stop_circle:",
                      on_click=queue_action, args=(flow.INTENT_STOP_INTERVIEW,))
        return
    if stage != flow.STAGE_READY:
        return
    actions = list(ACTION_LABELS.items())
    if st.session_state.get(INTERVIEW) is not None and reinforce_skills():
        actions.insert(0, (ACTION_REINFORCE, display.REINFORCE_BUTTON))
    with st.container(horizontal=True, key="chat_actions"):
        for action, label in actions:
            st.button(label, key=f"chat_act_{action}", icon=ACTION_ICONS.get(action),
                      on_click=queue_action, args=(action,))


def current_status() -> list[theme.StatusItem]:
    """Trạng thái hiện tại cho thanh viên thuốc: bước, CV, JD, RAG."""
    jd_label = None
    if st.session_state.get(ANALYSIS) is not None or st.session_state.get(JD_TEXT):
        source = st.session_state.get(JD_SOURCE)
        jd_label = (getattr(source, "title", "") or "") if source is not None else ""
        if not jd_label and st.session_state.get(ANALYSIS) is not None:
            result = st.session_state[ANALYSIS].result
            jd_label = display.result_position_label(result.position, result.custom_position)
    return theme.status_items(
        st.session_state[STAGE], bool(st.session_state.get(CV_TEXT)), jd_label,
        st.session_state.get(USE_RAG, True),
    )


def status_label(action: str | None, text: str, stage: str) -> str:
    """Nhãn của khung tiến trình st.status theo việc sắp làm."""
    if action and action.startswith(ASK_PREFIX):
        return "Đang trả lời câu hỏi…"
    if action:
        return STATUS_LABELS.get(action, "Đang xử lý…")
    if stage == flow.STAGE_READY:
        intent = flow.detect_intent(text, stage)
        return STATUS_LABELS.get(intent, "Đang trả lời câu hỏi…")
    return STATUS_LABELS.get(stage, "Đang xử lý…")


def elapsed_note(seconds: float) -> str:
    return f"Đã chạy xong · {seconds:.1f} giây".replace(".", ",")


def stamp_elapsed(before: int, seconds: float) -> None:
    """Ghi thời gian xử lý vào các thẻ kết quả vừa sinh (phân tích, lộ trình, sửa CV)."""
    items = messages()
    for index in range(before, len(items)):
        message = items[index]
        if message.kind in TIMED_KINDS:
            items[index] = dataclasses.replace(message, notes=(*message.notes, elapsed_note(seconds)))


def ask_quick_question(question: str) -> None:
    """Nút hỏi nhanh: ghi câu hỏi như người dùng tự gõ rồi trả lời."""
    messages().append(flow.ChatMessage("user", text=question))
    if st.session_state.get(STAGE) != flow.STAGE_READY or st.session_state.get(ANALYSIS) is None:
        say(flow.READY_MESSAGE)
        return
    answer_question(question)


def read_chat_input(value: Any) -> tuple[str, list[Any]]:
    """Giá trị của st.chat_input (chuỗi, hoặc đối tượng có .text và .files khi cho đính kèm)."""
    if value is None:
        return "", []
    if isinstance(value, str):
        return value, []
    text = getattr(value, "text", "") or ""
    files = list(getattr(value, "files", None) or [])
    return text, files


# ---------------------------------------------------------------- trang

def main() -> None:
    init_state()
    st.markdown(chat_style.chat_css(), unsafe_allow_html=True)
    status = current_status()
    with st.sidebar:
        st.markdown(theme.sidebar_status_html(status), unsafe_allow_html=True)
        st.toggle("Dùng RAG: học liệu từ kho, có dẫn nguồn", value=True, key=USE_RAG)
        st.slider("Số câu hỏi phỏng vấn", 1, config.INTERVIEW_MAX_QUESTIONS,
                  config.INTERVIEW_DEFAULT_QUESTIONS, key=N_QUESTIONS)

    st.markdown(theme.status_bar_html(status), unsafe_allow_html=True)
    latest_id = st.session_state.get(ANALYSIS_ID, 0) if st.session_state.get(ANALYSIS) else -1
    current_question = -1
    if st.session_state[STAGE] == flow.STAGE_INTERVIEW:
        current_question = max(
            (i for i, m in enumerate(messages()) if m.kind == "interview_question"), default=-1
        )
    for index, message in enumerate(messages()):
        render_message(message, index, latest_id, current_question)

    stage = st.session_state[STAGE]
    placeholder = {
        flow.STAGE_NEED_CV: "Đính kèm CV (PDF) hoặc dán nội dung CV…",
        flow.STAGE_NEED_JD: "Dán link tin tuyển dụng hoặc nội dung JD…",
        flow.STAGE_INTERVIEW: "Gõ câu trả lời phỏng vấn…",
    }.get(stage, "Gõ lệnh hoặc câu hỏi về kết quả…")
    value = st.chat_input(
        placeholder, accept_file=stage == flow.STAGE_NEED_CV, file_type=["pdf"],
        max_chars=flow.MAX_MESSAGE_CHARS, key="chat_input",
    )
    render_quick_actions()

    action = st.session_state.pop(PENDING, None)
    text, files = read_chat_input(value)
    if not action and not text.strip() and not files:
        return
    before = len(messages())
    started = time.monotonic()
    with st.chat_message("assistant", avatar=theme.AVATAR_ASSISTANT):
        with st.status(status_label(action, text, stage), expanded=False) as box:
            if action == "reanalyze":
                run_analysis(
                    st.session_state.get(REPOSITION, display.POSITION_OTHER),
                    st.session_state.get(JD_TEXT, ""), st.session_state.get(JD_SOURCE),
                    custom_title=st.session_state.get(REPOSITION_TITLE, ""),
                )
            elif action and action.startswith(ASK_PREFIX):
                ask_quick_question(action[len(ASK_PREFIX):])
            elif action:
                handle_action(action)
            else:
                handle_message(text, files)
            box.update(label="Xong", state="complete")
    stamp_elapsed(before, time.monotonic() - started)
    st.rerun()


main()
