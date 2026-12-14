"""Test cho career_rag/ui/display.py: hàm hiển thị thuần, không cần Streamlit, mạng hay khóa API."""
from __future__ import annotations

from career_rag.generation.cv_suggestions import CVEdit, CVSuggestions, RejectedEdit
from career_rag.generation.learning_path import LearningPath, LearningStep
from career_rag.generation.mock_interview import InterviewQuestion
from career_rag.matching.gap import build_gap_report
from career_rag.matching.schema import SkillEvidence, SkillRequirement
from career_rag.ui import display

REQUIREMENTS = [
    SkillRequirement("Python", "required"),
    SkillRequirement("Docker", "required"),
    SkillRequirement("Kubernetes", "preferred"),
    SkillRequirement("Redis", "preferred"),
]
EVIDENCES = [
    SkillEvidence("Python", "evidenced", quote="Built REST API with Python"),
    SkillEvidence("Docker", "partial", quote="Python, Docker, Git"),
    SkillEvidence("Kubernetes", "missing"),
    SkillEvidence("Redis", "missing"),
]
REPORT = build_gap_report(REQUIREMENTS, EVIDENCES)
SOURCE = {"title": "Docker cơ bản", "url": "https://example.org/docker", "publisher": "Example"}


def test_position_labels_and_order():
    assert display.position_options({"digital_mkt", "zeta", "backend"}) == ["backend", "digital_mkt", "zeta"]
    assert display.position_label("backend").startswith("Lập trình viên Backend")
    assert display.position_label("zeta") == "zeta"
    assert "bộ luật" in display.classifier_label("rule")
    assert "LLM" in display.classifier_label("llm")


def test_fit_score_and_explanation():
    # Python 2/2 + Docker 1/2 + Kubernetes 0/1 + Redis 0/1 = 3/6.
    assert display.fit_score_text(REPORT) == "50%"
    explanation = display.fit_explanation(REPORT)
    assert "3/6" in explanation and "bắt buộc" in explanation
    empty = build_gap_report([], [])
    assert display.fit_score_text(empty) == "Chưa tính được"
    assert display.fit_explanation(empty) == empty.message


def test_evidence_sections_have_quotes_and_levels():
    sections = display.evidence_sections(REPORT)
    assert [label for label, _, _ in sections] == ["evidenced", "partial", "missing"]
    evidenced_rows = sections[0][2]
    assert evidenced_rows == [{
        "Kỹ năng": "Python", "Mức yêu cầu": "Bắt buộc",
        "Trích từ CV": "Built REST API with Python", "Điểm": "2/2", "Ghi chú": "",
    }]
    missing_title, missing_rows = sections[2][1], sections[2][2]
    assert "2 kỹ năng" in missing_title
    assert {row["Mức yêu cầu"] for row in missing_rows} == {"Ưu tiên"}
    assert all(row["Trích từ CV"] == "—" for row in missing_rows)


def test_confirmable_skills_excludes_evidenced():
    assert display.confirmable_skills(REPORT) == ["Docker", "Kubernetes", "Redis"]
    label = display.skill_option_label(REPORT, "Kubernetes")
    assert label.startswith("Kubernetes (ưu tiên;")


def test_sources_markdown_never_invents_sources():
    assert display.format_source(SOURCE) == "[Docker cơ bản](https://example.org/docker) — Example"
    text = display.sources_markdown([SOURCE, dict(SOURCE)])
    assert text.count("https://example.org/docker") == 1
    assert display.sources_markdown([]) == f"_{display.NO_SOURCES_USED_NOTE}_"


def test_learning_path_markdown_uses_only_given_sources():
    step = LearningStep(
        order=1, skill="Docker", level="required", evidence="partial", reason="Cần đóng gói ứng dụng.",
        actions=("Viết Dockerfile",), estimated_weeks=2, resource_ids=("TL1",), sources=(SOURCE,),
    )
    no_source = LearningStep(
        order=2, skill="Redis", level="preferred", evidence="missing", reason="", actions=(),
        estimated_weeks=None, resource_ids=(), sources=(), note="Chưa có học liệu được kiểm chứng.",
    )
    path = LearningPath(position="backend", use_rag=True, steps=(step, no_source), sources=(SOURCE,))
    text = display.learning_path_markdown(path)
    assert "Bước 1. Docker" in text and "Viết Dockerfile" in text and "2 tuần" in text
    assert "https://example.org/docker" in text
    assert "Chưa có học liệu được kiểm chứng" in text
    assert text.count("http") == 1


def test_cv_edit_blocks_and_rejected_note():
    suggestions = CVSuggestions(
        position="backend",
        edits=(CVEdit(section="PROJECTS", original="Built API", suggested="Xây dựng REST API",
                      reason="Rõ việc làm", target_skill="Python"),),
        rejected=(RejectedEdit(original="x", suggested="y", reasons=("new_number",)),),
        n_raw_edits=2,
    )
    blocks = display.cv_edit_blocks(suggestions)
    assert len(blocks) == 1
    assert "Câu gốc trong CV: Built API" in blocks[0] and "Đề xuất: Xây dựng REST API" in blocks[0]
    assert "1/2" in display.rejected_note(suggestions)
    assert display.rejected_note(CVSuggestions(position="backend")) == ""


