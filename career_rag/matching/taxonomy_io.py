"""Định dạng và đọc file danh mục kỹ năng data/processed/skill_taxonomy.csv.

Đây là nơi DUY NHẤT định nghĩa dấu ngăn ô nhiều giá trị và cột của danh mục (ADR 0001
mục 3.3). scripts/skill_taxonomy_common.py (dựng danh mục) và evaluation/check_gold.py
(kiểm tra nhãn vàng) import lại từ đây, để sản phẩm, script dựng dữ liệu và công cụ đánh
giá luôn đọc cùng một định dạng. Chiều phụ thuộc là scripts/, evaluation/ -> career_rag/,
không bao giờ ngược lại.
"""
from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from pathlib import Path

# Ô nhiều giá trị (aliases, position, prerequisites, source_url, ...) ngăn bằng dấu ';'.
SEP = ";"

TAXONOMY_COLUMNS = ["canonical", "aliases", "position", "category", "prerequisites", "source_url"]


def split_multi(value: str | None) -> list[str]:
    """Tách ô nhiều giá trị, bỏ khoảng trắng và phần tử rỗng, giữ thứ tự, bỏ trùng."""
    items: list[str] = []
    for part in (value or "").split(SEP):
        part = part.strip()
        if part and part not in items:
            items.append(part)
    return items


def join_multi(values: Iterable[str]) -> str:
    """Ghép danh sách thành một ô, cùng quy tắc làm sạch với split_multi."""
    return SEP.join(split_multi(SEP.join(values)))


def read_taxonomy_rows(path: Path, required: Sequence[str] = ()) -> list[dict[str, str]]:
    """Đọc skill_taxonomy.csv thành danh sách dòng (dict theo tên cột).

    `required` là các cột bắt buộc phải có ở dòng tiêu đề; thiếu thì báo ValueError.
    File không tồn tại thì để FileNotFoundError đi lên, người gọi tự quyết định xử lý.
    Ô trống (None khi dòng thiếu cột) được đổi thành chuỗi rỗng.
    """
    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        missing = [column for column in required if column not in header]
        if missing:
            raise ValueError(f"{path}: thiếu cột {', '.join(missing)} trong danh mục kỹ năng")
        return [
            {key: (value or "") for key, value in row.items() if key is not None}
            for row in reader
        ]
