"""Quy ước chung của bộ nhãn vàng, theo ADR 0001 mục 3.5 và data/gold/HUONG_DAN_GAN_NHAN.md."""
from __future__ import annotations

import json
from pathlib import Path

from career_rag.config import SKILL_TAXONOMY_PATH
# Tập nhãn định nghĩa một lần trong career_rag (giống taxonomy_io), import lại ở đây.
from career_rag.matching.schema import EVIDENCE, LEVELS  # noqa: F401

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GOLD_DIR = PROJECT_ROOT / "data" / "gold"
TAXONOMY_PATH = SKILL_TAXONOMY_PATH
LEARNING_DIR = PROJECT_ROOT / "data" / "raw" / "learning"

# Phạm vi đánh giá chính thức chốt trong ADR 0001; vị trí demo thêm sau không gán nhãn.
POSITIONS = ("backend", "data_analyst", "digital_mkt")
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
