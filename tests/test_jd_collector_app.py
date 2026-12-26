"""Test cho trang thu thập JD (scripts/jd_collector_app.py) và phần tiến độ, lưu bản nháp.

Không mạng: jd_fetch.fetch_jd được thay bằng hàm giả. Công ty, link, nội dung đều hư cấu.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from career_rag import config
from career_rag.extraction import jd_fetch
from career_rag.extraction.jd_fetch import FetchedJD
from evaluation import gold_schema
from scripts import import_jd_inbox as inbox_tool
from scripts.new_jd import NewJdError

APP = str(Path(__file__).resolve().parent.parent / "scripts" / "jd_collector_app.py")
BODY = "Yêu cầu:\n- Thành thạo Python, biết SQL\n- Sinh viên mới tốt nghiệp\nQuyền lợi:\n- Lương thỏa thuận"


def fake_fetch(url: str) -> FetchedJD:
    number = url.rsplit("/", 1)[-1]
    title = "Senior Backend" if "senior" in url else f"Python Fresher {number}"
    return FetchedJD(title=title, company="Công ty Hư Cấu", text=BODY, url=url, final_url=url,
                     method="json-ld")


@pytest.fixture
def positions_file(tmp_path, monkeypatch):
    path = tmp_path / "positions.csv"
    path.write_text(gold_schema.POSITIONS_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(gold_schema, "POSITIONS_PATH", path)
    return path


@pytest.fixture
def jd_dir(tmp_path, monkeypatch, positions_file):
    directory = tmp_path / "jd"
    monkeypatch.setattr(config, "RAW_JD_DIR", directory)
    monkeypatch.setattr(inbox_tool, "INBOX_DIR", tmp_path / "inbox")
    monkeypatch.setattr(jd_fetch, "fetch_jd", fake_fetch)
    return directory


def draft(**overrides) -> inbox_tool.JDDraft:
    values = dict(url="https://itviec.com/it-jobs/1", title="Python Fresher", company="Công ty A",
                  source="ITviec", language="vi", body=BODY)
    values.update(overrides)
    return inbox_tool.JDDraft(**values)


def test_save_draft_and_progress(tmp_path):
    jd_dir = tmp_path / "jd"
    first = inbox_tool.save_draft(draft(), "backend", jd_dir)
    second = inbox_tool.save_draft(draft(url="https://x.example/2", language="en", jd_set="dev",
                                         body="Build REST APIs with Python and write unit tests every day"),
                                   "backend", jd_dir)
    assert (first.name, second.name) == ("backend_01.txt", "backend_11.txt")
    with pytest.raises(NewJdError):
        inbox_tool.save_draft(draft(url="https://x.example/3"), "backend", jd_dir)  # đủ 2 tin
    with pytest.raises(NewJdError):
        inbox_tool.save_draft(draft(title="Senior Engineer", company="Công ty B"), "backend", jd_dir)
    progress = {item.position: item for item in inbox_tool.collection_progress(jd_dir)}
    assert (progress["backend"].eval_count, progress["backend"].dev_count) == (1, 1)
    assert progress["backend"].languages == {"vi": 1, "en": 1}
    assert progress["backend"].companies == {"Công ty A": 2}
    assert progress["data_analyst"].files == ()


def submit_link(at: AppTest, url: str) -> AppTest:
    at.text_input(key="input_url").input(url)
    next(b for b in at.button if b.label == "Xem trước").click().run()
    return at


def save_button(at: AppTest):
    return next(b for b in at.button if b.label == "Lưu")


def test_duplicate_of_saved_or_rejected_posting(tmp_path):
    jd_dir, inbox_dir = tmp_path / "jd", tmp_path / "inbox"
    assert inbox_tool.duplicate_problem(draft(), jd_dir, inbox_dir) == ""
    saved = inbox_tool.save_draft(draft(), "backend", jd_dir)
    copy = draft(url="https://x.example/9", company="Công ty Khác")
    assert saved.name in inbox_tool.duplicate_problem(copy, jd_dir, inbox_dir)
    with pytest.raises(NewJdError, match="trùng nội dung"):
        inbox_tool.save_draft(copy, "backend", jd_dir)
    (inbox_dir / inbox_tool.REJECTED_DIRNAME).mkdir(parents=True)
    saved.rename(inbox_dir / inbox_tool.REJECTED_DIRNAME / saved.name)
    assert "đã loại" in inbox_tool.duplicate_problem(copy, jd_dir, inbox_dir)


def test_link_problem_rules():
    assert inbox_tool.link_problem("") == "Cần dán link tin tuyển dụng."
    assert "http" in inbox_tool.link_problem("itviec.com/it-jobs/python-1")
    assert "trang chủ" in inbox_tool.link_problem("https://www.vietnamworks.com/?utm_source=google")
    assert inbox_tool.link_problem("https://itviec.com/it-jobs/python-fresher-1234") == ""


def test_planned_filename(tmp_path):
    jd_dir = tmp_path / "jd"
    assert inbox_tool.planned_filename(draft(), "backend", jd_dir) == "backend_01.txt"
    assert inbox_tool.planned_filename(draft(jd_set="dev"), "backend", jd_dir) == "backend_11.txt"
    inbox_tool.save_draft(draft(), "backend", jd_dir)
    assert inbox_tool.planned_filename(draft(), "backend", jd_dir) == "backend_02.txt"


def test_page_preview_then_save(jd_dir):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    submit_link(at, "https://itviec.com/it-jobs/7?utm_source=abc")
    assert not at.exception and not at.error
    assert at.text_input(key="draft_company").value == "Công ty Hư Cấu"
    assert save_button(at).disabled  # chưa tích xác nhận
    at.text_input(key="draft_company").input("Công ty Hư Cấu Sửa Tên").run()
    at.checkbox(key="confirm_draft").check().run()
    assert not save_button(at).disabled
    save_button(at).click().run()
    assert not at.exception
    assert any("Đã lưu backend_01.txt" in s.value for s in at.success)
    assert at.text_input(key="input_url").value == ""  # ô link được xóa cho tin tiếp theo
    text = (jd_dir / "backend_01.txt").read_text(encoding="utf-8")
    assert "company: Công ty Hư Cấu Sửa Tên" in text
    assert "url: https://itviec.com/it-jobs/7\n" in text  # đã bỏ mã theo dõi


def test_page_rejects_homepage_and_senior(jd_dir):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    submit_link(at, "https://www.vietnamworks.com/?utm_source=google")
    assert any("trang chủ" in e.value for e in at.error)
    submit_link(at, "https://itviec.com/it-jobs/senior-1")
    assert any("không phải Fresher/Junior" in e.value for e in at.error)
    assert save_button(at).disabled


def test_page_blocks_empty_company(jd_dir):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    submit_link(at, "https://itviec.com/it-jobs/8")
    at.text_input(key="draft_company").input("").run()
    assert any("Cần tên công ty" in e.value for e in at.error)
    at.checkbox(key="confirm_draft").check().run()
    assert save_button(at).disabled


def test_position_code_and_add(positions_file):
    assert gold_schema.make_position_code("Kế toán tổng hợp") == "ke_toan_tong_hop"
    assert gold_schema.make_position_code("Đồ họa 2D / UI") == "do_hoa_2d_ui"
    assert gold_schema.make_position_code("3D Artist") == "p_3d_artist"
    assert gold_schema.add_position("Kế toán tổng hợp") == "ke_toan_tong_hop"
    assert gold_schema.position_codes()[-1] == "ke_toan_tong_hop"
    with pytest.raises(gold_schema.PositionError):
        gold_schema.add_position("ke toan  TONG hop")  # trùng mã
    with pytest.raises(gold_schema.PositionError):
        gold_schema.add_position("   ")


def test_new_position_saves_and_counts(tmp_path, positions_file):
    gold_schema.add_position("Kế toán tổng hợp")
    jd_dir = tmp_path / "jd"
    path = inbox_tool.save_draft(draft(), "ke_toan_tong_hop", jd_dir)
    assert path.name == "ke_toan_tong_hop_01.txt"
    progress = {item.position: item for item in inbox_tool.collection_progress(jd_dir)}
    assert progress["ke_toan_tong_hop"].eval_count == 1
    from scripts.check_raw_data import JD_NAME_RE
    assert JD_NAME_RE.match("p_3d_artist_12.txt")["position"] == "p_3d_artist"


def test_page_adds_position(jd_dir, positions_file):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    at.text_input(key="new_position_label").input("Kế toán tổng hợp").run()
    next(b for b in at.button if b.label == "Thêm vị trí").click().run()
    assert not at.exception
    assert at.selectbox(key="input_position").value == "ke_toan_tong_hop"
    assert "ke_toan_tong_hop,Kế toán tổng hợp" in positions_file.read_text(encoding="utf-8")
    submit_link(at, "https://itviec.com/it-jobs/9")
    at.checkbox(key="confirm_draft").check().run()
    save_button(at).click().run()
    assert (jd_dir / "ke_toan_tong_hop_01.txt").exists()


def test_mask_contacts_and_social_links():
    text, hidden = inbox_tool.mask_contacts("Gửi CV về hr.huucau@example.com hoặc gọi 0900 000 111.")
    assert hidden == 2 and "example.com" not in text and "000 111" not in text
    block = inbox_tool.InboxBlock(fields={"url": "https://www.facebook.com/groups/123/posts/456"},
                                  body="", raw="")

    def no_fetch(url):
        raise AssertionError("không được tải link mạng xã hội")

    draft, reason = inbox_tool.prepare_block(block, fetch=no_fetch, trim=None, known_urls=set())
    assert draft is None and "dán" in reason
    block = inbox_tool.InboxBlock(fields={"url": "https://www.facebook.com/groups/123/posts/456"},
                                  body="Tuyển Python Fresher. Liên hệ 0900000222", raw="")
    sent = []

    def fake_trim(text):
        sent.append(text)
        return text, "Python Fresher", "Công ty Hư Cấu"

    draft, _ = inbox_tool.prepare_block(block, fetch=no_fetch, trim=fake_trim, known_urls=set())
    assert "0900000222" not in sent[0]  # che trước khi gửi cho mô hình
    assert draft.source == "Nhóm Facebook" and "[đã che]" in draft.body
    assert any("đã che 1" in w for w in draft.warnings)


def write_suggestions(inbox_dir: Path, lines: list[str]) -> None:
    inbox_dir.mkdir(parents=True, exist_ok=True)
    (inbox_dir / "goi_y.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_load_suggestions_filters(tmp_path):
    inbox_dir = tmp_path / "inbox"
    write_suggestions(inbox_dir, [
        '{"url": "https://itviec.com/it-jobs/python-fresher-1?utm_source=mail", "title": "Python Fresher", "company": "Công ty A"}',
        '{"url": "https://itviec.com/it-jobs/python-fresher-1", "title": "Trùng"}',
        '{"url": "https://itviec.com/", "title": "Trang chủ"}',
        '{"url": "https://itviec.com/it-jobs/senior-backend-2", "title": "Senior Backend"}',
        '{"url": "https://itviec.com/it-jobs/da-luu-3", "title": "Đã lưu"}',
        '{"url": "https://www.topcv.vn/viec-lam/data-analyst-4", "title": "Data Analyst Intern"}',
        "dòng hỏng",
    ])
    known = {"https://itviec.com/it-jobs/da-luu-3"}
    items = inbox_tool.load_suggestions(inbox_dir, known)
    assert [i.url for i in items] == ["https://itviec.com/it-jobs/python-fresher-1",
                                      "https://www.topcv.vn/viec-lam/data-analyst-4"]
    assert items[1].source == "TopCV"
    inbox_tool.skip_suggestion(items[0].url, inbox_dir)
    assert len(inbox_tool.load_suggestions(inbox_dir, known)) == 1


def test_page_picks_and_skips_suggestions(jd_dir, tmp_path):
    write_suggestions(tmp_path / "inbox", [
        '{"url": "https://itviec.com/it-jobs/5", "title": "Python Fresher 5", "company": "Công ty Hư Cấu", "source": "ITviec"}',
        '{"url": "https://itviec.com/it-jobs/6", "title": "Python Fresher 6", "company": "Công ty Khác", "source": "ITviec"}',
    ])
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    assert sum(b.label == "Chọn" for b in at.button) == 2
    next(b for b in at.button if b.label == "Bỏ qua").click().run()
    assert sum(b.label == "Chọn" for b in at.button) == 1
    next(b for b in at.button if b.label == "Chọn").click().run()
    assert not at.exception
    assert at.text_input(key="draft_title").value == "Python Fresher 6"
    assert at.text_input(key="input_url").value == "https://itviec.com/it-jobs/6"
    # Đang xem trước thì ẩn danh sách gợi ý, để thẻ xem trước nằm ngay dưới thẻ nhập
    assert not any(b.label == "Chọn" for b in at.button)
