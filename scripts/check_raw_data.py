"""Kiểm tra dữ liệu thô JD và CV persona theo ADR 0001 mục 3.1 và 3.2.

Chỉ ĐỌC data/raw/, không sửa hay ghi gì, không gọi mô hình ngôn ngữ, không cần mạng.

    python scripts/check_raw_data.py          # hoặc: python -m scripts.check_raw_data
    python scripts/check_raw_data.py --jd-dir data/raw/jd --cv-dir data/raw/cv_persona

JD (data/raw/jd/):
- tên file <vị trí>_<2 chữ số>.txt, vị trí thuộc POSITIONS, số 01–20;
- phần đầu đủ các khóa siêu dữ liệu, kết thúc bằng dòng '---', sau đó là nguyên văn JD;
- position khớp tiền tố tên file; accessed là ngày YYYY-MM-DD hợp lệ; language là vi/en;
  url bắt đầu bằng http; không khóa nào để trống;
- một công ty không quá MAX_JD_PER_COMPANY JD trong cùng vị trí;
- email hoặc số điện thoại trong nội dung JD chỉ là cảnh báo (không in nguyên giá trị);
- hai JD gần như cùng nội dung (kể cả khác link, khác tên công ty) là lỗi: tin trùng giữa tập
  đánh giá và tập phát triển làm số đo mất khách quan.

CV persona (data/raw/cv_persona/):
- tên file <vị trí>_<persona>.pdf, persona thuộc PERSONAS;
- mở được và mọi trang có lớp chữ (ít hơn MIN_TEXT_CHARS_PER_PAGE ký tự không tính
  khoảng trắng thì coi như ảnh scan).

Thiếu file so với mục tiêu chỉ báo ở phần tổng kết, không tính là lỗi (dữ liệu được thu
dần trong nhiều tuần). Thư mục không tồn tại thì tính là lỗi vì nhiều khả năng sai đường dẫn.
Mã thoát 1 nếu có LỖI.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fitz  # noqa: E402  PyMuPDF

from career_rag.config import RAW_CV_PERSONA_DIR, RAW_JD_DIR  # noqa: E402
from evaluation.gold_schema import EVAL_JD_NUMBERS, PERSONAS, POSITIONS  # noqa: E402

JD_TARGET_PER_POSITION = 20
JD_NUMBERS = range(1, JD_TARGET_PER_POSITION + 1)
DEV_JD_NUMBERS = [n for n in JD_NUMBERS if n not in EVAL_JD_NUMBERS]
MAX_JD_PER_COMPANY = 2
REQUIRED_KEYS = ("position", "title", "company", "source", "url", "accessed", "language")
LANGUAGES = {"vi", "en"}
HEADER_SEPARATOR = "---"

# Hai JD chung từ ngần này cụm 5 từ (tính trên tin ngắn hơn) thì coi là trùng nội dung. Trên bộ JD
# ngày 26/12/2026: các cặp trùng thật từ 0,74; hai tin khác nhau của cùng công ty cao nhất 0,55.
DUPLICATE_OVERLAP = 0.6
SHINGLE_WORDS = 5

# Trang có ít hơn ngần này ký tự (không tính khoảng trắng) thì coi như ảnh scan.
MIN_TEXT_CHARS_PER_PAGE = 50

JD_NAME_RE = re.compile(r"^(?P<position>[a-z][a-z0-9_]*)_(?P<number>\d{2})\.txt$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# Số điện thoại Việt Nam: bắt đầu bằng +84 hoặc 0, 9–10 chữ số tiếp theo, cho phép
# dấu cách, chấm, gạch nối xen giữa.
PHONE_RE = re.compile(r"(?<![\d+])(?:\+84|0)(?:[\s.\-]?\d){9,10}(?!\d)")


@dataclass
class Report:
    """Kết quả kiểm tra: lỗi, cảnh báo và số liệu cho phần tổng kết."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # vị trí -> các số thứ tự JD có tên file hợp lệ
    jd_numbers: dict[str, set[int]] = field(default_factory=dict)
    # các tên file CV persona hợp lệ đã có
    cv_found: set[str] = field(default_factory=set)

    def error(self, where: str, message: str) -> None:
        self.errors.append(f"{where}: {message}")

    def warn(self, where: str, message: str) -> None:
        self.warnings.append(f"{where}: {message}")


