"""Quy ước chung của bộ nhãn vàng, theo ADR 0001 mục 3.5 và data/gold/HUONG_DAN_GAN_NHAN.md."""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from pathlib import Path

from career_rag.config import SKILL_TAXONOMY_PATH
# Tập nhãn định nghĩa một lần trong career_rag (giống taxonomy_io), import lại ở đây.
from career_rag.matching.schema import EVIDENCE, LEVELS  # noqa: F401

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GOLD_DIR = PROJECT_ROOT / "data" / "gold"
TAXONOMY_PATH = SKILL_TAXONOMY_PATH
LEARNING_DIR = PROJECT_ROOT / "data" / "raw" / "learning"

# Danh sách vị trí của bộ đánh giá (ADR 0001, sửa đổi 14/12/2026): đọc từ evaluation/positions.csv,
# sinh viên thêm vị trí mới trên trang thu thập JD. Mỗi vị trí: 20 JD (01–10 đánh giá, 11–20 phát
# triển) và đủ các CV persona.
POSITIONS_PATH = PROJECT_ROOT / "evaluation" / "positions.csv"
POSITION_CODE_RE = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")
POSITION_CODE_MAX = 30


class PositionError(ValueError):
    """Tên hoặc mã vị trí không hợp lệ, hoặc đã có."""


def load_positions(path: Path | None = None) -> dict[str, str]:
    """Mã vị trí -> tên hiển thị, theo thứ tự trong file."""
    path = path or POSITIONS_PATH
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["code"].strip(): row["label"].strip() for row in csv.DictReader(handle)
                if row.get("code", "").strip()}


def position_codes(path: Path | None = None) -> tuple[str, ...]:
    return tuple(load_positions(path))


def make_position_code(label: str) -> str:
    """Mã vị trí từ tên: bỏ dấu, chữ thường, các cụm ngăn bằng '_' (ví dụ 'Kế toán tổng hợp' -> 'ke_toan_tong_hop')."""
    text = unicodedata.normalize("NFKD", label.replace("Đ", "D").replace("đ", "d"))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    words = re.findall(r"[a-z0-9]+", text)
    code = "_".join(words)[:POSITION_CODE_MAX].strip("_")
    if code and code[0].isdigit():
        code = "p_" + code
    return code


def add_position(label: str, path: Path | None = None) -> str:
    """Thêm một vị trí vào danh sách; trả về mã. Lỗi PositionError nếu tên trống, mã sai hoặc đã có."""
    path = path or POSITIONS_PATH
    label = " ".join(label.split())
    if not label:
        raise PositionError("tên vị trí trống")
    code = make_position_code(label)
    if not POSITION_CODE_RE.match(code):
        raise PositionError(f"không tạo được mã hợp lệ từ '{label}'")
    current = load_positions(path)
    if code in current:
        raise PositionError(f"vị trí '{current[code]}' (mã {code}) đã có")
    if label.casefold() in {name.casefold() for name in current.values()}:
        raise PositionError(f"vị trí '{label}' đã có")
    rows = [{"code": key, "label": name} for key, name in current.items()] + [{"code": code, "label": label}]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["code", "label"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return code


# Giá trị lúc nạp module, cho các script chạy một lần (kiểm tra dữ liệu, nhãn vàng). Trang thu thập
# JD thêm vị trí khi đang chạy nên gọi position_codes() để đọc lại file.
POSITIONS = position_codes()
PERSONAS = ("fresh", "exp1", "switch")
EVAL_JD_NUMBERS = range(1, 11)
JDS_PER_CV = 3
QUERIES_PER_POSITION = 10

JD_FILE = "jd_skills.jsonl"
CV_FILE = "cv_skills.jsonl"
PAIRS_FILE = "match_pairs.jsonl"
QUERIES_FILE = "retrieval_queries.jsonl"


def eval_jd_ids(position: str) -> list[str]:
    return [f"{position}_{n:02d}" for n in EVAL_JD_NUMBERS]


def cv_ids(position: str) -> list[str]:
    return [f"{position}_{persona}" for persona in PERSONAS]


def query_ids(position: str) -> list[str]:
    return [f"q_{position}_{n:02d}" for n in range(1, QUERIES_PER_POSITION + 1)]


def write_jsonl(path: Path, records: list[dict]) -> None:
    lines = [json.dumps(record, ensure_ascii=False) for record in records]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
