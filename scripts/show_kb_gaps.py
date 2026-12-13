"""Xem danh sách kỹ năng mà lộ trình học không tìm được học liệu trong kho.

    python scripts/show_kb_gaps.py
    python scripts/show_kb_gaps.py --position backend --min-seen 2

Danh sách do app ghi vào config.KB_GAPS_PATH (data/kb/kb_gaps.csv) mỗi lần lập lộ trình có RAG.
Cách bổ sung kho: chọn học liệu tốt (kể cả từ cột gợi ý web, sau khi tự mở và kiểm tra), ghi vào
một file bổ sung MỚI data/raw/learning/bo_sung_<ngày>.csv: các cột như ADR 0001 mục 3.4 cộng cột
`position` (mã vị trí trong danh mục, nhiều mã ngăn bằng ';'); không sửa file cũ. Kỹ năng phải có
trong danh mục kỹ năng thì học liệu mới được gắn khi lập lộ trình. Rồi chạy lại
scripts/ingest_learning.py.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from career_rag import config  # noqa: E402
from career_rag.matching.normalizer import match_key  # noqa: E402
from career_rag.rag.kb_gaps import CANDIDATE_SEP, read_gaps  # noqa: E402


def _seen(row: dict[str, str]) -> int:
    try:
        return int(row.get("times_seen") or 0)
    except ValueError:
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Xem kỹ năng thiếu học liệu trong kho.")
    parser.add_argument("--path", type=Path, default=config.KB_GAPS_PATH)
    parser.add_argument("--position", help="Chỉ hiện một vị trí (mã hoặc tên).")
    parser.add_argument("--min-seen", type=int, default=1, help="Chỉ hiện kỹ năng gặp ít nhất N lần.")
    args = parser.parse_args(argv)

    rows = read_gaps(args.path)
    if args.position:
        rows = [row for row in rows if match_key(row.get("position", "")) == match_key(args.position)]
    rows = [row for row in rows if _seen(row) >= args.min_seen]
    if not rows:
        print(f"Chưa có kỹ năng nào thiếu học liệu (file: {args.path}).")
        return 0

    rows.sort(key=lambda row: (-_seen(row), row.get("position", ""), row.get("skill", "")))
    print(f"{len(rows)} kỹ năng thiếu học liệu trong kho (sắp theo số lần gặp):\n")
    for row in rows:
        flags = []
        if row.get("custom_position") == "yes":
            flags.append("vị trí khác")
        if row.get("in_taxonomy") != "yes":
            flags.append("ngoài danh mục kỹ năng")
        flag_text = f" [{', '.join(flags)}]" if flags else ""
        print(f"- {row.get('skill')} — {row.get('position')}{flag_text}: gặp {_seen(row)} lần, "
              f"lần cuối {row.get('last_seen')}")
        for candidate in filter(None, (row.get("web_candidates") or "").split(CANDIDATE_SEP)):
            print(f"    gợi ý web (chưa duyệt): {candidate.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