def test_question_heading():
    question = InterviewQuestion(index=0, skill="SQL", level="required", evidence="missing",
                                 kind="foundation", text="SQL là gì?")
    assert display.question_heading(question, 5) == "Câu 1/5 — SQL (Kiến thức nền, cách tiếp cận)"


def test_learning_path_markdown_mentions_skipped_confirmed_skills():
    step = LearningStep(
        order=1, skill="Redis", level="preferred", evidence="missing", reason="", actions=(),
        estimated_weeks=None, resource_ids=(), sources=(),
    )
    path = LearningPath(
        position="backend", use_rag=False, steps=(step,), skipped_confirmed=("Kubernetes",)
    )
    text = display.learning_path_markdown(path)
    assert "Kubernetes" in text and "đã xác nhận" in text
    plain = LearningPath(position="backend", use_rag=False, steps=(step,))
    assert "đã xác nhận" not in display.learning_path_markdown(plain)


def test_proof_question_heading():
    question = InterviewQuestion(
        index=0, skill="Kubernetes", level="preferred", evidence="missing", kind="proof",
        text="Hãy kể một lần bạn dùng Kubernetes.", confirmed=True,
    )
    assert "Chứng minh kỹ năng bạn đã xác nhận" in display.question_heading(question, 3)


# ---------------------------------------------------------------- thẻ trong khung trò chuyện

def test_fit_pill_and_summary_count_distinct_skills():
    assert display.evidence_counts(REPORT) == {"evidenced": 1, "partial": 1, "missing": 2, "total": 4}
    assert display.fit_pill_text(REPORT) == "Phù hợp 50% · 1/4 có minh chứng"
    summary = display.analysis_summary(REPORT)
    assert "**1 trong 4 kỹ năng**" in summary and "2 kỹ năng chưa thấy" in summary
    empty = build_gap_report([], [])
    assert display.fit_pill_text(empty) == "0/0 có minh chứng"


def test_skill_line_escapes_cv_text_and_marks_missing():
    report = build_gap_report(
        [SkillRequirement("SQL", "required"), SkillRequirement("Redis", "preferred")],
        [SkillEvidence("SQL", "evidenced", quote="Viết *truy vấn* [báo cáo](http://x)"),
         SkillEvidence("Redis", "missing")],
    )
    sql, = display.skill_group(report, "evidenced")
    line = display.skill_line(sql)
    assert line.startswith("**SQL** — bắt buộc · “")
    assert "\\*truy vấn\\*" in line and "\\[báo cáo\\]" in line
    redis, = display.skill_group(report, "missing")
    assert display.skill_line(redis) == "**Redis** — ưu tiên · chưa thấy trong CV"


def test_learning_path_document_has_title_and_sources():
    step = LearningStep(
        order=1, skill="Docker", level="required", evidence="partial", reason="", actions=(),
        estimated_weeks=2, resource_ids=("TL1",), sources=(SOURCE,),
    )
    path = LearningPath(position="backend", use_rag=True, steps=(step,), sources=(SOURCE,))
    document = display.learning_path_document(path, "Backend")
    assert document.startswith("# Lộ trình học — Backend")
    assert "## Nguồn đã dùng" in document and "https://example.org/docker" in document
    assert display.learning_step_markdown(step) in display.learning_path_markdown(path)
    assert display.path_total_weeks(path) is None  # không có giai đoạn


def test_cv_suggestions_document():
    suggestions = CVSuggestions(
        position="backend",
        edits=(CVEdit("Dự án", "Làm web.", "Xây dựng REST API cho web.", "Nêu rõ việc."),),
    )
    document = display.cv_suggestions_document(suggestions, "Backend")
    assert document.startswith("# Gợi ý sửa CV — Backend")
    assert "Đề xuất: Xây dựng REST API cho web." in document


def test_feedback_sections_follow_design_order():
    from career_rag.generation.mock_interview import AnswerFeedback

    feedback = AnswerFeedback(
        question_index=0,
        criteria=(("relevance", "Đúng trọng tâm", "Trả lời đúng câu hỏi."),),
        strengths=(("viết API", "Nêu việc cụ thể."),),
        improvements=("Nói thêm về xử lý lỗi.",),
        answer_outline=("Bối cảnh: [...]",),
        sources=(SOURCE,),
    )
    sections = display.feedback_sections(feedback)
    assert [title for _, title, _ in sections] == [
        "Nhận xét theo tiêu chí", "Điểm mạnh", "Cần cải thiện", "Khung trả lời tốt hơn",
        "Học liệu tham khảo",
    ]
    assert [tone for tone, _, _ in sections][1:4] == ["ok", "warn", "path"]
    assert display.feedback_sections(AnswerFeedback(question_index=0)) == []
