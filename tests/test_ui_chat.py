"""Test khói cho trang "Trò chuyện" (views/chat.py) qua khung chung app.py, bằng AppTest.

Không mạng, không khóa API thật: dùng chung fixture offline_app của test_app_smoke (mô hình bị
thay bằng hàm báo lỗi nên phân loại minh chứng lui về bộ luật). CV và JD là văn bản hư cấu.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from streamlit.testing.v1 import AppTest

from career_rag.generation import chat_answer, learning_path, mock_interview
from career_rag.ui import chat_flow as flow
from tests.test_app_smoke import offline_app  # noqa: F401 — fixture autouse

SHELL_PATH = str(Path(__file__).resolve().parent.parent / "app.py")
CV = (
    "Nguyễn Văn Hư Cấu — lập trình viên backend mới tốt nghiệp\n"
    "SKILLS\nPython\n"
    "PROJECTS\n- Built REST API with FastAPI serving 2000 users cho đồ án môn học\n"
    "- Viết script Python xử lý dữ liệu bán hàng mẫu"
)
JD = (
    "Tuyển lập trình viên backend (hư cấu).\nYêu cầu:\n- Thành thạo Python, FastAPI\n"
    "- Biết Kubernetes là lợi thế"
)


def send(at: AppTest, text: str) -> AppTest:
    at.chat_input[0].set_value(text).run()
    assert not at.exception, at.exception
    return at


def texts(at: AppTest) -> list[str]:
    return [m.value for m in at.markdown]


def analysis_cards(at: AppTest) -> int:
    """Số thẻ kết quả phân tích trong khung chat (đầu thẻ có tiêu đề cố định)."""
    return sum("Kết quả so khớp CV với JD" in value for value in texts(at))


def analyzed() -> AppTest:
    at = AppTest.from_file(SHELL_PATH, default_timeout=30)
    at.run()
    assert flow.WELCOME_MESSAGE in texts(at)
    send(at, CV)
    assert flow.ASK_JD_MESSAGE in texts(at)
    send(at, JD)
    assert analysis_cards(at) == 1  # thẻ kết quả phân tích nằm trong khung chat
    return at


def test_short_cv_is_rejected_politely():
    at = AppTest.from_file(SHELL_PATH, default_timeout=30)
    at.run()
    send(at, "xin chào")
    assert flow.NEED_CV_MESSAGE in texts(at)
    assert analysis_cards(at) == 0


def test_full_chat_flow(monkeypatch):
    seen_path: list[tuple[str, ...]] = []

    def fake_path(gap_report, position, use_rag=True, confirmed_skills=(), **kwargs):
        seen_path.append(tuple(confirmed_skills))
        return learning_path.LearningPath(
            position=position, use_rag=use_rag, message=learning_path.NO_RAG_MESSAGE
        )

    seen_question: list[str] = []

    def fake_answer(question, gap_report, position, confirmed_skills=(), **kwargs):
        seen_question.append(question)
        return chat_answer.ChatAnswer(
            question=question, answer="Vì CV chưa nhắc Kubernetes (trả lời giả).",
            sources=({"title": "Học liệu hư cấu", "publisher": "NXB Hư Cấu",
                      "url": "https://example.org/k8s"},),
        )

    question = mock_interview.InterviewQuestion(
        index=0, skill="Kubernetes", level="preferred", evidence="missing", kind="foundation",
        text="Kubernetes dùng để làm gì?",
    )

    def fake_start(gap_report, position, n_questions=None, **kwargs):
        return mock_interview.InterviewSession(position=position, questions=(question,))

    def fake_submit(session, answer):
        feedback = mock_interview.AnswerFeedback(
            question_index=0, improvements=("Nêu ví dụ cụ thể.",), needs_work=True
        )
        return replace(session, turns=(mock_interview.InterviewTurn(0, answer, feedback),)), feedback

    monkeypatch.setattr(learning_path, "build_learning_path", fake_path)
    monkeypatch.setattr(chat_answer, "answer_question", fake_answer)
    monkeypatch.setattr(mock_interview, "start_interview", fake_start)
    monkeypatch.setattr(mock_interview, "submit_answer", fake_submit)
    monkeypatch.setattr("career_rag.errors.check_api_key", lambda: None)

    at = analyzed()
    at.checkbox(key="chat_confirm::1::Kubernetes").check().run()
    at.toggle(key="chat_use_rag").set_value(False).run()

    send(at, "lập lộ trình học")
    assert seen_path == [("Kubernetes",)]
    assert any(learning_path.NO_RAG_MESSAGE == info.value for info in at.info)

    send(at, "vì sao tôi thiếu Kubernetes?")
    assert seen_question == ["vì sao tôi thiếu Kubernetes?"]
    assert "Vì CV chưa nhắc Kubernetes (trả lời giả)." in texts(at)
    assert any("https://example.org/k8s" in m for m in texts(at))

    send(at, "phỏng vấn thử")
    assert "Kubernetes dùng để làm gì?" in texts(at)
    send(at, "Kubernetes điều phối container.")
    assert mock_interview.FINISHED_MESSAGE in " ".join(texts(at))
    # Câu cần củng cố: ô tích mặc định bật, có nút cập nhật lộ trình theo kết quả phỏng vấn.
    reinforce = at.checkbox(key="chat_reinforce::1::Kubernetes")
    assert reinforce.value is True
    assert any(b.label == "Cập nhật lộ trình theo kết quả phỏng vấn" for b in at.button)


def test_quick_action_button_and_new_conversation(monkeypatch):
    def fake_path(gap_report, position, use_rag=True, **kwargs):
        return learning_path.LearningPath(position=position, use_rag=use_rag,
                                          message=learning_path.NO_RAG_MESSAGE)

    monkeypatch.setattr(learning_path, "build_learning_path", fake_path)
    at = analyzed()
    at.toggle(key="chat_use_rag").set_value(False).run()
    next(b for b in at.button if b.label == "Lập lộ trình học").click().run()
    assert not at.exception
    assert any(learning_path.NO_RAG_MESSAGE == info.value for info in at.info)

    at.button(key="btn_clear_session").click().run()
    assert not at.exception
    assert texts(at).count(flow.WELCOME_MESSAGE) == 1
    assert "chat_analysis" not in at.session_state
    assert analysis_cards(at) == 0


def test_new_jd_keeps_cv():
    at = analyzed()
    send(at, "JD khác")
    assert flow.ASK_NEW_JD_MESSAGE in texts(at)
    send(at, JD)
    assert analysis_cards(at) == 2  # kết quả mới, kết quả cũ vẫn trong lịch sử
