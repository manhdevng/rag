"""Test cho scripts/check_raw_data.py.

Chạy offline, không cần khóa API. JD và CV trong test là dữ liệu giả lập viết tay
trong tmp_path, không phải dữ liệu thật trong data/raw/.
"""
from __future__ import annotations

from pathlib import Path

import fitz
import pytest

from scripts import check_raw_data as mod


def _jd_text(
    position: str = "backend",
    company: str = "Công ty Giả Lập A",
    accessed: str = "2026-12-03",
    language: str = "vi",
    url: str = "https://example.com/jd/1",
    body: str = "Yêu cầu: Python, SQL, Git. Ưu tiên biết Docker.",
    drop: str | None = None,
    separator: bool = True,
) -> str:
    fields = {
        "position": position,
        "title": "Junior Python Developer",
        "company": company,
        "source": "TopCV",
        "url": url,
        "accessed": accessed,
        "language": language,
    }
    lines = [f"{key}: {value}" for key, value in fields.items() if key != drop]
    if separator:
        lines.append("---")
    lines.append(body)
    return "\n".join(lines) + "\n"


def unique_body(tag: str) -> str:
    """Nội dung JD hư cấu không trùng cụm từ nào giữa hai tag khác nhau."""
    return "\n".join(f"- Yêu cầu {tag}{i}: biết công cụ {tag}{i}" for i in range(6))


def _write_jd(directory, name: str, **kwargs) -> None:
    kwargs.setdefault("body", unique_body(Path(name).stem))
    directory.mkdir(parents=True, exist_ok=True)
    (directory / name).write_text(_jd_text(**kwargs), encoding="utf-8")


def _make_pdf(path, text: str | None) -> None:
    document = fitz.open()
    page = document.new_page()
    if text:
        page.insert_text((72, 72), text)
    document.save(path)
    document.close()


def _errors_for(report: mod.Report, name: str) -> list[str]:
    return [line for line in report.errors if line.startswith(name)]


TEXT_LINE = "Kinh nghiem: Python, PostgreSQL, Docker, REST API, Git, Linux, Pandas."


# ---------- JD ----------


def test_valid_jd_has_no_errors(tmp_path):
    _write_jd(tmp_path, "backend_01.txt")
    report = mod.check_jd_dir(tmp_path)
    assert report.errors == []
    assert report.warnings == []
    assert report.jd_numbers["backend"] == {1}


def test_jd_with_bom_is_accepted(tmp_path):
    (tmp_path / "backend_01.txt").write_bytes(b"\xef\xbb\xbf" + _jd_text().encode("utf-8"))
    assert mod.check_jd_dir(tmp_path).errors == []


def test_jd_not_utf8_is_error(tmp_path):
    (tmp_path / "backend_01.txt").write_bytes(_jd_text().encode("utf-16"))
    errors = mod.check_jd_dir(tmp_path).errors
    assert len(errors) == 1 and "UTF-8" in errors[0]


def test_missing_key(tmp_path):
    _write_jd(tmp_path, "backend_01.txt", drop="source")
    errors = mod.check_jd_dir(tmp_path).errors
    assert any("thiếu khóa 'source'" in e for e in errors)


def test_empty_value_is_error(tmp_path):
    _write_jd(tmp_path, "backend_01.txt", company="")
    errors = mod.check_jd_dir(tmp_path).errors
    assert any("'company' để trống" in e for e in errors)


def test_position_mismatch_with_filename(tmp_path):
    _write_jd(tmp_path, "backend_01.txt", position="data_analyst")
    errors = mod.check_jd_dir(tmp_path).errors
    assert any("không khớp tiền tố" in e for e in errors)


@pytest.mark.parametrize("accessed", ["03/12/2026", "2026-12-3", "hôm qua"])
def test_accessed_wrong_format(tmp_path, accessed):
    _write_jd(tmp_path, "backend_01.txt", accessed=accessed)
    errors = mod.check_jd_dir(tmp_path).errors
    assert any("YYYY-MM-DD" in e for e in errors)


def test_accessed_impossible_date(tmp_path):
    _write_jd(tmp_path, "backend_01.txt", accessed="2026-02-30")
    errors = mod.check_jd_dir(tmp_path).errors
    assert any("không phải ngày hợp lệ" in e for e in errors)


