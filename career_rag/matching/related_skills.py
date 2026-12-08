"""Đọc bảng kỹ năng gần từ data/gold/skills/related_skills.csv (sinh viên điền tay).

Mỗi dòng là một cặp kỹ năng thay thế được cho nhau (cột `skill_a`, `skill_b`, `note`);
quan hệ hai chiều nên chỉ cần ghi một lần. Kết quả đưa thẳng vào `related_skills` của
RuleBasedEvidenceClassifier và LLMEvidenceClassifier, để hai backend dùng chung một bảng.

- File không tồn tại hoặc chỉ có dòng tiêu đề → bảng rỗng (không xét kỹ năng gần), không lỗi.
- Có `taxonomy`: mỗi ô phải là tên chuẩn có trong danh mục. So bằng match_key nên khác hoa
  thường/khoảng trắng vẫn nhận và đổi về đúng tên chuẩn; ghi alias hay tên lạ thì báo lỗi
  (không tự ánh xạ alias, để file luôn ghi rõ tên chuẩn). Kiểm tra cùng category do
  build_related_skills() làm.
- Mọi lỗi gom lại rồi báo một ValueError, ghi số dòng.
"""
from __future__ import annotations

import csv
from pathlib import Path

from career_rag import config
from career_rag.matching.evidence_rules import build_related_skills
from career_rag.matching.normalizer import SkillTaxonomy, match_key

REQUIRED_COLUMNS: tuple[str, ...] = ("skill_a", "skill_b")


def _resolve(name: str, taxonomy: SkillTaxonomy | None) -> tuple[str | None, str | None]:
    """(tên chuẩn, lỗi). Không có taxonomy thì chỉ gộp khoảng trắng."""
    name = " ".join(name.split())
    if taxonomy is None:
        return name, None
    canonical = taxonomy.normalize(name)
    if canonical is None:
        return None, f"'{name}' không có trong danh mục kỹ năng"
    if match_key(canonical) != match_key(name):
        return None, f"'{name}' là alias, hãy ghi tên chuẩn '{canonical}'"
    return canonical, None


def read_related_pairs(
    path: Path | None = None, taxonomy: SkillTaxonomy | None = None
) -> list[tuple[str, str]]:
    """Đọc các cặp (skill_a, skill_b) từ CSV; mặc định là config.RELATED_SKILLS_PATH.

    Bỏ qua dòng trống hoàn toàn. Thiếu một trong hai ô, thiếu cột, hoặc tên không có trong
    `taxonomy` (khi truyền) thì báo ValueError.
    """
    path = Path(path) if path is not None else config.RELATED_SKILLS_PATH
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        missing_columns = [column for column in REQUIRED_COLUMNS if column not in header]
        if header and missing_columns:
            raise ValueError(f"{path}: thiếu cột {', '.join(missing_columns)}")
        rows = list(reader)

    pairs: list[tuple[str, str]] = []
    errors: list[str] = []
    # Dòng 1 là tiêu đề nên dòng dữ liệu đầu tiên là dòng 2.
    for number, row in enumerate(rows, start=2):
        left_raw = (row.get("skill_a") or "").strip()
        right_raw = (row.get("skill_b") or "").strip()
        if not left_raw and not right_raw:
            continue
        if not left_raw or not right_raw:
            errors.append(f"dòng {number}: cần điền đủ skill_a và skill_b")
            continue
        left, left_error = _resolve(left_raw, taxonomy)
        right, right_error = _resolve(right_raw, taxonomy)
        row_errors = [error for error in (left_error, right_error) if error]
        if row_errors:
            errors.append(f"dòng {number}: " + "; ".join(row_errors))
            continue
        pairs.append((left, right))  # type: ignore[arg-type]
    if errors:
        raise ValueError(f"{path} không hợp lệ:\n- " + "\n- ".join(errors))
    return pairs


def load_related_skills(
    path: Path | None = None, taxonomy: SkillTaxonomy | None = None
) -> dict[str, frozenset[str]]:
    """Bảng kỹ năng gần đối xứng {canonical: {canonical gần}}; rỗng nếu file chưa có cặp nào."""
    return build_related_skills(read_related_pairs(path, taxonomy), taxonomy)
