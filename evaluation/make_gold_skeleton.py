"""Tạo file khung rỗng cho bộ nhãn vàng trong data/gold/, để người gán chỉ việc điền nhãn.

Script KHÔNG gán nhãn và KHÔNG ghi đè file đã có, vì nhãn vàng là công sức gán tay.

    python -m evaluation.make_gold_skeleton                     # tạo các file còn thiếu
    python -m evaluation.make_gold_skeleton --fill-match-pairs  # sau khi gán xong jd_skills

--fill-match-pairs chép danh sách kỹ năng của từng JD trong jd_skills.jsonl sang các cặp
trong match_pairs.jsonl còn trống nhãn, với "evidence" để trống cho người gán điền.
Cặp đã có nhãn thì giữ nguyên.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from evaluation.gold_schema import (
    CV_FILE,
    GOLD_DIR,
    JD_FILE,
    JDS_PER_CV,
    PAIRS_FILE,
    POSITIONS,
    QUERIES_FILE,
    cv_ids,
    eval_jd_ids,
    query_ids,
    write_jsonl,
)

# Seed cố định để phép ghép CV–JD sinh lại được y hệt; đổi seed là đổi bộ đánh giá.
PAIRING_SEED = 2026


def build_pairs() -> list[tuple[str, str]]:
    """Ghép mỗi CV với 3 JD khác nhau cùng vị trí; 3 persona dùng 9 JD không trùng nhau."""
    rng = random.Random(PAIRING_SEED)
    pairs = []
    for position in POSITIONS:
        jds = eval_jd_ids(position)
        rng.shuffle(jds)
        for index, cv_id in enumerate(cv_ids(position)):
            chosen = sorted(jds[index * JDS_PER_CV:(index + 1) * JDS_PER_CV])
            pairs.extend((cv_id, jd_id) for jd_id in chosen)
    return pairs


def skeleton_records() -> dict[str, list[dict]]:
    return {
        JD_FILE: [
            {"jd_id": jd_id, "position": position, "skills": [], "notes": ""}
            for position in POSITIONS
            for jd_id in eval_jd_ids(position)
        ],
        CV_FILE: [
            {"cv_id": cv_id, "position": position, "skills": [], "notes": ""}
            for position in POSITIONS
            for cv_id in cv_ids(position)
        ],
        PAIRS_FILE: [
            {"cv_id": cv_id, "jd_id": jd_id, "labels": [], "notes": ""}
            for cv_id, jd_id in build_pairs()
        ],
        QUERIES_FILE: [
            {"query_id": query_id, "position": position, "query": "", "relevant": [], "notes": ""}
            for position in POSITIONS
            for query_id in query_ids(position)
        ],
    }


def create_missing(gold_dir: Path) -> list[str]:
    """Tạo các file khung còn thiếu; trả về tên các file đã tạo."""
    gold_dir.mkdir(parents=True, exist_ok=True)
    created = []
    for name, records in skeleton_records().items():
        path = gold_dir / name
        if path.exists():
            continue
        write_jsonl(path, records)
        created.append(name)
    return created


def fill_match_pairs(gold_dir: Path) -> int:
    """Điền danh sách yêu cầu cho các cặp còn trống từ jd_skills; trả về số cặp đã điền."""
    jd_path, pairs_path = gold_dir / JD_FILE, gold_dir / PAIRS_FILE
    jd_skills = {}
    for line in jd_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            jd_skills[record["jd_id"]] = [skill["canonical"] for skill in record["skills"]]

    pairs = [json.loads(line) for line in pairs_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    filled = 0
    for pair in pairs:
        skills = jd_skills.get(pair["jd_id"], [])
        if pair["labels"] or not skills:
            continue
        pair["labels"] = [{"canonical": name, "evidence": "", "quote": ""} for name in skills]
        filled += 1
    write_jsonl(pairs_path, pairs)
    return filled


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tạo file khung cho bộ nhãn vàng.")
    parser.add_argument("--gold-dir", type=Path, default=GOLD_DIR)
    parser.add_argument("--fill-match-pairs", action="store_true",
                        help="điền yêu cầu từ jd_skills vào các cặp CV–JD còn trống")
    args = parser.parse_args(argv)

    if args.fill_match_pairs:
        filled = fill_match_pairs(args.gold_dir)
        print(f"Đã điền danh sách yêu cầu cho {filled} cặp CV–JD.")
        return 0

    created = create_missing(args.gold_dir)
    if created:
        print("Đã tạo: " + ", ".join(created))
    else:
        print("Mọi file khung đã có sẵn, không ghi đè.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