def test_language_invalid(tmp_path):
    _write_jd(tmp_path, "backend_01.txt", language="vietnamese")
    errors = mod.check_jd_dir(tmp_path).errors
    assert any("language" in e for e in errors)


def test_url_must_start_with_http(tmp_path):
    _write_jd(tmp_path, "backend_01.txt", url="www.example.com")
    errors = mod.check_jd_dir(tmp_path).errors
    assert any("url" in e for e in errors)


def test_missing_separator(tmp_path):
    _write_jd(tmp_path, "backend_01.txt", separator=False)
    errors = mod.check_jd_dir(tmp_path).errors
    assert len(errors) == 1 and "---" in errors[0]


def test_empty_body(tmp_path):
    _write_jd(tmp_path, "backend_01.txt", body="   \n")
    errors = mod.check_jd_dir(tmp_path).errors
    assert any("nội dung" in e and "trống" in e for e in errors)


@pytest.mark.parametrize(
    "name",
    ["backend_1.txt", "backend_21.txt", "backend_00.txt", "frontend_01.txt", "backend_01.md", "ghi_chu.docx"],
)
def test_bad_jd_filename(tmp_path, name):
    _write_jd(tmp_path, name)
    report = mod.check_jd_dir(tmp_path)
    assert len(report.errors) == 1 and report.errors[0].startswith(name)
    assert all(not numbers for numbers in report.jd_numbers.values())


def test_hidden_files_are_ignored(tmp_path):
    tmp_path.joinpath(".DS_Store").write_bytes(b"\x00\x01")
    tmp_path.joinpath(".ghi_chu.txt").write_text("x", encoding="utf-8")
    assert mod.check_jd_dir(tmp_path).errors == []


def test_three_jds_same_company_same_position(tmp_path):
    _write_jd(tmp_path, "backend_01.txt", company="Công ty Giả Lập A")
    _write_jd(tmp_path, "backend_02.txt", company="  công ty   giả lập a ")
    _write_jd(tmp_path, "backend_03.txt", company="CÔNG TY GIẢ LẬP A")
    errors = mod.check_jd_dir(tmp_path).errors
    assert len(errors) == 1
    assert "backend_01.txt" in errors[0] and "backend_03.txt" in errors[0]
    assert "3 JD" in errors[0]


