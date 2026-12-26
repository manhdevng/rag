"""Test cho scripts/import_jd_inbox.py: không mạng, không mô hình (tải trang và chọn dòng đều giả).

Công ty, link và nội dung JD đều hư cấu.
"""
from __future__ import annotations

from pathlib import Path

from career_rag import errors
from career_rag.extraction.jd_fetch import FetchedJD
from scripts import import_jd_inbox as inbox_tool
from scripts.check_raw_data import parse_jd_text
from scripts.new_jd import guess_language

JD_BODY = (
    "Mô tả công việc:\n- Xây dựng API bằng FastAPI\nYêu cầu:\n- Thành thạo Python, biết SQL\n"
    "- Sinh viên mới tốt nghiệp hoặc dưới 1 năm kinh nghiệm\nQuyền lợi:\n- Lương thỏa thuận"
)


def unique_body(tag: str) -> str:
    """Nội dung JD hư cấu không trùng cụm từ nào giữa hai tag khác nhau."""
    return "\n".join(f"- Yêu cầu {tag}{i}: biết công cụ {tag}{i}" for i in range(6))


def fake_fetch(url: str) -> FetchedJD:
    if "chan" in url:
        raise errors.JDFetchError("Trang chặn truy cập tự động. Hãy dán nội dung JD.")
    number = url.rsplit("/", 1)[-1]
    return FetchedJD(
        title=f"Thực tập sinh Backend {number}", company=f"Công ty Hư Cấu {number}",
        text=JD_BODY if number == "1" else unique_body(f"so{number}"),
        url=url, final_url=url, method="json-ld",
    )


def run(tmp_path: Path, text: str, **kwargs):
    inbox_dir, jd_dir = tmp_path / "inbox", tmp_path / "jd"
    inbox_dir.mkdir(exist_ok=True)
    (inbox_dir / "backend.txt").write_text(text, encoding="utf-8")
    kwargs.setdefault("fetch", fake_fetch)
    kwargs.setdefault("trim", None)
    result = inbox_tool.run_inbox(
        "backend", inbox_dir, jd_dir, delay=0, log=lambda _: None, **kwargs
    )
    return result, inbox_dir, jd_dir


def read_jd(path: Path) -> tuple[dict[str, str], str]:
    metadata, body, _ = parse_jd_text(path.read_text(encoding="utf-8"))
    return metadata, (body or "").strip()


def test_parse_inbox_blocks_headers_and_body():
    blocks = inbox_tool.parse_inbox(
        "# chú thích\nurl: https://a.example/1\ncompany: Công ty A\n\nNội dung dòng 1\nurl: không phải khóa\n"
        "=====\nurl: https://a.example/2\n=====\n\n"
    )
    assert [b.url for b in blocks] == ["https://a.example/1", "https://a.example/2"]
    assert blocks[0].fields["company"] == "Công ty A"
    assert blocks[0].body == "Nội dung dòng 1\nurl: không phải khóa"
    assert blocks[1].body == ""


def test_links_are_fetched_numbered_eval_first(tmp_path):
    result, inbox_dir, jd_dir = run(
        tmp_path, "url: https://www.topcv.vn/viec-lam/1\n=====\nurl: https://itviec.com/it-jobs/2\n"
    )
    assert [p.name for p in result.written] == ["backend_01.txt", "backend_02.txt"]
    metadata, body = read_jd(jd_dir / "backend_01.txt")
    assert metadata["source"] == "TopCV" and metadata["company"] == "Công ty Hư Cấu 1"
    assert metadata["language"] == "vi" and body == JD_BODY
    assert read_jd(jd_dir / "backend_02.txt")[0]["source"] == "ITviec"
    # Hộp nháp chỉ còn khung; khối đã nhập chép sang da_nhap/.
    assert inbox_tool.parse_inbox((inbox_dir / "backend.txt").read_text(encoding="utf-8"))[0].url == "https://..."
    assert "backend_01.txt" in (inbox_dir / "da_nhap" / "backend.txt").read_text(encoding="utf-8")


def test_blocked_page_stays_in_inbox_with_reason(tmp_path):
    result, inbox_dir, _ = run(tmp_path, "url: https://www.topcv.vn/viec-lam/chan\n")
    assert not result.written and len(result.failed) == 1
    left = (inbox_dir / "backend.txt").read_text(encoding="utf-8")
    assert "# LỖI: không tải được" in left and "url: https://www.topcv.vn/viec-lam/chan" in left


