"""Đọc và kiểm tra học liệu data/raw/learning/<mã vị trí>.csv (ADR 0001 mục 3.4).

Cột bắt buộc (đúng như ADR): title, publisher, url, skills, level, duration_hours,
language, accessed. Cột tùy chọn `summary` (ADR 0001 mục 3.4, chốt 10/12/2026): 2–3 câu
tóm tắt do sinh viên tự viết sau khi đọc tài liệu. Thiếu cột `summary` (file 8 cột cũ)
thì nội dung nhúng chỉ gồm tiêu đề, nhà phát hành, kỹ năng và mức độ.

Quy tắc kiểm tra (gom mọi lỗi rồi báo một lần bằng LearningDataError, không bỏ qua dòng hỏng):
- đủ cột bắt buộc ở dòng tiêu đề;
- title, publisher, url, skills, language không để trống;
- level thuộc LEARNING_LEVELS; url bắt đầu bằng http:// hoặc https://;
- accessed là ngày YYYY-MM-DD hợp lệ; language thuộc LEARNING_LANGUAGES;
- duration_hours để trống (không rõ) hoặc là số không âm;
- một url chỉ xuất hiện một lần trong mỗi file (id trong kho sinh từ url).

File bổ sung (quyết định 13/12/2026, để bổ sung kho mà không sửa file cũ trong data/raw/):
tên bắt đầu bằng config.LEARNING_SUPPLEMENT_PREFIX ("bo_sung_", ví dụ bo_sung_2026-12.csv),
có thêm cột bắt buộc `position` (một hoặc nhiều mã vị trí, ngăn bằng taxonomy_io.SEP). Mỗi dòng
thành một học liệu cho từng mã vị trí. Khi truyền danh mục, mã vị trí phải có trong danh mục
(bắt lỗi gõ sai, tránh tạo vị trí "mồ côi"). File thường vẫn lấy mã vị trí từ tên file.
load_learning_dir còn kiểm tra trùng (vị trí, url) GIỮA các file, vì id trong kho sinh từ
(vị trí, url): trùng là lỗi, không âm thầm ghi đè.

Ô skills ngăn bằng taxonomy_io.SEP. Khi truyền danh mục kỹ năng, mỗi kỹ năng được chuẩn
hóa về canonical; cách viết không ánh xạ được KHÔNG bị bỏ âm thầm mà nằm ở
`LearningResource.unmapped_skills` và trong `LearningLoadResult.warnings`.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

from career_rag import config
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.matching.taxonomy_io import split_multi

REQUIRED_COLUMNS: tuple[str, ...] = (
    "title", "publisher", "url", "skills", "level", "duration_hours", "language", "accessed",
)
SUMMARY_COLUMN = "summary"
POSITION_COLUMN = "position"  # bắt buộc trong file bổ sung (bo_sung_*.csv)
LEARNING_LEVELS: tuple[str, ...] = ("beginner", "intermediate", "advanced")
LEARNING_LANGUAGES: frozenset[str] = frozenset({"vi", "en"})
LEVEL_DISPLAY: dict[str, str] = {
    "beginner": "Cơ bản", "intermediate": "Trung cấp", "advanced": "Nâng cao",
}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_URL_RE = re.compile(r"^https?://\S+$")


class LearningDataError(ValueError):
    """File học liệu không hợp lệ (thiếu cột, level sai, url sai, ...)."""


@dataclass(frozen=True)
class LearningResource:
    """Một học liệu đã kiểm tra.

    `skills` là canonical khi đọc có danh mục, ngược lại là cách viết gốc đã làm sạch.
    `duration_hours` là None khi ô để trống.
    """

    position: str
    title: str
    publisher: str
    url: str
    skills: tuple[str, ...]
    level: str
    duration_hours: float | None
    language: str
    accessed: str
    summary: str = ""
    unmapped_skills: tuple[str, ...] = ()


@dataclass
class LearningLoadResult:
    """Kết quả đọc: học liệu hợp lệ và cảnh báo (kỹ năng chưa ánh xạ được, ...)."""

    resources: list[LearningResource] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _parse_duration(value: str) -> float | None:
    value = value.strip()
    if not value:
        return None
    number = float(value.replace(",", "."))  # chấp nhận "1,5" kiểu Việt Nam
    if number < 0 or number != number:  # âm hoặc NaN
        raise ValueError(value)
    return number


def _is_valid_date(value: str) -> bool:
    if not _DATE_RE.match(value):
        return False
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def is_supplement_file(path: Path) -> bool:
    """File bổ sung: tên bắt đầu bằng config.LEARNING_SUPPLEMENT_PREFIX (xem docstring module)."""
    return Path(path).name.startswith(config.LEARNING_SUPPLEMENT_PREFIX)


def read_learning_csv(
    path: Path, taxonomy: SkillTaxonomy | None = None, position: str | None = None
) -> LearningLoadResult:
    """Đọc một file học liệu; mã vị trí mặc định lấy từ tên file (backend.csv -> backend).

    File bổ sung (bo_sung_*.csv) lấy mã vị trí từ cột `position` của từng dòng.
    Báo LearningDataError liệt kê mọi lỗi nếu file có dòng không hợp lệ.
    """
    path = Path(path)
    supplement = position is None and is_supplement_file(path)
    position = position or path.stem
    errors: list[str] = []
    result = LearningLoadResult()
    seen_urls: dict[str, int] = {}

    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = [name.strip() for name in (reader.fieldnames or [])]
        required = (*REQUIRED_COLUMNS, POSITION_COLUMN) if supplement else REQUIRED_COLUMNS
        missing = [column for column in required if column not in header]
        if missing:
            raise LearningDataError(f"{path.name}: thiếu cột {', '.join(missing)}")
        reader.fieldnames = header
        rows = list(reader)

    # Dòng 1 là tiêu đề nên dòng dữ liệu đầu tiên là dòng 2.
    for number, row in enumerate(rows, start=2):
        cell = {key: (value or "").strip() for key, value in row.items() if key is not None}
        where = f"{path.name}:{number}"
        row_errors: list[str] = []

        for column in ("title", "publisher", "url", "skills", "language"):
            if not cell.get(column):
                row_errors.append(f"{where}: thiếu {column}")
        url = cell.get("url", "")
        if url and not _URL_RE.match(url):
            row_errors.append(f"{where}: url '{url}' phải bắt đầu bằng http:// hoặc https://")
        elif url in seen_urls:
            row_errors.append(f"{where}: url trùng với dòng {seen_urls[url]}: {url}")
        elif url:
            seen_urls[url] = number
        level = cell.get("level", "")
        if level not in LEARNING_LEVELS:
            row_errors.append(
                f"{where}: level '{level}' không hợp lệ, chỉ nhận {list(LEARNING_LEVELS)}"
            )
        language = cell.get("language", "")
        if language and language not in LEARNING_LANGUAGES:
            row_errors.append(
                f"{where}: language '{language}' không hợp lệ, chỉ nhận {sorted(LEARNING_LANGUAGES)}"
            )
        accessed = cell.get("accessed", "")
        if not _is_valid_date(accessed):
            row_errors.append(f"{where}: accessed '{accessed}' phải là ngày YYYY-MM-DD hợp lệ")
        duration: float | None = None
        try:
            duration = _parse_duration(cell.get("duration_hours", ""))
        except ValueError:
            row_errors.append(
                f"{where}: duration_hours '{cell.get('duration_hours')}' phải là số không âm hoặc để trống"
            )

        raw_skills = split_multi(cell.get("skills"))
        if cell.get("skills") and not raw_skills:
            row_errors.append(f"{where}: skills không có kỹ năng nào sau khi tách")
        row_positions = [position]
        if supplement:
            row_positions = split_multi(cell.get(POSITION_COLUMN))
            if not row_positions:
                row_errors.append(f"{where}: thiếu position (mã vị trí, ngăn bằng ';')")
            elif taxonomy is not None:
                unknown = [code for code in row_positions if code not in taxonomy.positions]
                if unknown:
                    row_errors.append(
                        f"{where}: mã vị trí không có trong danh mục: {', '.join(unknown)} "
                        f"(đang có: {', '.join(sorted(taxonomy.positions))})"
                    )
        if row_errors:
            errors.extend(row_errors)
            continue

        unmapped: list[str] = []
        if taxonomy is None:
            skills = raw_skills
        else:
            mapped, unmapped = taxonomy.normalize_many(raw_skills)
            skills = []
            for item in mapped:
                if item.canonical not in skills:
                    skills.append(item.canonical)
            if unmapped:
                result.warnings.append(
                    f"{where}: kỹ năng chưa có trong danh mục, không dùng để lọc được: "
                    + ", ".join(unmapped)
                )
            if not skills:
                result.warnings.append(f"{where}: không kỹ năng nào ánh xạ được về danh mục")

        for row_position in row_positions:
            result.resources.append(LearningResource(
                position=row_position,
                title=cell["title"],
                publisher=cell["publisher"],
                url=url,
                skills=tuple(skills),
                level=level,
                duration_hours=duration,
                language=language,
                accessed=accessed,
                summary=cell.get(SUMMARY_COLUMN, ""),
                unmapped_skills=tuple(unmapped),
            ))

    if errors:
        raise LearningDataError("Học liệu không hợp lệ:\n- " + "\n- ".join(errors))
    return result


def load_learning_dir(
    directory: Path | None = None, taxonomy: SkillTaxonomy | None = None
) -> LearningLoadResult:
    """Đọc mọi file *.csv trong thư mục học liệu (mặc định config.RAW_LEARNING_DIR).

    Gom lỗi của mọi file rồi báo một lần. Thư mục không tồn tại hoặc không có file nào
    thì báo FileNotFoundError, tránh nạp kho rỗng mà không ai biết.
    """
    directory = Path(directory) if directory is not None else config.RAW_LEARNING_DIR
    files = sorted(directory.glob("*.csv")) if directory.exists() else []
    if not files:
        raise FileNotFoundError(f"Chưa có file học liệu *.csv trong {directory}")
    combined = LearningLoadResult()
    errors: list[str] = []
    owner: dict[tuple[str, str], str] = {}  # (vị trí, url) -> tên file đầu tiên chứa nó
    for path in files:
        try:
            loaded = read_learning_csv(path, taxonomy)
        except LearningDataError as exc:
            errors.append(str(exc))
            continue
        for resource in loaded.resources:
            key = (resource.position, resource.url)
            if key in owner and owner[key] != path.name:
                errors.append(
                    f"{path.name}: url đã có trong {owner[key]} cho vị trí "
                    f"{resource.position}: {resource.url} (bỏ dòng trùng ở một trong hai file)"
                )
            owner.setdefault(key, path.name)
        combined.resources.extend(loaded.resources)
        combined.warnings.extend(loaded.warnings)
    if errors:
        raise LearningDataError("\n".join(errors))
    return combined
