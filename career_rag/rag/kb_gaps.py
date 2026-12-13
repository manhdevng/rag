"""Ghi lại kỹ năng mà lộ trình học không tìm được học liệu trong kho (quyết định 13/12/2026).

Mục đích: khép vòng bổ sung kho. Kết quả tìm kiếm web chỉ là "chưa qua duyệt"; sinh viên xem
danh sách này (scripts/show_kb_gaps.py), tự chọn học liệu tốt, thêm vào một file học liệu MỚI
trong data/raw/learning/ rồi chạy lại scripts/ingest_learning.py.

Quy tắc:
- Chỉ ghi khi lộ trình bật RAG (không RAG thì không truy xuất nên không biết kho thiếu gì).
- Một kỹ năng "thiếu" khi bước của nó không có học liệu kho nào (`LearningStep.sources` rỗng),
  dù có hay không có kết quả web.
- Gộp theo (kỹ năng, vị trí): đếm số lần gặp, ngày gặp đầu và cuối; giữ tối đa
  config.KB_GAPS_MAX_WEB_CANDIDATES kết quả web (tên | link) làm gợi ý để duyệt.
- KHÔNG có dữ liệu cá nhân: tên kỹ năng lấy từ JD, vị trí là mã hoặc tên vị trí của JD, kết quả
  web là trang công khai. Không ghi nội dung CV, kỹ năng người dùng xác nhận hay câu trả lời.
- Ghi file là việc phụ: mọi lỗi (thư mục chỉ đọc khi deploy, file hỏng, ...) chỉ ghi log và trả
  về danh sách rỗng, không bao giờ làm hỏng việc lập lộ trình.
- Trên Streamlit Community Cloud ổ đĩa không bền (mất khi khởi động lại), nên danh sách chủ yếu
  có ích khi chạy trên máy sinh viên.
"""
from __future__ import annotations

import csv
import datetime as dt
import logging
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path

from career_rag import config
from career_rag.matching.normalizer import SkillTaxonomy, match_key

logger = logging.getLogger(__name__)

COLUMNS: tuple[str, ...] = (
    "skill", "position", "custom_position", "in_taxonomy",
    "times_seen", "first_seen", "last_seen", "web_candidates",
)
CANDIDATE_SEP = " ;; "
FIELD_SEP = " | "


def _key(skill: str, position: str) -> tuple[str, str]:
    return match_key(skill), match_key(position)


def read_gaps(path: Path | None = None) -> list[dict[str, str]]:
    """Đọc danh sách hiện có; chưa có file thì trả []."""
    path = path or config.KB_GAPS_PATH
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _write_gaps(rows: Iterable[dict[str, str]], path: Path) -> None:
    """Ghi qua file tạm rồi thay thế, để không để lại file dở dang."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".kb_gaps_", suffix=".csv", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _merge_candidates(existing: str, new: Iterable[dict[str, str]], limit: int) -> str:
    items = [item for item in existing.split(CANDIDATE_SEP) if item.strip()] if existing else []
    urls = {item.rsplit(FIELD_SEP, 1)[-1].strip() for item in items}
    for source in new:
        url = (source.get("url") or "").strip()
        if not url or url in urls or len(items) >= limit:
            continue
        title = " ".join((source.get("title") or "").split()).replace(CANDIDATE_SEP, " ")
        items.append(f"{title}{FIELD_SEP}{url}")
        urls.add(url)
    return CANDIDATE_SEP.join(items)


def missing_steps(learning_path) -> list:
    """Các bước của lộ trình không có học liệu kho nào (chỉ khi lộ trình bật RAG)."""
    if not getattr(learning_path, "use_rag", False):
        return []
    return [step for step in learning_path.steps if not step.sources]


def record_learning_gaps(
    learning_path,
    taxonomy: SkillTaxonomy | None = None,
    custom_position: bool = False,
    path: Path | None = None,
    today: dt.date | None = None,
) -> list[str]:
    """Gộp các kỹ năng thiếu học liệu của `learning_path` vào file danh sách; trả tên đã ghi.

    Không bao giờ báo lỗi ra ngoài (xem docstring module).
    """
    steps = missing_steps(learning_path)
    if not steps:
        return []
    path = path or config.KB_GAPS_PATH
    stamp = (today or dt.date.today()).isoformat()
    position = learning_path.position
    try:
        rows = read_gaps(path)
        index = {_key(row.get("skill", ""), row.get("position", "")): row for row in rows}
        recorded: list[str] = []
        for step in steps:
            key = _key(step.skill, position)
            if not key[0]:
                continue
            row = index.get(key)
            if row is None:
                row = {
                    "skill": step.skill,
                    "position": position,
                    "custom_position": "yes" if custom_position else "no",
                    "in_taxonomy": (
                        "yes" if taxonomy is not None and step.skill in taxonomy else "no"
                    ),
                    "times_seen": "0",
                    "first_seen": stamp,
                    "last_seen": stamp,
                    "web_candidates": "",
                }
                rows.append(row)
                index[key] = row
            try:
                row["times_seen"] = str(int(row.get("times_seen") or 0) + 1)
            except ValueError:
                row["times_seen"] = "1"
            row["last_seen"] = stamp
            row["web_candidates"] = _merge_candidates(
                row.get("web_candidates", ""), step.web_sources, config.KB_GAPS_MAX_WEB_CANDIDATES
            )
            recorded.append(step.skill)
        _write_gaps(rows, path)
        return recorded
    except Exception as exc:  # noqa: BLE001 — việc phụ, không được làm hỏng lộ trình
        logger.warning("Không ghi được danh sách kỹ năng thiếu học liệu: %s", type(exc).__name__)
        return []
