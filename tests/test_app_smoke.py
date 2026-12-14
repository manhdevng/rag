"""Test khói cho trang "Từng bước" (views/form.py) bằng streamlit.testing.v1.AppTest: chạy trang thật trong tiến trình test.

Không mạng, không khóa API thật: danh mục kỹ năng là bảng nhỏ trong test, trích JD bằng hàm giả,
mọi lần gọi mô hình bị thay bằng hàm báo lỗi (nên bộ phân loại minh chứng tự lui về bộ luật).
CV được dán dạng văn bản vì AppTest chưa hỗ trợ thao tác với ô tải file.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from career_rag import config, llm
from career_rag.extraction import skill_extractor
from career_rag.extraction.skill_extractor import JDSkillItem
from career_rag.generation import learning_path
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.ui import display, service

APP_PATH = str(Path(__file__).resolve().parent.parent / "views" / "form.py")
TAXONOMY = SkillTaxonomy.from_rows([
    {"canonical": "Python", "aliases": "", "position": "backend"},
    {"canonical": "FastAPI", "aliases": "", "position": "backend"},
    {"canonical": "Kubernetes", "aliases": "", "position": "backend"},
])
CV_TEXT = "SKILLS\nPython\nPROJECTS\n- Built REST API with FastAPI serving 2000 users"
JD = "Yêu cầu:\n- Thành thạo Python, FastAPI\n- Biết Kubernetes là lợi thế"


def fake_extract_jd_skills(lines):
    return [
        JDSkillItem(name=name, line=line.number, level="required", kind="tool")
        for line in lines for name in ("Python", "FastAPI", "Kubernetes") if name in line.text
    ]


@pytest.fixture(autouse=True)
def offline_app(monkeypatch, tmp_path):
    def fail(*args, **kwargs):
        raise RuntimeError("không được gọi mô hình thật trong test")

    monkeypatch.setattr(llm, "get_chat_model", fail)
    monkeypatch.setattr(llm, "get_embedding_model", fail)
    monkeypatch.setattr(config, "LLM_PROVIDER", "google")
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "khoa-gia")
    monkeypatch.setattr(config, "RAW_JD_DIR", tmp_path)  # không có JD mẫu
    monkeypatch.setattr(service, "load_app_taxonomy", lambda path=None: TAXONOMY)
    monkeypatch.setattr(service, "load_app_related_skills", lambda taxonomy: {})
    monkeypatch.setattr(skill_extractor, "extract_jd_skills", fake_extract_jd_skills)
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def analyzed_app() -> AppTest:
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    at.radio(key="cv_mode").set_value("Dán văn bản CV").run()
    at.text_area(key="cv_text_input").input(CV_TEXT)
    at.text_area(key="jd_text_input").input(JD)
    button(at, "Phân tích").click().run()
    return at


def test_first_render_has_no_sample_jd():
    # Thông báo quyền riêng tư nằm ở khung chung app.py (test trong test_ui_access.py).
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    assert not at.exception
    assert [s.key for s in at.selectbox] == ["position"]  # ô JD mẫu ẩn khi chưa có JD 11–20


def test_analysis_flow_with_rules_fallback_and_learning_path(monkeypatch):
    at = analyzed_app()
    assert not at.exception and not at.error
    # Bộ luật: Python chỉ liệt kê (1/2), FastAPI có minh chứng (2/2), Kubernetes ưu tiên thiếu (0/1).
    assert at.metric[0].value == "60%"
    assert any("RuntimeError" in w.value for w in at.warning)  # đang dùng bộ luật, nói rõ
    assert [c.key for c in at.checkbox] == ["confirm::Python", "confirm::Kubernetes"]

    def fake_path(gap_report, position, use_rag=True, **kwargs):
        return learning_path.LearningPath(
            position=position, use_rag=use_rag, message=learning_path.NO_RAG_MESSAGE
        )

    monkeypatch.setattr(learning_path, "build_learning_path", fake_path)
    at.toggle(key="use_rag").set_value(False).run()
    button(at, "Lập lộ trình học").click().run()
    assert not at.exception and not at.error
    assert any(learning_path.NO_RAG_MESSAGE == info.value for info in at.info)

    # Nút xóa dữ liệu phiên nằm ở khung chung app.py (test trong test_ui_chat.py).


def test_missing_key_analyzes_with_rules(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "")
    at = analyzed_app()
    assert not at.exception and not at.error
    assert any(display.JD_RULES_NO_KEY_NOTE == w.value for w in at.warning)
    assert at.metric  # vẫn có mức phù hợp, tính trên yêu cầu trích bằng luật


def test_cv_suggestions_and_interview_tabs(monkeypatch):
    from dataclasses import replace

    from career_rag import errors
    from career_rag.generation import cv_suggestions, mock_interview

    def no_kb():
        raise errors.KnowledgeBaseNotReadyError(errors.KB_NOT_READY_MESSAGE)

    monkeypatch.setattr(service, "open_knowledge_base", no_kb)
    seen_confirmed: list[tuple[str, ...]] = []

    def fake_suggest(cv_text, gap_report, position, confirmed_skills=(), **kwargs):
        seen_confirmed.append(tuple(confirmed_skills))
        assert "FastAPI" in cv_text  # CV đi từ session_state, không từ đĩa
        return cv_suggestions.CVSuggestions(
            position=position, message=cv_suggestions.NO_SOURCES_MESSAGE,
            edits=(cv_suggestions.CVEdit(section="PROJECTS", original="Built REST API",
                                         suggested="Xây dựng REST API", reason="Rõ hơn"),),
            n_raw_edits=1,
        )

    question = mock_interview.InterviewQuestion(
        index=0, skill="Kubernetes", level="preferred", evidence="missing", kind="foundation",
        text="Kubernetes dùng để làm gì?",
    )

    seen_interview_confirmed: list[tuple[str, ...]] = []

    def fake_start(gap_report, position, n_questions=None, attach_resources=True, collection=None,
                   confirmed_skills=(), taxonomy=None, cv_text=None):
        assert attach_resources is False and collection is None  # kho chưa nạp
        assert cv_text is not None and "FastAPI" in cv_text  # CV đi vào câu hỏi (việc 1)
        seen_interview_confirmed.append(tuple(confirmed_skills))
        return mock_interview.InterviewSession(position=position, questions=(question,))

    def fake_submit(session, answer):
        feedback = mock_interview.AnswerFeedback(question_index=0, improvements=("Nêu ví dụ cụ thể.",))
        turn = mock_interview.InterviewTurn(0, answer, feedback)
        return replace(session, turns=(turn,)), feedback

    monkeypatch.setattr(cv_suggestions, "suggest_cv_edits", fake_suggest)
    monkeypatch.setattr(mock_interview, "start_interview", fake_start)
    monkeypatch.setattr(mock_interview, "submit_answer", fake_submit)

    at = analyzed_app()
    at.checkbox(key="confirm::Kubernetes").check().run()
    button(at, "Tạo gợi ý sửa CV").click().run()
    assert not at.exception and not at.error
    assert seen_confirmed == [("Kubernetes",)]
    assert any("Đề xuất: Xây dựng REST API" in m.value for m in at.markdown)

    button(at, "Bắt đầu phỏng vấn").click().run()
    assert not at.exception and not at.error
    assert seen_interview_confirmed == [("Kubernetes",)]
    assert any("Kubernetes dùng để làm gì?" == m.value for m in at.markdown)
    assert any("ingest_learning" in c.value for c in at.caption)  # nói rõ vì sao không có học liệu

    answer_box = next(t for t in at.text_area if t.label == "Câu trả lời của bạn")
    answer_box.input("Kubernetes điều phối container.")
    next(b for b in at.button if b.label == "Gửi câu trả lời").click().run()
    assert not at.exception and not at.error
    assert any(s.value == mock_interview.FINISHED_MESSAGE for s in at.success)


def test_confirmed_skills_reach_learning_path(monkeypatch):
    """Kỹ năng tích ở bước 3 được truyền xuống lộ trình học; đổi danh sách thì có cảnh báo."""
    seen: list[tuple[str, ...]] = []

    def fake_path(gap_report, position, use_rag=True, confirmed_skills=(), **kwargs):
        seen.append(tuple(confirmed_skills))
        return learning_path.LearningPath(
            position=position, use_rag=use_rag, message=learning_path.NO_RAG_MESSAGE
        )

    monkeypatch.setattr(learning_path, "build_learning_path", fake_path)
    at = analyzed_app()
    at.checkbox(key="confirm::Kubernetes").check().run()
    at.toggle(key="use_rag").set_value(False).run()
    button(at, "Lập lộ trình học").click().run()
    assert not at.exception and not at.error
    assert seen == [("Kubernetes",)]

    at.checkbox(key="confirm::Python").check().run()
    assert any("Lập lộ trình học" in w.value for w in at.warning)


def test_jd_from_link_fills_jd_box_and_shows_source(monkeypatch):
    from career_rag.extraction import jd_fetch

    seen: list[str] = []

    def fake_fetch(url):
        seen.append(url)
        return jd_fetch.FetchedJD(
            title="Lập trình viên Python", company="Công ty Hư Cấu A", text=JD,
            url=url, final_url=url, method=jd_fetch.METHOD_JSON_LD, notes=(jd_fetch.NOTE_JSON_LD,),
        )

    monkeypatch.setattr(jd_fetch, "fetch_jd", fake_fetch)
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    at.radio(key="jd_mode").set_value("Dán link tin tuyển dụng").run()
    at.text_input(key="jd_url_input").input("https://jobs.example.com/tin/1")
    button(at, "Lấy nội dung từ link").click().run()
    assert not at.exception and not at.error
    assert seen == ["https://jobs.example.com/tin/1"]
    assert at.text_area(key="jd_text_input").value == JD
    assert any(
        c.value == "Nguồn: Lập trình viên Python — https://jobs.example.com/tin/1" for c in at.caption
    )


def test_jd_from_link_error_invites_paste(monkeypatch):
    from career_rag import errors
    from career_rag.extraction import jd_fetch

    def blocked(url):
        raise errors.JDFetchError(errors.JD_FETCH_FORBIDDEN_MESSAGE.format(status=403))

    monkeypatch.setattr(jd_fetch, "fetch_jd", blocked)
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    at.radio(key="jd_mode").set_value("Dán link tin tuyển dụng").run()
    at.text_input(key="jd_url_input").input("https://jobs.example.com/tin/2")
    button(at, "Lấy nội dung từ link").click().run()
    assert not at.exception
    assert len(at.error) == 1 and errors.PASTE_JD_HINT in at.error[0].value
    assert at.text_area(key="jd_text_input").value == ""


def test_auto_detect_custom_position_then_reanalyze_with_catalog(monkeypatch):
    from career_rag.extraction.position_detect import METHOD_LLM, PositionDetection

    seen_hints: list[str] = []

    def fake_detect(jd_text, taxonomy, title_hint="", classify=None):
        seen_hints.append(title_hint)
        return PositionDetection(code=None, title="Kỹ sư kiểm thử phần mềm", method=METHOD_LLM)

    monkeypatch.setattr(service, "detect_position", fake_detect)
    seen_paths: list[dict] = []

    def fake_path(gap_report, position, use_rag=True, **kwargs):
        seen_paths.append({"position": position, **kwargs})
        return learning_path.LearningPath(
            position=position, use_rag=use_rag, message=learning_path.NO_RAG_MESSAGE
        )

    monkeypatch.setattr(learning_path, "build_learning_path", fake_path)
    at = analyzed_app()  # ô vị trí mặc định là "Tự nhận diện từ JD"
    assert not at.exception and not at.error
    assert seen_hints == [""]
    assert any(display.UNEVALUATED_POSITION_NOTE == w.value for w in at.warning)
    assert any("Kỹ sư kiểm thử phần mềm (vị trí khác)" in c.value for c in at.caption)
    assert any(display.NO_MILESTONES_NOTE == c.value for c in at.caption)

    at.toggle(key="use_rag").set_value(False).run()
    button(at, "Lập lộ trình học").click().run()
    assert seen_paths[-1]["position"] == "Kỹ sư kiểm thử phần mềm"
    assert seen_paths[-1]["custom_position"] is True

    at.selectbox(key="reposition").set_value("backend").run()
    button(at, "Phân tích lại với vị trí này").click().run()
    assert not at.exception and not at.error
    assert not any(display.UNEVALUATED_POSITION_NOTE == w.value for w in at.warning)
    assert any("Vị trí: Lập trình viên Backend" in c.value for c in at.caption)
    assert at.metric[0].value == "60%"  # cùng kết quả như chọn thẳng vị trí trong danh mục

    button(at, "Lập lộ trình học").click().run()
    assert seen_paths[-1]["position"] == "backend" and "custom_position" not in seen_paths[-1]


def test_other_position_requires_title():
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    at.selectbox(key="position").set_value("__other__").run()
    at.radio(key="cv_mode").set_value("Dán văn bản CV").run()
    at.text_area(key="cv_text_input").input(CV_TEXT)
    at.text_area(key="jd_text_input").input(JD)
    button(at, "Phân tích").click().run()
    assert not at.exception
    assert len(at.error) == 1 and "chưa nhập tên vị trí" in at.error[0].value

    at.text_input(key="custom_position_input").input("Kỹ sư kiểm thử phần mềm")
    button(at, "Phân tích").click().run()
    assert not at.exception and not at.error
    assert any("Kỹ sư kiểm thử phần mềm (vị trí khác) — bạn tự chọn" in c.value for c in at.caption)


def test_few_skills_warning_shown_at_step_2():
    """JD mẫu của test chỉ có 3 kỹ năng (< ngưỡng 4): bước 2 hiện cảnh báo mức phù hợp kém tin cậy."""
    from career_rag import pipeline

    at = analyzed_app()
    assert not at.exception
    expected = pipeline.FEW_SKILLS_WARNING.format(count=3, threshold=config.JD_MIN_SKILLS_WARNING)
    assert any(w.value == expected for w in at.warning)


def test_interview_reinforce_skills_reach_learning_path(monkeypatch):
    """Việc 2b: câu trả lời có nhãn cần củng cố → ô tích mặc định tích → lộ trình nhận reinforce_skills."""
    from dataclasses import replace

    from career_rag import errors
    from career_rag.generation import mock_interview

    monkeypatch.setattr(service, "open_knowledge_base", lambda: (_ for _ in ()).throw(
        errors.KnowledgeBaseNotReadyError(errors.KB_NOT_READY_MESSAGE)))
    question = mock_interview.InterviewQuestion(
        index=0, skill="Python", level="required", evidence="partial", kind="application",
        text="Trong dự án REST API, bạn dùng Python thế nào?",
        cv_quote="Built REST API with FastAPI serving 2000 users",
    )

    def fake_start(gap_report, position, **kwargs):
        return mock_interview.InterviewSession(position=position, questions=(question,))

    def fake_submit(session, answer):
        feedback = mock_interview.AnswerFeedback(question_index=0, needs_work=True)
        return replace(session, turns=(mock_interview.InterviewTurn(0, answer, feedback),)), feedback

    seen: list[tuple[str, ...]] = []

    def fake_path(gap_report, position, use_rag=True, reinforce_skills=(), **kwargs):
        seen.append(tuple(reinforce_skills))
        return learning_path.LearningPath(
            position=position, use_rag=use_rag, message=learning_path.NO_RAG_MESSAGE
        )

    monkeypatch.setattr(mock_interview, "start_interview", fake_start)
    monkeypatch.setattr(mock_interview, "submit_answer", fake_submit)
    monkeypatch.setattr(learning_path, "build_learning_path", fake_path)

    at = analyzed_app()
    button(at, "Bắt đầu phỏng vấn").click().run()
    assert any(c.value == 'Dựa trên CV: "Built REST API with FastAPI serving 2000 users"'
               for c in at.caption)
    next(t for t in at.text_area if t.label == "Câu trả lời của bạn").input("Tôi chưa chắc.")
    next(b for b in at.button if b.label == "Gửi câu trả lời").click().run()
    assert not at.exception and not at.error
    assert any(c.value == "Bạn có thể cần củng cố Python." for c in at.caption)
    assert at.checkbox(key="reinforce::Python").value is True  # mặc định tích khi cần củng cố

    at.toggle(key="use_rag").set_value(False).run()
    assert any(display.REINFORCE_SELECTED_NOTE.format(skills="Python") == c.value for c in at.caption)
    button(at, display.REINFORCE_BUTTON).click().run()
    assert not at.exception and not at.error
    assert seen == [("Python",)]

    at.checkbox(key="reinforce::Python").uncheck().run()
    assert any(display.REINFORCE_CHANGED_WARNING == w.value for w in at.warning)
    button(at, "Lập lộ trình học").click().run()
    assert seen[-1] == ()
