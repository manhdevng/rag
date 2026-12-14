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
def jd_dir(tmp_path, monkeypatch):
    directory = tmp_path / "jd"
    monkeypatch.setattr(config, "RAW_JD_DIR", directory)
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
    second = inbox_tool.save_draft(draft(url="https://x.example/2", language="en", jd_set="dev"),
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
