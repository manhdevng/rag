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


def test_page_preview_then_save(jd_dir):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    at.text_input[0].input("https://itviec.com/it-jobs/7?utm_source=abc")
    at.button[0].click().run()  # Xem trước (nút gửi của form)
    assert not at.exception and not at.error
    assert at.text_input(key="draft_company").value == "Công ty Hư Cấu"
    save = next(b for b in at.button if b.label == "Lưu vào data/raw/jd")
    assert save.disabled  # phải tích xác nhận trước
    at.text_input(key="draft_company").input("Công ty Hư Cấu Sửa Tên")
    at.checkbox[0].check().run()
    next(b for b in at.button if b.label == "Lưu vào data/raw/jd").click().run()
    assert not at.exception
    assert any("Đã lưu backend_01.txt" in s.value for s in at.success)
    text = (jd_dir / "backend_01.txt").read_text(encoding="utf-8")
    assert "company: Công ty Hư Cấu Sửa Tên" in text
    assert "url: https://itviec.com/it-jobs/7\n" in text  # đã bỏ mã theo dõi


def test_page_blocks_senior_and_duplicates(jd_dir):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    at.text_input[0].input("https://itviec.com/it-jobs/senior-1")
    at.button[0].click().run()
    assert any("không phải Fresher/Junior" in e.value for e in at.error)
    assert not any(b.label == "Lưu vào data/raw/jd" for b in at.button)
