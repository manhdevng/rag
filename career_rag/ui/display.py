"""Hàm thuần dựng nội dung hiển thị (tiếng Việt) từ kết quả phân tích và sinh nội dung.

Không import streamlit, không gọi mô hình: chỉ biến dữ liệu thành chuỗi Markdown hoặc danh sách
dòng (list[dict]) để app.py đưa vào st.markdown / st.dataframe. Nhờ vậy test được bằng pytest.

Mọi link hiển thị đều lấy từ `sources` mà các hàm sinh nội dung trả về (tức từ kho học liệu);
module này không tạo link nào.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from career_rag.generation.cv_suggestions import CVSuggestions
from career_rag.generation.learning_path import (
    KB_SOURCE_LABEL,
    REINFORCE_STEP_NOTE,
    WEB_SOURCE_LABEL,
    LearningPath,
)
from career_rag.generation.mock_interview import (
    CV_QUOTE_LABEL,
    QUESTION_KIND_DISPLAY,
    REINFORCE_HINT,
    InterviewQuestion,
    InterviewSession,
)
from career_rag.matching.gap import EVIDENCE_CREDITS, LEVEL_WEIGHTS, GapReport
from career_rag.matching.schema import EVIDENCE_DISPLAY, EVIDENCE_LABELS, LEVEL_DISPLAY

# Nhãn tiếng Việt của các vị trí đã chốt ở ADR 0001 mục 2. Vị trí có trong danh mục mà chưa có
# nhãn ở đây thì hiển thị bằng mã.
POSITION_LABELS: dict[str, str] = {
    "backend": "Lập trình viên Backend (Python)",
    "data_analyst": "Chuyên viên Phân tích dữ liệu (Data Analyst)",
    "digital_mkt": "Chuyên viên Digital Marketing",
}

# Hai lựa chọn đặc biệt của ô chọn vị trí (không phải mã vị trí; mã vị trí đọc từ danh mục).
POSITION_AUTO = "__auto__"
POSITION_OTHER = "__other__"
POSITION_CHOICE_LABELS: dict[str, str] = {
    POSITION_AUTO: "Tự nhận diện từ JD",
    POSITION_OTHER: "Vị trí khác…",
}
DETECTION_METHOD_DISPLAY: dict[str, str] = {
    "llm": "mô hình nhận diện từ JD",
    "rules": "đoán bằng luật (đếm kỹ năng trong JD)",
    "user": "bạn tự chọn",
}
UNEVALUATED_POSITION_NOTE = "Vị trí này chưa được đánh giá định lượng; kết quả chỉ để tham khảo."
NO_MILESTONES_NOTE = (
    "Chưa có dữ liệu mốc nghề nghiệp 1–2 năm cho vị trí này, nên ứng dụng không gợi ý hướng phát "
    "triển theo mốc."
)

# Tên hiển thị của bộ phân loại minh chứng, theo `name` của backend ("llm" hoặc "rule").
CLASSIFIER_DISPLAY: dict[str, str] = {
    "llm": "mô hình ngôn ngữ (LLM)",
    "rule": "bộ luật (rule-based, không gọi mô hình)",
    "rules": "bộ luật (rule-based, không gọi mô hình)",
}

# Tiêu đề ba nhóm của bảng kỹ năng, theo thứ tự EVIDENCE_LABELS.
EVIDENCE_SECTION_TITLES: dict[str, str] = {
    "evidenced": "Có minh chứng",
    "partial": "Một phần (mới liệt kê hoặc chỉ có kỹ năng gần)",
    "missing": "Còn thiếu (chưa thấy trong CV)",
}

PRIVACY_NOTICE = (
    "Quyền riêng tư: CV của bạn chỉ được dùng trong phiên làm việc này, không được lưu xuống "
    "đĩa. Nội dung CV và JD được gửi tới nhà cung cấp mô hình ngôn ngữ qua API để phân tích. "
    "Bấm \"Xóa dữ liệu phiên\" để xóa CV và mọi kết quả khỏi phiên."
)
FIT_DISCLAIMER = (
    "Mức phù hợp chỉ để bạn tự tham khảo xem CV đang thể hiện được bao nhiêu phần yêu cầu của "
    "JD này. Đây không phải điểm tuyển dụng, không xếp hạng ứng viên và không dự đoán kết quả "
    "ứng tuyển."
)
JD_NEEDS_MODEL_NOTE = (
    "Bước trích yêu cầu kỹ năng từ JD cần mô hình ngôn ngữ; hiện ứng dụng chưa có cách trích "
    "bằng bộ luật thay thế, nên chưa thể phân tích khi thiếu khóa API."
)
NO_KEY_FALLBACK_NOTE = (
    "Chưa cấu hình khóa API nên minh chứng trong CV được phân loại bằng bộ luật (rule-based)."
)
LLM_FAILED_FALLBACK_NOTE = (
    "Bộ phân loại minh chứng bằng mô hình gặp lỗi ({kind}), có thể do hết hạn mức gọi mô hình; "
    "ứng dụng đã tự chuyển sang bộ luật (rule-based). Kết quả minh chứng có thể kém chính xác hơn."
)
NO_SOURCES_USED_NOTE = (
    "Không có học liệu nào được dẫn nguồn trong kết quả này; ứng dụng không tự tạo nguồn."
)
CONFIRM_HELP = (
    "Tích vào kỹ năng bạn THỰC SỰ có nhưng CV chưa ghi hoặc chưa thể hiện rõ. Chỉ kỹ năng đã tích "
    "mới được phép xuất hiện trong câu đề xuất ở phần gợi ý sửa CV; ứng dụng không tự thêm kỹ năng "
    "bạn chưa xác nhận. Kỹ năng đã tích cũng không được đưa vào lộ trình học, và trong phỏng vấn "
    "mô phỏng bạn sẽ được hỏi để chứng minh kỹ năng đó thay vì hỏi kiến thức nền."
)
CONFIRMED_CHANGED_WARNING = (
    "Bạn đã đổi danh sách kỹ năng xác nhận sau khi tạo {what}; bấm \"{button}\" để tạo lại theo "
    "danh sách mới."
)
# Kỹ năng cần củng cố chọn từ phỏng vấn mô phỏng (việc 2b). Không phải điểm hay kết luận.
REINFORCE_CHECKBOX_LABEL = "Đưa {skill} vào lộ trình học"
REINFORCE_BUTTON = "Cập nhật lộ trình theo kết quả phỏng vấn"
REINFORCE_SELECTED_NOTE = (
    "Từ phỏng vấn mô phỏng, bạn đã chọn đưa vào lộ trình học (giai đoạn Củng cố): {skills}. "
    "Bấm \"" + REINFORCE_BUTTON + "\" để lập lộ trình có các kỹ năng này."
)
REINFORCE_CHANGED_WARNING = (
    "Bạn đã đổi lựa chọn kỹ năng cần củng cố từ phỏng vấn sau khi lập lộ trình; bấm "
    "\"" + REINFORCE_BUTTON + "\" để lập lại theo lựa chọn mới."
)


def position_label(code: str) -> str:
    """Nhãn tiếng Việt của mã vị trí; chưa có nhãn thì trả lại chính mã."""
    return POSITION_LABELS.get(code, code)


def position_options(available: Iterable[str]) -> list[str]:
    """Mã vị trí để chọn: vị trí đã chốt trước (theo thứ tự POSITION_LABELS), rồi vị trí khác."""
    available_set = set(available)
    known = [code for code in POSITION_LABELS if code in available_set]
    extra = sorted(available_set - set(POSITION_LABELS))
    return known + extra


def position_choice_options(available: Iterable[str], include_auto: bool = True) -> list[str]:
    """Lựa chọn của ô vị trí: "Tự nhận diện" (tùy chọn), vị trí trong danh mục, "Vị trí khác…"."""
    head = [POSITION_AUTO] if include_auto else []
    return head + position_options(available) + [POSITION_OTHER]


def position_choice_label(choice: str) -> str:
    """Nhãn của một lựa chọn trong ô vị trí."""
    return POSITION_CHOICE_LABELS.get(choice) or position_label(choice)


def result_position_label(position: str, custom_position: bool) -> str:
    """Nhãn vị trí của một kết quả: vị trí khác hiển thị đúng tên đã nhập/nhận diện."""
    return f"{position} (vị trí khác)" if custom_position else position_label(position)


def detection_caption(position: str, custom_position: bool, method: str | None) -> str:
    """Dòng "Vị trí: ..." ở bước 2, kèm cách xác định vị trí nếu có."""
    text = f"Vị trí: {result_position_label(position, custom_position)}"
    if method:
        text += f" — {DETECTION_METHOD_DISPLAY.get(method, method)}"
    return text + "."


def classifier_label(name: str) -> str:
    return CLASSIFIER_DISPLAY.get(name, name)


# ---------------------------------------------------------------- mức phù hợp và bảng kỹ năng

def fit_score_text(report: GapReport) -> str:
    """Mức phù hợp dạng phần trăm làm tròn, hoặc thông báo khi chưa tính được."""
    score = report.fit_score
    if score is None:
        return "Chưa tính được"
    return f"{round(score * 100)}%"


def fit_explanation(report: GapReport) -> str:
    """Giải thích ngắn cách tính mức phù hợp, dựng từ chính các hằng số của gap.py."""
    required = LEVEL_WEIGHTS["required"]
    preferred = LEVEL_WEIGHTS["preferred"]
    partial = EVIDENCE_CREDITS["partial"]
    text = (
        f"Cách tính: kỹ năng bắt buộc có trọng số {required:g}, kỹ năng ưu tiên {preferred:g}. "
        f"Kỹ năng có minh chứng được tính đủ trọng số, một phần được tính {partial:g} lần, còn "
        "thiếu được 0. Mức phù hợp = tổng điểm đạt ÷ tổng điểm tối đa. Nhóm \"chọn một trong "
        "nhiều\" của JD chỉ tính một lần, theo kỹ năng có minh chứng tốt nhất."
    )
    if report.fit_score is None:
        return report.message or text
    return f"{text} Với JD này: {report.earned_points:g}/{report.max_points:g} điểm."


def gap_rows(report: GapReport, evidence: str) -> list[dict[str, str]]:
    """Các dòng bảng cho một nhãn minh chứng: kỹ năng, mức yêu cầu, câu trích từ CV, ghi chú."""
    rows = []
    for item in report.items_by(evidence=evidence):
        rows.append({
            "Kỹ năng": item.requirement.canonical,
            "Mức yêu cầu": LEVEL_DISPLAY[item.requirement.level],
            "Trích từ CV": item.evidence.quote or "—",
            "Điểm": f"{item.points:g}/{item.max_points:g}",
            "Ghi chú": " ".join(part for part in (item.evidence.note, item.note) if part),
        })
    return rows


def evidence_sections(report: GapReport) -> list[tuple[str, str, list[dict[str, str]]]]:
    """Ba nhóm (mã nhãn, tiêu đề kèm số lượng, các dòng) theo thứ tự có minh chứng → còn thiếu."""
    sections = []
    for label in EVIDENCE_LABELS:
        rows = gap_rows(report, label)
        sections.append((label, f"{EVIDENCE_SECTION_TITLES[label]} — {len(rows)} kỹ năng", rows))
    return sections


def confirmable_skills(report: GapReport) -> list[str]:
    """Kỹ năng người dùng có thể tự xác nhận: mọi kỹ năng JD chưa có minh chứng, theo thứ tự JD."""
    seen: set[str] = set()
    skills = []
    for item in report.items:
        skill = item.requirement.canonical
        if item.evidence.evidence != "evidenced" and skill not in seen:
            seen.add(skill)
            skills.append(skill)
    return skills


def skill_option_label(report: GapReport, skill: str) -> str:
    """Nhãn ô tích xác nhận: tên kỹ năng kèm mức yêu cầu và hiện trạng trong CV."""
    for item in report.items:
        if item.requirement.canonical == skill:
            return (
                f"{skill} ({LEVEL_DISPLAY[item.requirement.level].lower()}; "
                f"{EVIDENCE_DISPLAY[item.evidence.evidence].lower()})"
            )
    return skill


# ---------------------------------------------------------------- nguồn

def format_source(source: Mapping[str, str]) -> str:
    """Một nguồn dạng Markdown: [tên](link) — nhà phát hành."""
    title = (source.get("title") or source.get("url") or "").strip()
    url = (source.get("url") or "").strip()
    publisher = (source.get("publisher") or "").strip()
    text = f"[{title}]({url})" if url else title
    return f"{text} — {publisher}" if publisher else text


def sources_markdown(sources: Sequence[Mapping[str, str]], empty_note: str = NO_SOURCES_USED_NOTE) -> str:
    """Danh sách nguồn dạng gạch đầu dòng, không trùng link; rỗng thì nói rõ là không có nguồn."""
    seen: set[str] = set()
    lines = []
    for source in sources:
        key = (source.get("url") or source.get("title") or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        lines.append(f"- {format_source(source)}")
    return "\n".join(lines) if lines else f"_{empty_note}_"


# ---------------------------------------------------------------- lộ trình học

def stage_heading(path: LearningPath, number: int) -> str:
    """Tiêu đề một giai đoạn kèm tổng số tuần và mục tiêu đầu ra; rỗng nếu không có giai đoạn đó."""
    for stage in path.stages:
        if stage.number == number:
            weeks = f" — khoảng {stage.total_weeks} tuần" if stage.total_weeks is not None else ""
            text = f"### Giai đoạn {stage.number}. {stage.title}{weeks}"
            if stage.goal:
                text += f"\n\n**Mục tiêu đầu ra:** {stage.goal}"
            return text
    return ""


def learning_path_markdown(path: LearningPath) -> str:
    """Nội dung lộ trình (chưa gồm danh sách nguồn tổng hợp); link chỉ đến từ kho học liệu."""
    lines = []
    if path.summary:
        lines.append(path.summary)
    if path.web_search_note:
        lines.append(f"_{path.web_search_note}_")
    if path.skipped_confirmed:
        lines.append(f"_{path.skipped_confirmed_note}_")
    if path.reinforced:
        lines.append(f"_{path.reinforced_note}_")
    current_stage: int | None = None
    for step in path.steps:
        if step.stage != current_stage:
            current_stage = step.stage
            heading = stage_heading(path, step.stage)
            if heading:
                lines.append(heading)
        lines.append(
            f"#### Bước {step.order}. {step.skill}\n"
            f"_{LEVEL_DISPLAY[step.level]} — {EVIDENCE_DISPLAY[step.evidence]}_"
        )
        if step.reason:
            lines.append(step.reason)
        if step.reinforce:
            lines.append(f"_{REINFORCE_STEP_NOTE}_")
        if step.alternatives:
            lines.append("JD chấp nhận thay bằng: " + ", ".join(step.alternatives) + ".")
        if step.actions:
            lines.append("\n".join(f"- {action}" for action in step.actions))
        if step.estimated_weeks is not None:
            lines.append(f"Thời gian ước tính: {step.estimated_weeks} tuần.")
        if step.sources:
            lines.append("Học liệu:\n" + "\n".join(f"- {format_source(s)}" for s in step.sources))
        elif step.note:
            lines.append(f"_{step.note}_")
        if step.web_sources:
            lines.append(
                f"{WEB_SOURCE_LABEL}:\n" + "\n".join(f"- {format_source(s)}" for s in step.web_sources)
            )
    return "\n\n".join(lines)


def path_sources_markdown(path: LearningPath) -> str:
    """Mục "Nguồn đã dùng" của lộ trình, ghi rõ loại nguồn: học liệu kho đã duyệt và (nếu có) kết
    quả tìm kiếm web chưa qua duyệt. Không có nguồn nào thì nói rõ, không tự tạo nguồn."""
    if not path.web_sources:
        return sources_markdown(path.sources)
    parts = []
    if path.sources:
        parts.append(f"**{KB_SOURCE_LABEL}:**\n" + sources_markdown(path.sources))
    parts.append(f"**{WEB_SOURCE_LABEL}:**\n" + sources_markdown(path.web_sources))
    return "\n\n".join(parts)


# ---------------------------------------------------------------- gợi ý sửa CV

def cv_edit_blocks(suggestions: CVSuggestions) -> list[str]:
    """Mỗi chỉnh sửa một khối Markdown: câu gốc → câu đề xuất, lý do."""
    blocks = []
    for number, edit in enumerate(suggestions.edits, start=1):
        parts = [f"**Gợi ý {number}** (mục {edit.section or 'không rõ'})"]
        parts.append(f"- Câu gốc trong CV: {edit.original}")
        parts.append(f"- Đề xuất: {edit.suggested}")
        if edit.reason:
            parts.append(f"- Lý do: {edit.reason}")
        if edit.target_skill:
            parts.append(f"- Kỹ năng liên quan: {edit.target_skill}")
        blocks.append("\n".join(parts))
    return blocks


def rejected_note(suggestions: CVSuggestions) -> str:
    """Câu ghi số gợi ý bị loại khi hậu kiểm chống bịa; rỗng nếu không loại gợi ý nào."""
    if not suggestions.rejected:
        return ""
    return (
        f"Đã loại {len(suggestions.rejected)}/{suggestions.n_raw_edits} gợi ý của mô hình vì không "
        "qua kiểm tra chống bịa (thêm kỹ năng, con số, tên riêng hoặc link không có căn cứ trong "
        "CV, hoặc câu gốc không có trong CV)."
    )


# ---------------------------------------------------------------- phỏng vấn mô phỏng

def question_heading(question: InterviewQuestion, total: int) -> str:
    """Tiêu đề câu hỏi: số thứ tự, kỹ năng, dạng câu hỏi."""
    kind = QUESTION_KIND_DISPLAY.get(question.kind, question.kind)
    return f"Câu {question.index + 1}/{total} — {question.skill} ({kind})"


def cv_quote_line(question: InterviewQuestion) -> str:
    """Dòng "Dựa trên CV: <đoạn trích>" dưới câu hỏi; rỗng nếu câu hỏi không dựa vào CV.

    Đoạn trích đã được hậu kiểm là có nguyên văn trong CV (mock_interview.check_question).
    """
    if not question.cv_quote:
        return ""
    return f"{CV_QUOTE_LABEL}: \"{question.cv_quote}\""


# ---------------------------------------------------------------- phỏng vấn → lộ trình học

def reinforce_candidates(session: InterviewSession | None) -> list[tuple[str, bool]]:
    """(kỹ năng, needs_work) của mọi câu đã trả lời, theo thứ tự trả lời, không trùng kỹ năng.

    needs_work là nhãn nội bộ của nhận xét (mock_interview.AnswerFeedback.needs_work); chỉ dùng để
    đặt giá trị mặc định cho ô tích "Đưa vào lộ trình học", không hiển thị như điểm số.
    """
    if session is None:
        return []
    seen: dict[str, bool] = {}
    for turn in session.turns:
        skill = session.questions[turn.question_index].skill
        if skill not in seen:
            seen[skill] = bool(turn.feedback.needs_work)
    return list(seen.items())


def reinforce_hint(skill: str) -> str:
    """Gợi ý dạng "Bạn có thể cần củng cố <kỹ năng>." (không phải kết luận)."""
    return REINFORCE_HINT.format(skill=skill)


def selected_reinforce_skills(
    session: InterviewSession | None, state: Mapping[str, Any], key_prefix: str
) -> tuple[str, ...]:
    """Kỹ năng người dùng chọn đưa vào lộ trình từ phỏng vấn.

    Ô tích chưa được vẽ lần nào thì lấy mặc định (tích khi needs_work), khớp với giá trị mặc định
    của ô tích trên giao diện.
    """
    return tuple(
        skill for skill, needs_work in reinforce_candidates(session)
        if state.get(key_prefix + skill, needs_work)
    )
