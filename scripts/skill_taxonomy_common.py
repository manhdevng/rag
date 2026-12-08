"""Hằng số và hàm dùng chung cho các script dựng danh mục kỹ năng.

Bố cục dữ liệu (xem ADR 0001 mục 3.3):

- data/raw/skills/<nguồn>/<vị trí>.json  dữ liệu tải từ nguồn, không sửa (fetch_skill_sources.py)
- data/gold/skills/candidates_review.csv danh sách ứng viên; sinh viên CHỈ điền cột keep và note
- data/gold/skills/manual_overrides.csv  sinh viên sửa tên chuẩn, alias, nhóm, tiên quyết
- data/gold/skills/manual_additions.csv  sinh viên thêm kỹ năng không có trong ứng viên
- data/processed/skill_taxonomy.csv      kết quả, sinh lại bằng build_skill_taxonomy.py

Ô nhiều giá trị (aliases, position, prerequisites, source_url, ...) ngăn bằng dấu ';'.

Bộ nhóm kỹ năng cố định (cột category):

- ngon_ngu_lap_trinh  ngôn ngữ lập trình, truy vấn, đánh dấu (Python, SQL, HTML)
- framework           framework và thư viện (Django, React, Pandas)
- cong_cu             phần mềm, nền tảng, dịch vụ (Git, PostgreSQL, Excel, Google Ads)
- ky_thuat            kỹ thuật, phương pháp, việc làm được (REST, unit test, SEO, làm sạch dữ liệu)
- kien_thuc           kiến thức nền, khái niệm (thống kê, mô hình dữ liệu, bảo mật web)
- ky_nang_mem         kỹ năng mềm (giao tiếp, tư duy phản biện, quản lý dự án)
- ngoai_ngu           ngoại ngữ (tiếng Anh)
"""
from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_SKILLS_DIR = PROJECT_ROOT / "data" / "raw" / "skills"
REVIEW_DIR = PROJECT_ROOT / "data" / "gold" / "skills"
REVIEW_PATH = REVIEW_DIR / "candidates_review.csv"
OVERRIDES_PATH = REVIEW_DIR / "manual_overrides.csv"
ADDITIONS_PATH = REVIEW_DIR / "manual_additions.csv"
TAXONOMY_PATH = PROJECT_ROOT / "data" / "processed" / "skill_taxonomy.csv"

SEP = ";"

CATEGORIES = (
    "ngon_ngu_lap_trinh",
    "framework",
    "cong_cu",
    "ky_thuat",
    "kien_thuc",
    "ky_nang_mem",
    "ngoai_ngu",
)

# Cột do script sinh (ghi lại mỗi lần chạy make_skill_candidates.py).
REVIEW_MACHINE_COLUMNS = [
    "position",
    "canonical_proposed",
    "aliases_proposed",
    "category",
    "prerequisites",
    "source",
    "source_labels",
    "source_url",
    "accessed",
    "signals",
    "source_alt_labels",
]
# Cột sinh viên điền; script không bao giờ ghi đè.
REVIEW_HUMAN_COLUMNS = ["keep", "note"]
REVIEW_COLUMNS = REVIEW_MACHINE_COLUMNS + REVIEW_HUMAN_COLUMNS

OVERRIDE_COLUMNS = ["canonical_proposed", "canonical", "aliases", "category", "prerequisites", "note"]
ADDITION_COLUMNS = ["canonical", "aliases", "position", "category", "prerequisites", "source_url", "note"]
TAXONOMY_COLUMNS = ["canonical", "aliases", "position", "category", "prerequisites", "source_url"]

# Giá trị '-' trong manual_overrides.csv nghĩa là xóa trắng ô đó.
CLEAR_MARK = "-"


def split_multi(value: str | None) -> list[str]:
    """Tách ô nhiều giá trị, bỏ khoảng trắng và phần tử rỗng, giữ thứ tự, bỏ trùng."""
    items: list[str] = []
    for part in (value or "").split(SEP):
        part = part.strip()
        if part and part not in items:
            items.append(part)
    return items


def join_multi(values) -> str:
    return SEP.join(split_multi(SEP.join(values)))
