"""Tạo một file JD mới trong data/raw/jd/ từ nội dung sinh viên đã chép tay.

Chỉ hỗ trợ ghi file theo ADR 0001 mục 3.1; KHÔNG tải trang, không gọi mạng, không gọi
mô hình. Nội dung JD lấy từ clipboard (macOS: pbpaste) hoặc từ file chỉ định.

Cách dùng thường gặp (mở tin tuyển dụng, bôi đen nguyên văn JD, Cmd+C rồi chạy):

    python -m scripts.new_jd backend --url https://www.topcv.vn/viec-lam/...
    python -m scripts.new_jd data_analyst --set eval --url https://itviec.com/...
    python -m scripts.new_jd digital_mkt --from-file ~/Desktop/jd.txt --url https://...

Khóa nào không truyền qua tham số và không đoán được thì script hỏi lại. Script:
- tự chọn số thứ tự nhỏ nhất còn trống trong tập đã chọn (dev: 11–20, eval: 01–10);
- tự suy ra source từ tên miền URL khi có thể, tự đoán language (vi nếu có dấu tiếng Việt);
- không ghi đè file đã có, từ chối nếu công ty đã đủ 2 JD ở vị trí đó;
- sau khi ghi thì chạy lại bộ kiểm tra của scripts/check_raw_data.py cho chính file đó.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from career_rag.config import RAW_JD_DIR  # noqa: E402
from evaluation.gold_schema import EVAL_JD_NUMBERS, POSITIONS, position_codes  # noqa: E402
from scripts.check_raw_data import (  # noqa: E402
    HEADER_SEPARATOR,
    JD_NAME_RE,
    JD_NUMBERS,
    LANGUAGES,
    MAX_JD_PER_COMPANY,
    REQUIRED_KEYS,
    Report,
    _normalize_company,
    check_jd_file,
    parse_jd_text,
)

DEV_NUMBERS = [n for n in JD_NUMBERS if n not in EVAL_JD_NUMBERS]
EVAL_NUMBERS = list(EVAL_JD_NUMBERS)

# Tên miền -> tên nguồn ghi vào siêu dữ liệu.
SOURCE_BY_DOMAIN = {
    "topcv.vn": "TopCV",
    "itviec.com": "ITviec",
    "vietnamworks.com": "VietnamWorks",
    "linkedin.com": "LinkedIn Jobs",
    "careerviet.vn": "CareerViet",
    "glints.com": "Glints",
    # Bài tuyển dụng trong nhóm: không tải tự động, sinh viên dán nội dung bài (ADR 0001 mục 3.1).
    "facebook.com": "Nhóm Facebook",
    "fb.com": "Nhóm Facebook",
}

VIETNAMESE_CHARS_RE = re.compile(
    r"[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]", re.IGNORECASE
)


class NewJdError(Exception):
    """Lỗi người dùng cần sửa; thông điệp bằng tiếng Việt."""


def guess_source(url: str) -> str | None:
    """Suy ra tên nguồn từ tên miền URL, None nếu không nhận ra."""
    host = (urlparse(url).hostname or "").lower()
    for domain, name in SOURCE_BY_DOMAIN.items():
        if host == domain or host.endswith("." + domain):
            return name
    return None


def guess_language(body: str) -> str:
    """vi nếu từ 20% số từ có dấu tiếng Việt, ngược lại en.

    Tính theo tỉ lệ vì tin tiếng Anh trên trang Việt Nam vẫn có vài đề mục tiếng Việt.
    """
    words = re.findall(r"\w+", body)
    marked = sum(1 for word in words if VIETNAMESE_CHARS_RE.search(word))
    return "vi" if words and marked / len(words) >= 0.2 else "en"


def existing_jds(jd_dir: Path, position: str) -> dict[int, Path]:
    """Số thứ tự -> file JD đã có của một vị trí."""
    found: dict[int, Path] = {}
    if not jd_dir.is_dir():
        return found
    for path in jd_dir.iterdir():
        match = JD_NAME_RE.match(path.name)
        if match and match["position"] == position:
            found[int(match["number"])] = path
    return found


def next_free_number(taken: set[int], candidates: list[int]) -> int:
    for number in candidates:
        if number not in taken:
            return number
    raise NewJdError("tập này đã đủ 10 JD; dùng --set khác hoặc --number cụ thể")


def company_count(files: list[Path], company: str) -> int:
    """Số JD đã có của cùng công ty (so tên đã chuẩn hóa khoảng trắng và hoa thường)."""
    target = _normalize_company(company)
    count = 0
    for path in files:
        try:
            metadata, _, _ = parse_jd_text(path.read_bytes().decode("utf-8-sig"))
        except (OSError, UnicodeDecodeError):
            continue
        if _normalize_company(metadata.get("company", "")) == target:
            count += 1
    return count


def build_jd_text(metadata: dict[str, str], body: str) -> str:
    header = "\n".join(f"{key}: {metadata[key]}" for key in REQUIRED_KEYS)
    return f"{header}\n{HEADER_SEPARATOR}\n{body.strip()}\n"


def validate_metadata(metadata: dict[str, str]) -> None:
    url = metadata.get("url", "")
    if url and not url.startswith("http"):
        raise NewJdError("url phải bắt đầu bằng http")
    for key in REQUIRED_KEYS:
        value = metadata.get(key, "")
        if not value:
            raise NewJdError(f"khóa '{key}' đang trống")
        if "\n" in value:
            raise NewJdError(f"khóa '{key}' không được xuống dòng")
    if metadata["language"] not in LANGUAGES:
        raise NewJdError(f"language chỉ nhận {sorted(LANGUAGES)}")


def read_clipboard() -> str:
    try:
        result = subprocess.run(["pbpaste"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise NewJdError("không đọc được clipboard; hãy dùng --from-file") from exc
    return result.stdout.decode("utf-8", errors="replace")


def create_jd(
    position: str,
    body: str,
    fields: dict[str, str | None],
    *,
    jd_set: str = "dev",
    number: int | None = None,
    jd_dir: Path = RAW_JD_DIR,
    ask: Callable[[str, str | None], str] | None = None,
    today: dt.date | None = None,
) -> Path:
    """Ghi một file JD mới và trả về đường dẫn. Không ghi đè file đã có."""
    codes = position_codes()  # đọc lại file: trang thu thập có thể vừa thêm vị trí
    if position not in codes:
        raise NewJdError(f"vị trí phải thuộc {list(codes)}")
    body = body.strip()
    if not body:
        raise NewJdError("nội dung JD trống (clipboard hoặc file rỗng)")
    if any(line.strip() == HEADER_SEPARATOR for line in body.splitlines()[:1]):
        raise NewJdError("nội dung JD bắt đầu bằng '---'; có vẻ đã chép cả phần siêu dữ liệu")

    existing = existing_jds(jd_dir, position)
    if number is None:
        number = next_free_number(set(existing), DEV_NUMBERS if jd_set == "dev" else EVAL_NUMBERS)
    elif number not in JD_NUMBERS:
        raise NewJdError("số thứ tự phải từ 01 đến 20")
    elif number in existing:
        raise NewJdError(f"{existing[number].name} đã tồn tại, không ghi đè")

    metadata: dict[str, str] = {
        "position": position,
        "accessed": (today or dt.date.today()).isoformat(),
    }
    for key in ("url", "title", "company", "source", "language"):
        # Nguồn suy từ URL vừa nhập; ngôn ngữ đoán từ nội dung.
        default = {
            "source": guess_source(metadata.get("url", "")),
            "language": guess_language(body),
        }.get(key)
        value = (fields.get(key) or "").strip()
        # Chỉ hỏi khóa không đoán được; muốn khác giá trị đoán thì truyền --source/--language.
        if not value and not default and ask is not None:
            value = ask(key, default).strip()
        metadata[key] = value or default or ""
    validate_metadata(metadata)

    if company_count(list(existing.values()), metadata["company"]) >= MAX_JD_PER_COMPANY:
        raise NewJdError(
            f"công ty '{metadata['company']}' đã có {MAX_JD_PER_COMPANY} JD ở vị trí {position}"
        )

    jd_dir.mkdir(parents=True, exist_ok=True)
    path = jd_dir / f"{position}_{number:02d}.txt"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(build_jd_text(metadata, body))
    return path


def _ask_stdin(key: str, default: str | None) -> str:
    hint = f" [{default}]" if default else ""
    return input(f"{key}{hint}: ")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tạo file JD mới trong data/raw/jd/.")
    parser.add_argument("position", choices=POSITIONS)
    parser.add_argument("--set", dest="jd_set", choices=("dev", "eval"), default="dev",
                        help="dev = số 11–20 (mặc định), eval = số 01–10")
    parser.add_argument("--number", type=int, help="ép số thứ tự cụ thể (1–20)")
    parser.add_argument("--from-file", type=Path, help="đọc nội dung JD từ file thay vì clipboard")
    for key in ("url", "title", "company", "source", "language"):
        parser.add_argument(f"--{key}")
    parser.add_argument("--jd-dir", type=Path, default=RAW_JD_DIR)
    args = parser.parse_args(argv)

    try:
        if args.from_file:
            body = args.from_file.expanduser().read_text(encoding="utf-8-sig")
        else:
            body = read_clipboard()
        fields = {key: getattr(args, key) for key in ("url", "title", "company", "source", "language")}
        preview = " ".join(body.split())[:120]
        print(f"Nội dung JD ({len(body.strip())} ký tự): {preview}...")
        path = create_jd(
            args.position, body, fields,
            jd_set=args.jd_set, number=args.number, jd_dir=args.jd_dir, ask=_ask_stdin,
        )
    except NewJdError as exc:
        print(f"LỖI: {exc}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nĐã hủy, không ghi file.", file=sys.stderr)
        return 1

    report = Report()
    check_jd_file(path, args.position, report)
    print(f"Đã ghi {path}")
    for line in report.errors:
        print(f"  LỖI: {line}")
    for line in report.warnings:
        print(f"  CẢNH BÁO: {line}")
    if not report.errors and not report.warnings:
        print("  Kiểm tra định dạng: đạt.")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
