"""Đếm ứng viên kỹ năng xuất hiện trong bộ CV tự soạn, làm gợi ý khi duyệt cột keep.

Chạy: .venv/bin/python sandbox/cv_skill_coverage.py <thư mục CV> [<thư mục CV> ...]
Kết quả ghi vào sandbox/out/. Đây là gợi ý, không thay quyết định duyệt của sinh viên.
"""

import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
CANDIDATES = ROOT / "data/gold/skills/candidates_review.csv"
OUT_DIR = ROOT / "sandbox/out"

# Vai trò CV ánh xạ về mã vị trí trong ADR 0001; vai trò khác chỉ tính vào cột toàn bộ.
ROLE_TO_POSITION = {
    "data-analyst": "data_analyst",
    "java-backend-developer": "backend",
}
SKILL_HEADINGS = ("KỸ NĂNG", "SKILLS")


def role_of(pdf: Path) -> str:
    name = pdf.stem.removeprefix("cv-fresher-").removesuffix("-en")
    return name


def read_text(pdf: Path) -> str:
    with pymupdf.open(pdf) as doc:
        return "".join(page.get_text() for page in doc)


def skills_section_terms(text: str) -> list[str]:
    lines = text.splitlines()
    start = next(
        (i for i, line in enumerate(lines) if line.strip().upper().startswith(SKILL_HEADINGS)),
        None,
    )
    if start is None:
        return []
    terms = []
    for line in lines[start + 1 :]:
        if ":" not in line:
            continue
        for part in re.split(r"[,()]", line.split(":", 1)[1]):
            part = part.strip(" .;")
            if part:
                terms.append(part)
    return terms


def term_pattern(term: str) -> re.Pattern:
    flags = 0 if len(term) <= 2 else re.IGNORECASE
    return re.compile(r"(?<![\w+#])" + re.escape(term) + r"(?![\w+#])", flags)


def load_candidates() -> list[dict]:
    with CANDIDATES.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        terms = {row["canonical_proposed"]}
        for col in ("aliases_proposed", "source_labels"):
            terms.update(t.strip() for t in row[col].split(";") if t.strip())
        row["_patterns"] = [term_pattern(t) for t in terms]
    return rows


def main(folders: list[str]) -> None:
    texts_by_role: dict[str, str] = defaultdict(str)
    terms_by_role: dict[str, list[str]] = defaultdict(list)
    for folder in folders:
        for pdf in sorted(Path(folder).glob("*.pdf")):
            text = read_text(pdf)
            texts_by_role[role_of(pdf)] += "\n" + text
            terms_by_role[role_of(pdf)] += skills_section_terms(text)

    candidates = load_candidates()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    with (OUT_DIR / "candidate_cv_mentions.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["position", "canonical_proposed", "n_cv_cung_vi_tri", "n_cv_tat_ca", "vai_tro_cv"]
        )
        for row in candidates:
            roles = sorted(
                role
                for role, text in texts_by_role.items()
                if any(p.search(text) for p in row["_patterns"])
            )
            same = [r for r in roles if ROLE_TO_POSITION.get(r) == row["position"]]
            writer.writerow(
                [row["position"], row["canonical_proposed"], len(same), len(roles), ";".join(roles)]
            )

    all_patterns = [p for row in candidates for p in row["_patterns"]]
    unmatched: dict[str, set[str]] = defaultdict(set)
    for role, terms in terms_by_role.items():
        for term in terms:
            if not any(p.search(term) for p in all_patterns):
                unmatched[term.lower()].add(role)

    with (OUT_DIR / "cv_skills_not_in_candidates.csv").open(
        "w", newline="", encoding="utf-8"
    ) as f:
        writer = csv.writer(f)
        writer.writerow(["ky_nang_trong_cv", "n_vai_tro", "vi_tri_lien_quan", "vai_tro_cv"])
        for term, roles in sorted(unmatched.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            positions = sorted({ROLE_TO_POSITION[r] for r in roles if r in ROLE_TO_POSITION})
            writer.writerow([term, len(roles), ";".join(positions), ";".join(sorted(roles))])

    print(f"Đã đọc {len(texts_by_role)} vai trò CV; ghi kết quả vào {OUT_DIR}")


if __name__ == "__main__":
    main(sys.argv[1:])