def test_duplicate_content_across_sets_is_error(tmp_path):
    body = unique_body("goc")
    _write_jd(tmp_path, "backend_04.txt", company="Công ty Giả Lập A", body=body)
    # Cùng tin đăng ở công ty khác, xuống dòng khác và chỉ còn nửa đầu.
    half = " ".join(body.split()[: len(body.split()) // 2])
    _write_jd(tmp_path, "backend_15.txt", company="Công ty Giả Lập B", url="https://example.com/2", body=half)
    _write_jd(tmp_path, "backend_16.txt", company="Công ty Giả Lập C")
    errors = mod.check_jd_dir(tmp_path).errors
    assert len(errors) == 1
    assert "backend_04.txt, backend_15.txt" in errors[0] and "trùng nội dung" in errors[0]


def test_same_company_different_positions_is_fine(tmp_path):
    _write_jd(tmp_path, "backend_01.txt")
    _write_jd(tmp_path, "backend_02.txt")
    _write_jd(tmp_path, "data_analyst_01.txt", position="data_analyst")
    assert mod.check_jd_dir(tmp_path).errors == []


def test_email_and_phone_are_warnings_without_values(tmp_path, capsys):
    body = "Gửi CV về tuyendung.gialap@example.com hoặc gọi 0900 000 123."
    _write_jd(tmp_path, "backend_01.txt", body=body)
    report = mod.check_jd_dir(tmp_path)
    assert report.errors == []
    assert len(report.warnings) == 2
    assert any("email" in w for w in report.warnings)
    assert any("số điện thoại" in w for w in report.warnings)
    assert all("example.com" not in w and "000 123" not in w for w in report.warnings)

    mod.main(["--jd-dir", str(tmp_path), "--cv-dir", str(tmp_path / "khong_co")])
    output = capsys.readouterr().out
    assert "example.com" not in output and "0900" not in output


def test_salary_and_date_not_flagged_as_phone(tmp_path):
    body = "Lương 10.000.000 - 15.000.000 VND. Hạn nộp 2026-12-31. Mã tin 1234567890."
    _write_jd(tmp_path, "backend_01.txt", body=body)
    assert mod.check_jd_dir(tmp_path).warnings == []


def test_missing_jd_dir_does_not_crash(tmp_path):
    report = mod.check_jd_dir(tmp_path / "khong_co")
    assert len(report.errors) == 1 and "không tồn tại" in report.errors[0]


def test_summary_counts_eval_and_dev(tmp_path):
    _write_jd(tmp_path, "backend_01.txt", company="A")
    _write_jd(tmp_path, "backend_02.txt", company="B")
    _write_jd(tmp_path, "backend_11.txt", company="C")
    report = mod.check_jd_dir(tmp_path)
    text = "\n".join(mod.summary_lines(report))
    assert "backend: 3/20 (đánh giá 2/10, phát triển 1/10)" in text
    assert "còn thiếu tập đánh giá: 03, 04, 05, 06, 07, 08, 09, 10" in text
    assert "data_analyst: 0/20" in text
    assert "Tổng: 3/60" in text


# ---------- CV persona ----------


def test_valid_cv(tmp_path):
    _make_pdf(tmp_path / "backend_fresh.pdf", TEXT_LINE)
    report = mod.check_cv_dir(tmp_path)
    assert report.errors == []
    assert report.cv_found == {"backend_fresh.pdf"}


@pytest.mark.parametrize("name", ["backend_senior.pdf", "frontend_fresh.pdf", "Backend_Fresh.pdf", "backend_fresh.docx"])
def test_bad_cv_filename(tmp_path, name):
    _make_pdf(tmp_path / name, TEXT_LINE)
    report = mod.check_cv_dir(tmp_path)
    assert len(report.errors) == 1 and report.errors[0].startswith(name)
    assert report.cv_found == set()


def test_cv_without_text_layer(tmp_path):
    _make_pdf(tmp_path / "backend_exp1.pdf", None)
    errors = mod.check_cv_dir(tmp_path).errors
    assert len(errors) == 1 and "ảnh scan" in errors[0] and "trang 1" in errors[0]


def test_cv_corrupted(tmp_path):
    (tmp_path / "backend_switch.pdf").write_bytes(b"day khong phai PDF")
    errors = mod.check_cv_dir(tmp_path).errors
    assert len(errors) == 1 and "không mở được" in errors[0]


def test_missing_personas_counted(tmp_path):
    _make_pdf(tmp_path / "data_analyst_fresh.pdf", TEXT_LINE)
    report = mod.check_cv_dir(tmp_path)
    text = "\n".join(mod.summary_lines(report))
    assert "CV persona: 1/9" in text
    assert "backend_fresh.pdf" in text and "data_analyst_fresh.pdf" not in text.split("còn thiếu: ")[1]


def test_empty_cv_dir_does_not_crash(tmp_path):
    report = mod.check_cv_dir(tmp_path)
    assert report.errors == []
    assert "CV persona: 0/9" in "\n".join(mod.summary_lines(report))


# ---------- Mã thoát ----------


def test_exit_code_zero_when_no_errors(tmp_path, capsys):
    jd_dir, cv_dir = tmp_path / "jd", tmp_path / "cv"
    _write_jd(jd_dir, "backend_01.txt")
    cv_dir.mkdir()
    _make_pdf(cv_dir / "backend_fresh.pdf", TEXT_LINE)
    assert mod.main(["--jd-dir", str(jd_dir), "--cv-dir", str(cv_dir)]) == 0
    output = capsys.readouterr().out
    assert "LỖI (0)" in output and "TỔNG KẾT" in output


def test_exit_code_nonzero_when_errors(tmp_path, capsys):
    jd_dir, cv_dir = tmp_path / "jd", tmp_path / "cv"
    _write_jd(jd_dir, "backend_01.txt", language="fr")
    cv_dir.mkdir()
    _make_pdf(cv_dir / "backend_fresh.pdf", None)
    assert mod.main(["--jd-dir", str(jd_dir), "--cv-dir", str(cv_dir)]) == 1
    output = capsys.readouterr().out
    assert "LỖI (2)" in output and "backend_01.txt" in output and "backend_fresh.pdf" in output


def test_check_does_not_modify_input(tmp_path):
    _write_jd(tmp_path, "backend_01.txt")
    _make_pdf(tmp_path / "x.pdf", TEXT_LINE)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    mod.check_all(tmp_path, tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before