def test_pasted_body_used_and_trimmed_verbatim(tmp_path):
    def trim(body: str):
        lines = body.splitlines()
        return "\n".join(lines[1:-1]), "Junior Python Developer", "Công ty Hư Cấu B"

    page = "Menu Đăng nhập\n" + JD_BODY + "\nViệc làm liên quan"
    result, _, jd_dir = run(
        tmp_path, f"url: https://www.topcv.vn/viec-lam/chan\n\n{page}\n",
        fetch=lambda url: (_ for _ in ()).throw(AssertionError("không được tải khi đã dán")),
        trim=trim,
    )
    metadata, body = read_jd(result.written[0])
    assert body == JD_BODY and metadata["company"] == "Công ty Hư Cấu B"


def test_paste_kept_when_model_unavailable(tmp_path):
    def trim(body: str):
        raise errors.JDFetchError("chưa cấu hình khóa API")

    result, _, _ = run(
        tmp_path, f"url: https://x.example/3\ntitle: Junior Dev\ncompany: Công ty C\n\n{JD_BODY}\n", trim=trim,
    )
    assert read_jd(result.written[0])[1] == JD_BODY
    assert any("giữ nguyên nội dung dán" in w for w in result.warnings)


def test_duplicate_url_senior_title_and_company_limit(tmp_path):
    text = "\n=====\n".join([
        "url: https://www.topcv.vn/viec-lam/1",
        "url: https://www.topcv.vn/viec-lam/1/",          # trùng link
        "url: https://x.example/4\ntitle: Senior Backend Engineer\ncompany: Công ty D\n\n" + JD_BODY,
        "url: https://x.example/5\ncompany: Công ty Hư Cấu 1\ntitle: Junior A\n\n" + unique_body("a"),
        "url: https://x.example/6\ncompany: công ty hư cấu 1\ntitle: Junior B\n\n" + unique_body("b"),
        "url: https://x.example/8\ncompany: Công ty F\ntitle: Junior C\n\n" + JD_BODY,  # trùng nội dung tin 1
    ])
    result, _, _ = run(tmp_path, text)
    assert [p.name for p in result.written] == ["backend_01.txt", "backend_02.txt"]
    assert len(result.skipped) == 1
    reasons = [reason for _, reason in result.failed]
    assert any("không phải Fresher/Junior" in r for r in reasons)
    assert any("đã có 2 JD" in r for r in reasons)
    assert any("trùng nội dung với backend_01.txt" in r for r in reasons)


def test_experience_warning_and_explicit_dev_set(tmp_path):
    body = "Yêu cầu:\n- Tối thiểu 3 năm kinh nghiệm Python\n- Biết Docker, SQL, Git và Linux"
    result, _, _ = run(
        tmp_path, f"url: https://x.example/7\ntitle: Backend Developer\ncompany: Công ty E\nset: dev\n\n{body}\n"
    )
    assert result.written[0].name == "backend_11.txt"
    assert any("3 năm" in w for w in result.warnings)


def test_missing_inbox_creates_template(tmp_path):
    result = inbox_tool.run_inbox(
        "backend", tmp_path / "inbox", tmp_path / "jd", fetch=fake_fetch, trim=None,
        delay=0, log=lambda _: None,
    )
    assert not result.written
    assert (tmp_path / "inbox" / "backend.txt").exists()


def test_placeholder_url_is_reported(tmp_path):
    result, _, _ = run(tmp_path, "url: https://...\n")
    assert result.failed and "thiếu url" in result.failed[0][1]


def test_tracking_params_are_removed():
    assert inbox_tool.clean_url(
        "https://www.vietnamworks.com/junior-dev-123-jv?utm_source_navi=a&source=homePage#top"
    ) == "https://www.vietnamworks.com/junior-dev-123-jv"
    assert inbox_tool.clean_url(
        "https://www.topcv.vn/viec-lam/nhan-vien/12.html?ta_source=JobSearchList&u_sr_id=abc_1"
    ) == "https://www.topcv.vn/viec-lam/nhan-vien/12.html"
    assert inbox_tool.clean_url("https://x.example/job?id=5&gclid=abc&lab_feature=x") == "https://x.example/job?id=5"


def test_language_guess_ignores_vietnamese_headings():
    english = "Mô tả công việc\n" + "Analyze sales data and build dashboards for the business team. " * 5
    assert guess_language(english) == "en"
    assert guess_language(JD_BODY) == "vi"


def test_inbox_header_kept_intact(tmp_path):
    _, inbox_dir, _ = run(tmp_path, "url: https://www.topcv.vn/viec-lam/chan\n")
    left = (inbox_dir / "backend.txt").read_text(encoding="utf-8")
    assert "# Tùy chọn: title:" in left and "Ctrl+A" in left
