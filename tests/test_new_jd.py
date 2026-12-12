"""Test cho scripts/new_jd.py. Dữ liệu JD hư cấu, không cần mạng."""
from __future__ import annotations

import datetime as dt

import pytest

from scripts import new_jd as mod
from scripts.check_raw_data import Report, check_jd_file

TODAY = dt.date(2026, 12, 12)
BODY_VI = "Yêu cầu: thành thạo Python, có kiến thức về cơ sở dữ liệu PostgreSQL, làm việc nhóm tốt."
BODY_EN = "Requirements: Python, REST APIs, Git. Nice to have: Docker."


def _fields(**overrides):
    base = {
        "url": "https://www.topcv.vn/viec-lam/vi-du-123",
        "title": "Junior Python Developer",
        "company": "Công ty Hư Cấu A",
        "source": None,
        "language": None,
    }
    base.update(overrides)
    return base


def test_creates_first_dev_file_and_passes_checker(tmp_path):
    path = mod.create_jd("backend", BODY_VI, _fields(), jd_dir=tmp_path, today=TODAY)
    assert path.name == "backend_11.txt"
    text = path.read_text(encoding="utf-8")
    assert "source: TopCV" in text
    assert "language: vi" in text
    assert "accessed: 2026-12-12" in text
    report = Report()
    check_jd_file(path, "backend", report)
    assert report.errors == [] and report.warnings == []


def test_eval_set_and_next_free_number(tmp_path):
    first = mod.create_jd("backend", BODY_EN, _fields(), jd_set="eval", jd_dir=tmp_path, today=TODAY)
    second = mod.create_jd(
        "backend", BODY_EN, _fields(company="Công ty B"), jd_set="eval", jd_dir=tmp_path, today=TODAY
    )
    assert (first.name, second.name) == ("backend_01.txt", "backend_02.txt")
    assert "language: en" in first.read_text(encoding="utf-8")


def test_refuses_overwrite(tmp_path):
    mod.create_jd("backend", BODY_EN, _fields(), number=5, jd_dir=tmp_path, today=TODAY)
    with pytest.raises(mod.NewJdError, match="không ghi đè"):
        mod.create_jd("backend", BODY_EN, _fields(company="Khác"), number=5, jd_dir=tmp_path)


def test_refuses_third_jd_of_same_company(tmp_path):
    for _ in range(2):
        mod.create_jd("backend", BODY_EN, _fields(), jd_dir=tmp_path, today=TODAY)
    with pytest.raises(mod.NewJdError, match="đã có 2 JD"):
        mod.create_jd("backend", BODY_EN, _fields(company="  công ty hư cấu   a "), jd_dir=tmp_path)
    # Vị trí khác thì vẫn được.
    mod.create_jd("data_analyst", BODY_EN, _fields(), jd_dir=tmp_path, today=TODAY)


def test_asks_for_missing_fields_and_uses_defaults(tmp_path):
    answers = {"url": "https://itviec.com/it-jobs/vi-du", "title": "Data Analyst Intern",
               "company": "Công ty C", "source": "", "language": ""}
    asked = {}

    def ask(key, default):
        asked[key] = default
        return answers[key]

    fields = {key: None for key in answers}
    path = mod.create_jd("data_analyst", BODY_EN, fields, jd_dir=tmp_path, ask=ask, today=TODAY)
    text = path.read_text(encoding="utf-8")
    assert "source" not in asked and "language" not in asked  # đã đoán được thì không hỏi
    assert "source: ITviec" in text
    assert "language: en" in text


def test_rejects_empty_body_and_bad_url(tmp_path):
    with pytest.raises(mod.NewJdError, match="trống"):
        mod.create_jd("backend", "  \n ", _fields(), jd_dir=tmp_path)
    with pytest.raises(mod.NewJdError, match="http"):
        mod.create_jd("backend", BODY_EN, _fields(url="topcv.vn/abc"), jd_dir=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_missing_required_field_without_ask(tmp_path):
    with pytest.raises(mod.NewJdError, match="company"):
        mod.create_jd("backend", BODY_EN, _fields(company=None), jd_dir=tmp_path)


def test_set_full_raises(tmp_path):
    for n in mod.DEV_NUMBERS:
        mod.create_jd("digital_mkt", BODY_EN, _fields(company=f"Cty {n}"), number=n, jd_dir=tmp_path)
    with pytest.raises(mod.NewJdError, match="đã đủ 10 JD"):
        mod.create_jd("digital_mkt", BODY_EN, _fields(company="Cty mới"), jd_dir=tmp_path)


def test_main_from_file(tmp_path, capsys):
    src = tmp_path / "jd.txt"
    src.write_text(BODY_VI, encoding="utf-8")
    jd_dir = tmp_path / "jd"
    code = mod.main([
        "backend", "--from-file", str(src), "--jd-dir", str(jd_dir),
        "--url", "https://www.vietnamworks.com/vi-du", "--title", "Fresher Backend",
        "--company", "Công ty D",
    ])
    assert code == 0
    out = capsys.readouterr().out
    assert "Kiểm tra định dạng: đạt." in out
    assert "source: VietnamWorks" in (jd_dir / "backend_11.txt").read_text(encoding="utf-8")
