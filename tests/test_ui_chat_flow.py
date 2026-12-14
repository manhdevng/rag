"""Test luật điều hướng của trang trò chuyện (career_rag/ui/chat_flow.py)."""
from __future__ import annotations

import pytest

from career_rag.ui import chat_flow as flow


@pytest.mark.parametrize("text, intent", [
    ("Lập lộ trình học", flow.INTENT_LEARNING_PATH),
    ("roadmap", flow.INTENT_LEARNING_PATH),
    ("gợi ý sửa CV giúp tôi", flow.INTENT_CV_SUGGESTIONS),
    ("Phỏng vấn thử", flow.INTENT_INTERVIEW),
    ("đổi CV", flow.INTENT_NEW_CV),
    ("phân tích JD khác", flow.INTENT_NEW_JD),
    ("hướng dẫn", flow.INTENT_HELP),
    ("vì sao tôi thiếu Docker?", flow.INTENT_QUESTION),
    ("lộ trình của tôi nên học gì trước?", flow.INTENT_QUESTION),
    ("nên học SQL ở đâu", flow.INTENT_QUESTION),
    ("", flow.INTENT_QUESTION),
])
def test_detect_intent_ready(text, intent):
    assert flow.detect_intent(text, flow.STAGE_READY) == intent


def test_long_message_with_keyword_is_question():
    text = "tôi muốn biết lộ trình học này có phù hợp với người đi làm bán thời gian như tôi không"
    assert flow.detect_intent(text) == flow.INTENT_QUESTION


def test_interview_stage_only_accepts_stop():
    assert flow.detect_intent("Dừng phỏng vấn", flow.STAGE_INTERVIEW) == flow.INTENT_STOP_INTERVIEW
    # Câu trả lời có nhắc "lộ trình" vẫn là câu trả lời, không phải lệnh.
    assert flow.detect_intent("lập lộ trình", flow.STAGE_INTERVIEW) == flow.INTENT_QUESTION


def test_fold_and_url():
    assert flow.fold("  Đổi   CV ") == "doi cv"
    assert flow.is_url("https://example.org/viec-lam/1")
    assert not flow.is_url("xem https://example.org nhé")


def test_chat_css_has_prompt_box_and_every_pill():
    from career_rag.ui import chat_style

    css = chat_style.chat_css()
    assert css.startswith("<style>") and css.endswith("</style>")
    assert '[data-testid="stChatInput"]' in css and "#1F2023" in css
    for key in chat_style.PILL_COLORS:
        assert f".st-key-{key} button" in css
