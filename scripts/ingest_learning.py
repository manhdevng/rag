"""Nạp học liệu data/raw/learning/*.csv vào kho Chroma tại config.CHROMA_DIR.

    python scripts/ingest_learning.py
    python scripts/ingest_learning.py --learning-dir data/raw/learning --no-taxonomy

Hai loại file: <mã vị trí>.csv (mã lấy từ tên file) và file bổ sung bo_sung_*.csv có thêm cột
`position` (một hoặc nhiều mã, ngăn bằng ';'), dùng để thêm học liệu mà không sửa file cũ.
Cùng (vị trí, url) xuất hiện ở hai file là lỗi. Luôn nạp CẢ thư mục: học liệu của một vị trí
không còn trong bất kỳ file nào (kể cả file bổ sung) sẽ bị xóa khỏi kho.

Chỉ ĐỌC data/raw/. Cần GOOGLE_API_KEY cho embedding (qua career_rag.llm, có cache nên
chạy lại không tốn thêm lượt gọi). Chạy lại nhiều lần không nhân đôi tài liệu; học liệu
đã bỏ khỏi CSV của một vị trí bị xóa khỏi kho. Mã thoát 1 nếu dữ liệu học liệu có lỗi.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from career_rag import config  # noqa: E402
from career_rag.matching.normalizer import load_taxonomy  # noqa: E402
from career_rag.rag.learning_io import LearningDataError, load_learning_dir  # noqa: E402
from career_rag.rag.store import ingest_resources, open_client, open_collection  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Nạp học liệu vào kho Chroma.")
    parser.add_argument("--learning-dir", type=Path, default=config.RAW_LEARNING_DIR)
    parser.add_argument("--chroma-dir", type=Path, default=config.CHROMA_DIR)
    parser.add_argument("--no-taxonomy", action="store_true",
                        help="Không chuẩn hóa skills về danh mục (chỉ để thử).")
    args = parser.parse_args(argv)

    taxonomy = None
    if not args.no_taxonomy:
        try:
            taxonomy = load_taxonomy()
        except FileNotFoundError as exc:
            print(f"LỖI: {exc}\nDùng --no-taxonomy nếu muốn nạp không chuẩn hóa.")
            return 1
    try:
        loaded = load_learning_dir(args.learning_dir, taxonomy)
    except (LearningDataError, FileNotFoundError) as exc:
        print(f"LỖI: {exc}")
        return 1

    for warning in loaded.warnings:
        print(f"CẢNH BÁO: {warning}")
    collection = open_collection(open_client(args.chroma_dir), create=True)
    report = ingest_resources(loaded.resources, collection)
    print(f"Đã nạp {report.upserted} học liệu cho vị trí: {', '.join(report.positions)}.")
    if report.removed:
        print(f"Đã xóa {len(report.removed)} học liệu không còn trong CSV.")
    print(f"Kho hiện có {collection.count()} tài liệu tại {args.chroma_dir}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
