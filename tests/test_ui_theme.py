"""Test phần giao diện chung (career_rag/ui/theme.py): viên thuốc trạng thái và CSS."""
from career_rag.ui import chat_flow as flow
from career_rag.ui import theme


def test_status_items_before_cv():
    items = theme.status_items(flow.STAGE_NEED_CV, has_cv=False, jd_label=None, use_rag=True)
    assert [item.value for item in items] == ["Bước 1/4 · Chờ CV", "chưa có", "chưa có", "bật"]
    assert items[0].tone == theme.TONE_STEP and items[1].tone == theme.TONE_NEUTRAL


def test_status_items_after_analysis_truncates_long_jd():
    long_title = "Thực tập sinh lập trình viên Backend Python cho hệ thống thanh toán nội bộ"
    items = theme.status_items(flow.STAGE_READY, has_cv=True, jd_label=long_title, use_rag=False)
    assert items[0].value == "Bước 3/4 · Đã phân tích"
    assert items[1].tone == theme.TONE_OK
    assert len(items[2].value) == theme.JD_LABEL_MAX and items[2].value.endswith("…")
    assert items[3].value == "tắt" and items[3].tone == theme.TONE_OFF


def test_status_items_jd_without_title():
    items = theme.status_items(flow.STAGE_READY, has_cv=True, jd_label="  ", use_rag=True)
    assert items[2].value == "đã nhận"


def test_status_html_escapes_user_text():
    items = theme.status_items(flow.STAGE_READY, True, "<script>alert(1)</script>", True)
    for rendered in (theme.status_bar_html(items), theme.sidebar_status_html(items)):
        assert "<script>" not in rendered and "&lt;script&gt;" in rendered


def test_every_stage_has_label():
    for stage in (flow.STAGE_NEED_CV, flow.STAGE_NEED_JD, flow.STAGE_READY, flow.STAGE_INTERVIEW):
        assert stage in theme.STAGE_LABELS


def test_base_css_has_gradient_sidebar_and_gate():
    css = theme.base_css()
    assert css.startswith("<style>") and css.endswith("</style>")
    assert '[data-testid="stAppViewContainer"]' in css and "radial-gradient" in css
    assert '[data-testid="stSidebar"]' in css and "backdrop-filter" in css
    assert ".st-key-password_gate_card" in css


def test_card_header_escapes_and_uses_kind_tone():
    header = theme.card_header_html("Lộ trình <b>", "cv", pill="Câu 1 / 5")
    assert "&lt;b&gt;" in header and "cr-tone--cv" in header and "cr-tag--cv" in header
    assert "cr-tag" not in theme.card_header_html("Không viên thuốc", "path")


def test_question_head_marks_current_question():
    assert "cr-q-current" in theme.question_head_html(2, 5, "SQL", "kiến thức nền", current=True)
    assert "cr-q-current" not in theme.question_head_html(1, 5, "SQL", "kiến thức nền", current=False)
    assert "Câu 2 / 5" in theme.question_head_html(2, 5, "SQL", "x", current=True)