def expected_cv_names() -> list[str]:
    """Chín tên file CV persona theo ADR 0001 mục 3.2."""
    return [f"{position}_{persona}.pdf" for position in POSITIONS for persona in PERSONAS]


def _is_hidden(path: Path) -> bool:
    return path.name.startswith(".")


def _normalize_company(name: str) -> str:
    return " ".join(name.split()).casefold()


def parse_jd_text(text: str) -> tuple[dict[str, str], str | None, list[str]]:
    """Tách phần siêu dữ liệu và nội dung JD.

    Trả về (siêu dữ liệu, nội dung hoặc None nếu thiếu dòng '---', danh sách vấn đề định dạng).
    """
    lines = text.splitlines()
    try:
        separator_index = next(i for i, line in enumerate(lines) if line.strip() == HEADER_SEPARATOR)
    except StopIteration:
        return {}, None, [f"thiếu dòng '{HEADER_SEPARATOR}' ngăn siêu dữ liệu và nội dung"]

    metadata: dict[str, str] = {}
    problems: list[str] = []
    for number, line in enumerate(lines[:separator_index], start=1):
        if not line.strip():
            continue
        key, colon, value = line.partition(":")
        key = key.strip()
        if not colon or not key:
            problems.append(f"dòng {number} không đúng dạng 'khóa: giá trị'")
            continue
        if key in metadata:
            problems.append(f"khóa '{key}' bị lặp")
            continue
        metadata[key] = value.strip()
    body = "\n".join(lines[separator_index + 1 :])
    return metadata, body, problems


