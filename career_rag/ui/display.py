"""Hàm thuần dựng nội dung hiển thị (tiếng Việt) từ kết quả phân tích và sinh nội dung.

Không import streamlit, không gọi mô hình: chỉ biến dữ liệu thành chuỗi Markdown hoặc danh sách
dòng (list[dict]) để app.py đưa vào st.markdown / st.dataframe. Nhờ vậy test được bằng pytest.

Mọi link hiển thị đều lấy từ `sources` mà các hàm sinh nội dung trả về (tức từ kho học liệu);
module này không tạo link nào.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from career_rag.generation.cv_suggestions import CVSuggestions
from career_rag.generation.learning_path import LearningPath
from career_rag.generation.mock_interview import (
    QUESTION_KIND_DISPLAY,
    InterviewQuestion,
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


def position_label(code: str) -> str:
    """Nhãn tiếng Việt của mã vị trí; chưa có nhãn thì trả lại chính mã."""
    return POSITION_LABELS.get(code, code)


def position_options(available: Iterable[str]) -> list[str]:
    """Mã vị trí để chọn: vị trí đã chốt trước (theo thứ tự POSITION_LABELS), rồi vị trí khác."""
    available_set = set(available)
    known = [code for code in POSITION_LABELS if code in available_set]
    extra = sorted(available_set - set(POSITION_LABELS))
    return known + extra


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

def learning_path_markdown(path: LearningPath) -> str:
    """Nội dung lộ trình (chưa gồm danh sách nguồn tổng hợp); link chỉ đến từ kho học liệu."""
    lines = []
    if path.summary:
        lines.append(path.summary)
    if path.skipped_confirmed:
        lines.append(f"_{path.skipped_confirmed_note}_")
    for step in path.steps:
        lines.append(
            f"#### Bước {step.order}. {step.skill}\n"
            f"_{LEVEL_DISPLAY[step.level]} — {EVIDENCE_DISPLAY[step.evidence]}_"
        )
        if step.reason:
            lines.append(step.reason)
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
    return "\n\n".join(lines)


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