def _shingles(body: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", body.casefold())
    if not words:
        return set()
    return {tuple(words[i : i + SHINGLE_WORDS]) for i in range(max(1, len(words) - SHINGLE_WORDS + 1))}


def content_overlap(first: str, second: str) -> float:
    """Tỉ lệ cụm 5 từ của tin ngắn hơn cũng có trong tin kia (0–1).

    Tính trên tin ngắn hơn để bắt được cả bản cắt ngắn; dùng cụm từ thay vì so cả chuỗi để không
    phụ thuộc thứ tự câu và cách xuống dòng của từng trang tuyển dụng.
    """
    a, b = _shingles(first), _shingles(second)
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def find_duplicate(body: str, *directories: Path) -> str:
    """Tên file JD đầu tiên trong các thư mục có nội dung trùng với body; rỗng nếu không có."""
    for directory in directories:
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.txt")):
            try:
                _, other, _ = parse_jd_text(path.read_bytes().decode("utf-8-sig"))
            except (OSError, UnicodeDecodeError):
                continue
            if other and content_overlap(body, other) >= DUPLICATE_OVERLAP:
                return path.name
    return ""


def check_duplicates(paths: list[Path], report: Report) -> None:
    """Báo lỗi từng cặp JD trùng nội dung, trong cùng vị trí hoặc khác vị trí."""
    bodies: list[tuple[str, str]] = []
    for path in paths:
        try:
            _, body, _ = parse_jd_text(path.read_bytes().decode("utf-8-sig"))
        except (OSError, UnicodeDecodeError):
            continue  # check_jd_file đã báo lỗi
        if body and body.strip():
            bodies.append((path.name, body))
    for (first, first_body), (second, second_body) in combinations(bodies, 2):
        overlap = content_overlap(first_body, second_body)
        if overlap >= DUPLICATE_OVERLAP:
            report.error(f"{first}, {second}", f"trùng nội dung ({overlap:.0%}), chỉ giữ một tin")


def check_jd_file(path: Path, position: str, report: Report) -> str | None:
    """Kiểm tra một file JD đã đúng tên; trả về tên công ty (nếu đọc được) để đếm trùng."""
    where = path.name
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        report.error(where, "không đọc được bằng UTF-8 (hãy lưu lại file với mã hóa UTF-8)")
        return None
    except OSError as exc:
        report.error(where, f"không mở được file ({exc.strerror})")
        return None

    metadata, body, problems = parse_jd_text(text)
    for problem in problems:
        report.error(where, problem)
    if body is None:
        return None

    for key in REQUIRED_KEYS:
        if key not in metadata:
            report.error(where, f"thiếu khóa '{key}'")
        elif not metadata[key]:
            report.error(where, f"khóa '{key}' để trống")
    for key in metadata:
        if key not in REQUIRED_KEYS:
            report.warn(where, f"khóa lạ '{key}' (không có trong ADR 0001 mục 3.1)")

    value = metadata.get("position")
    if value and value != position:
        report.error(where, f"position '{value}' không khớp tiền tố tên file '{position}'")
    value = metadata.get("accessed")
    if value:
        if not DATE_RE.match(value):
            report.error(where, f"accessed '{value}' không đúng dạng YYYY-MM-DD")
        else:
            try:
                dt.date.fromisoformat(value)
            except ValueError:
                report.error(where, f"accessed '{value}' không phải ngày hợp lệ")
    value = metadata.get("language")
    if value and value not in LANGUAGES:
        report.error(where, f"language '{value}' không hợp lệ, chỉ nhận {sorted(LANGUAGES)}")
    value = metadata.get("url")
    if value and not value.startswith("http"):
        report.error(where, "url phải bắt đầu bằng http")

    if not body.strip():
        report.error(where, f"nội dung sau dòng '{HEADER_SEPARATOR}' trống")
    else:
        # Chỉ báo loại thông tin, không in nguyên giá trị để tránh lộ dữ liệu cá nhân.
        if EMAIL_RE.search(body):
            report.warn(where, "nội dung có địa chỉ email, cân nhắc che đi trước khi commit")
        if PHONE_RE.search(body):
            report.warn(where, "nội dung có số điện thoại, cân nhắc che đi trước khi commit")

    return metadata.get("company") or None


def check_jd_dir(jd_dir: Path, report: Report | None = None) -> Report:
    """Kiểm tra toàn bộ thư mục JD, ghi kết quả vào report."""
    report = report if report is not None else Report()
    report.jd_numbers = {position: set() for position in POSITIONS}
    if not jd_dir.is_dir():
        report.error(str(jd_dir), "thư mục JD không tồn tại")
        return report

    # (vị trí, công ty đã chuẩn hóa) -> danh sách file
    companies: dict[tuple[str, str], list[str]] = defaultdict(list)
    valid_paths: list[Path] = []
    for path in sorted(jd_dir.iterdir()):
        if _is_hidden(path):
            continue
        if not path.is_file():
            report.error(path.name, "mục lạ trong thư mục JD (không phải file .txt)")
            continue
        match = JD_NAME_RE.match(path.name)
        if not match:
            report.error(path.name, "tên file sai mẫu <vị trí>_<2 chữ số>.txt")
            continue
        position, number = match["position"], int(match["number"])
        if position not in POSITIONS:
            report.error(path.name, f"vị trí '{position}' không thuộc {list(POSITIONS)}")
            continue
        if number not in JD_NUMBERS:
            report.error(path.name, f"số thứ tự phải từ 01 đến {JD_TARGET_PER_POSITION:02d}")
            continue
        report.jd_numbers[position].add(number)
        valid_paths.append(path)
        company = check_jd_file(path, position, report)
        if company:
            companies[(position, _normalize_company(company))].append(path.name)

    for (position, _), files in sorted(companies.items()):
        if len(files) > MAX_JD_PER_COMPANY:
            report.error(
                ", ".join(files),
                f"cùng một công ty có {len(files)} JD ở vị trí {position} "
                f"(tối đa {MAX_JD_PER_COMPANY})",
            )
    check_duplicates(valid_paths, report)
    return report


def count_text_chars(page: fitz.Page) -> int:
    """Số ký tự không phải khoảng trắng trong lớp chữ của một trang."""
    return sum(1 for char in page.get_text("text") if not char.isspace())


def check_cv_file(path: Path, report: Report) -> None:
    """Kiểm tra một CV persona: mở được, mọi trang có lớp chữ."""
    where = path.name
    try:
        document = fitz.open(path)
    except Exception as exc:  # PyMuPDF ném nhiều loại lỗi khác nhau cho file hỏng
        report.error(where, f"không mở được PDF ({type(exc).__name__})")
        return
    with document:
        if document.needs_pass:
            report.error(where, "PDF có mật khẩu, không đọc được")
            return
        if document.page_count == 0:
            report.error(where, "PDF không có trang nào")
            return
        scanned_pages = [
            str(index + 1)
            for index, page in enumerate(document)
            if count_text_chars(page) < MIN_TEXT_CHARS_PER_PAGE
        ]
    if scanned_pages:
        report.error(
            where,
            f"trang {', '.join(scanned_pages)} có dưới {MIN_TEXT_CHARS_PER_PAGE} ký tự "
            "chữ — có thể là ảnh scan, cần xuất PDF có lớp văn bản",
        )


def check_cv_dir(cv_dir: Path, report: Report | None = None) -> Report:
    """Kiểm tra toàn bộ thư mục CV persona, ghi kết quả vào report."""
    report = report if report is not None else Report()
    if not cv_dir.is_dir():
        report.error(str(cv_dir), "thư mục CV persona không tồn tại")
        return report

    expected = set(expected_cv_names())
    for path in sorted(cv_dir.iterdir()):
        if _is_hidden(path):
            continue
        if not path.is_file():
            report.error(path.name, "mục lạ trong thư mục CV persona (không phải file .pdf)")
            continue
        if path.name not in expected:
            report.error(
                path.name,
                f"tên file sai mẫu <vị trí>_<persona>.pdf "
                f"(vị trí thuộc {list(POSITIONS)}, persona thuộc {list(PERSONAS)})",
            )
            continue
        report.cv_found.add(path.name)
        check_cv_file(path, report)
    return report


def check_all(jd_dir: Path, cv_dir: Path) -> Report:
    """Kiểm tra cả JD và CV persona, trả về một báo cáo chung."""
    report = Report()
    check_jd_dir(jd_dir, report)
    check_cv_dir(cv_dir, report)
    return report


def _format_numbers(numbers: list[int]) -> str:
    return ", ".join(f"{n:02d}" for n in numbers)


def summary_lines(report: Report) -> list[str]:
    """Các dòng tổng kết số lượng JD và CV persona so với mục tiêu."""
    lines = ["JD (mục tiêu 20 mỗi vị trí; 01–10 đánh giá, 11–20 phát triển):"]
    total = 0
    for position in POSITIONS:
        present = report.jd_numbers.get(position, set())
        total += len(present)
        eval_present = [n for n in EVAL_JD_NUMBERS if n in present]
        dev_present = [n for n in DEV_JD_NUMBERS if n in present]
        lines.append(
            f"  {position}: {len(present)}/{JD_TARGET_PER_POSITION} "
            f"(đánh giá {len(eval_present)}/{len(EVAL_JD_NUMBERS)}, "
            f"phát triển {len(dev_present)}/{len(DEV_JD_NUMBERS)})"
        )
        missing_eval = [n for n in EVAL_JD_NUMBERS if n not in present]
        missing_dev = [n for n in DEV_JD_NUMBERS if n not in present]
        if missing_eval:
            lines.append(f"    còn thiếu tập đánh giá: {_format_numbers(missing_eval)}")
        if missing_dev:
            lines.append(f"    còn thiếu tập phát triển: {_format_numbers(missing_dev)}")
    lines.append(f"  Tổng: {total}/{JD_TARGET_PER_POSITION * len(POSITIONS)}")

    expected = expected_cv_names()
    missing_cv = [name for name in expected if name not in report.cv_found]
    lines.append(f"CV persona: {len(expected) - len(missing_cv)}/{len(expected)}")
    if missing_cv:
        lines.append(f"  còn thiếu: {', '.join(missing_cv)}")
    lines.append(f"Lỗi: {len(report.errors)}. Cảnh báo: {len(report.warnings)}.")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra dữ liệu thô JD và CV persona (chỉ đọc).")
    parser.add_argument("--jd-dir", type=Path, default=RAW_JD_DIR, help="thư mục JD")
    parser.add_argument("--cv-dir", type=Path, default=RAW_CV_PERSONA_DIR, help="thư mục CV persona")
    args = parser.parse_args(argv)

    report = check_all(args.jd_dir, args.cv_dir)
    print(f"Thư mục JD: {args.jd_dir}")
    print(f"Thư mục CV persona: {args.cv_dir}")
    print(f"\nLỖI ({len(report.errors)}):")
    for line in report.errors or ["(không có)"]:
        print(f"  - {line}")
    print(f"\nCẢNH BÁO ({len(report.warnings)}):")
    for line in report.warnings or ["(không có)"]:
        print(f"  - {line}")
    print("\nTỔNG KẾT:")
    for line in summary_lines(report):
        print(f"  {line}")
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
