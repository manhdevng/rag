"""Sinh data/processed/skill_taxonomy.csv từ danh sách ứng viên đã được sinh viên duyệt.

Chạy offline, sinh lại được:

    python scripts/build_skill_taxonomy.py           # hoặc: python -m scripts.build_skill_taxonomy
    python scripts/build_skill_taxonomy.py --strict  # còn dòng chưa duyệt (keep trống) cũng là lỗi

Đầu vào (data/gold/skills/, do sinh viên quyết định):

- candidates_review.csv: chỉ dòng keep=yes được đưa vào danh mục. keep chỉ nhận yes, no
  hoặc để trống (chưa duyệt).
- manual_overrides.csv: sửa một ứng viên theo canonical_proposed (áp dụng cho mọi vị trí).
  Ô để trống thì giữ giá trị đề xuất; '-' thì xóa trắng. Cột aliases khi có giá trị sẽ
  THAY danh sách aliases_proposed. Hai ứng viên đổi về cùng canonical sẽ được gộp.
- manual_additions.csv: kỹ năng thêm tay, bắt buộc có source_url (HUONG_DAN_GAN_NHAN.md quy tắc 4).

Đầu ra: cột canonical, aliases, position, category, prerequisites, source_url (ADR 0001
mục 3.3). Một kỹ năng dùng cho nhiều vị trí là MỘT dòng, position ghi 'backend;data_analyst',
để canonical là duy nhất (evaluation/check_gold.py đọc cột canonical thành tập tên).

Kiểm tra (lỗi thì không ghi file, mã thoát 1): keep giá trị lạ; trùng dòng ứng viên;
override trỏ tới ứng viên không có; category ngoài bộ cố định hoặc mâu thuẫn khi gộp;
hai canonical trùng khóa so khớp; alias trùng giữa hai canonical hoặc trùng canonical
khác; prerequisites trỏ tới canonical không có trong danh mục; thiếu source_url.

Alias tự sinh (không có trong file gold, builder tự thêm; xem add_auto_aliases):

- Đổi tên qua manual_overrides (canonical khác canonical_proposed): thêm canonical_proposed
  (tên gốc từ nguồn) làm alias, cùng các nhãn trong source_labels nếu là "nhãn ngắn":
  tối đa SHORT_LABEL_MAX_WORDS từ và KHÔNG bắt đầu bằng chữ thường. Nhãn ESCO là cụm động
  từ viết thường ("perform data cleansing", "conduct search engine optimisation") nên bị
  loại; nhãn tên riêng/thuật ngữ ("Google Looker Analytics", "Apache Spark") được giữ.
- Tên chuẩn có " / " (dấu gạch chéo có khoảng trắng hai bên, ví dụ "Agile / Scrum"): mỗi
  phần thành một alias. Chỉ tách theo dấu gạch chéo có khoảng trắng hai bên, nên "CI/CD",
  "A/B test" không bị tách. Phần có match_key ngắn hơn 2 ký tự hoặc không có chữ/số thì bỏ.

Alias tự sinh có độ ưu tiên THẤP hơn alias người nhập: trùng (match_key) với canonical hay
alias của kỹ năng khác (ở bất kỳ vị trí nào, vì load_taxonomy bắt mỗi cách viết thuộc một
canonical trên toàn danh mục) thì bỏ và in cảnh báo, không phải lỗi; hai kỹ năng cùng tự
sinh một alias thì bỏ ở cả hai. Schema đầu ra giữ nguyên TAXONOMY_COLUMNS; alias tự sinh
nằm chung cột aliases, danh sách được in ra log ("[alias tự sinh] ...") và trả về trong
BuildResult.auto_aliases để phân biệt với alias người nhập.

Mọi phép so trùng tên (canonical với canonical, alias với alias, alias với canonical) dùng
career_rag.matching.normalizer.match_key, tức cùng khóa mà load_taxonomy dùng khi nạp.
Bất biến: file nào script này ghi ra được thì load_taxonomy nạp được không lỗi
(tests/test_skill_taxonomy.py kiểm tra). Không tự so trùng bằng casefold() hay lower().
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from career_rag.matching.normalizer import match_key  # noqa: E402
from scripts.skill_taxonomy_common import (  # noqa: E402
    ADDITION_COLUMNS,
    ADDITIONS_PATH,
    CATEGORIES,
    CLEAR_MARK,
    OVERRIDE_COLUMNS,
    OVERRIDES_PATH,
    REVIEW_PATH,
    SEP,
    TAXONOMY_COLUMNS,
    TAXONOMY_PATH,
    join_multi,
    split_multi,
)

KEEP_VALUES = {"yes", "no", ""}

# Nhãn nguồn dài hơn số từ này coi là câu mô tả, không dùng làm alias tự sinh.
SHORT_LABEL_MAX_WORDS = 3
# Chỉ tách tên chuẩn theo '/' có khoảng trắng hai bên; 'CI/CD', 'A/B test' giữ nguyên.
CANONICAL_PART_SEPARATOR = re.compile(r"\s+/\s+")
MIN_PART_KEY_LENGTH = 2

RULE_RENAMED = "tên gốc trước khi đổi"
RULE_SOURCE_LABEL = "nhãn nguồn ngắn"
RULE_SLASH_PART = "một phần của tên chuẩn có ' / '"


@dataclass
class Entry:
    """Một dòng ứng viên (đã áp override) hoặc một dòng thêm tay, trước khi gộp."""

    where: str
    canonical: str
    aliases: list[str]
    position: str
    category: str
    prerequisites: list[str]
    source_urls: list[str]
    auto_aliases: list[tuple[str, str]] = field(default_factory=list)  # (alias, quy tắc)


@dataclass
class TaxonomyRow:
    canonical: str
    aliases: list[str] = field(default_factory=list)
    positions: list[str] = field(default_factory=list)
    categories: dict[str, str] = field(default_factory=dict)  # category -> nơi khai báo
    prerequisites: list[str] = field(default_factory=list)
    source_urls: list[str] = field(default_factory=list)
    auto_aliases: list[tuple[str, str]] = field(default_factory=list)  # (alias, quy tắc)


@dataclass
class BuildResult:
    rows: list[dict[str, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    pending: int = 0
    # (canonical, alias, quy tắc) của các alias builder tự thêm và đã ghi ra file.
    auto_aliases: list[tuple[str, str, str]] = field(default_factory=list)


def is_short_label(label: str) -> bool:
    """Nhãn nguồn đủ ngắn để làm alias: tối đa SHORT_LABEL_MAX_WORDS từ, không mở đầu bằng chữ thường."""
    words = label.split()
    return 0 < len(words) <= SHORT_LABEL_MAX_WORDS and not label[0].islower()


def renamed_aliases(proposed: str, source_labels: str) -> list[tuple[str, str]]:
    """Alias tự sinh cho một ứng viên bị đổi tên: tên gốc và các nhãn nguồn ngắn."""
    aliases = [(proposed, RULE_RENAMED)]
    aliases += [(label, RULE_SOURCE_LABEL) for label in split_multi(source_labels) if is_short_label(label)]
    return aliases


def canonical_parts(canonical: str) -> list[str]:
    """Các phần của tên chuẩn ngăn bằng ' / '; rỗng nếu tên không có dấu ngăn đó."""
    parts = [part.strip() for part in CANONICAL_PART_SEPARATOR.split(canonical)]
    if len(parts) < 2:
        return []
    return [part for part in parts
            if len(match_key(part)) >= MIN_PART_KEY_LENGTH and any(ch.isalnum() for ch in part)]


def read_csv(path: Path, required_columns: list[str] | None = None) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in (required_columns or []) if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path.name} thiếu cột: {', '.join(missing)}")
        return [{k: (v or "").strip() for k, v in row.items() if k} for row in reader]


def apply_override(value: str, override: str | None) -> str:
    if not override:
        return value
    return "" if override == CLEAR_MARK else override


def collect_entries(review: list[dict[str, str]], overrides: list[dict[str, str]],
                    additions: list[dict[str, str]], result: BuildResult) -> tuple[list[Entry], dict[str, str]]:
    """Trả về các entry được giữ và bảng đổi tên canonical_proposed -> canonical."""
    override_by_name: dict[str, dict[str, str]] = {}
    for number, row in enumerate(overrides, start=2):
        name = row.get("canonical_proposed", "")
        where = f"manual_overrides.csv:{number}"
        if not name:
            result.errors.append(f"{where}: thiếu canonical_proposed")
        elif name in override_by_name:
            result.errors.append(f"{where}: '{name}' bị override hai lần")
        else:
            override_by_name[name] = row

    proposed_names = {row.get("canonical_proposed", "") for row in review}
    for name in override_by_name:
        if name not in proposed_names:
            result.errors.append(f"manual_overrides.csv: '{name}' không có trong candidates_review.csv")

    rename = {name: apply_override(name, row.get("canonical")) or name
              for name, row in override_by_name.items()}

    entries: list[Entry] = []
    seen_keys: set[tuple[str, str]] = set()
    for number, row in enumerate(review, start=2):
        where = f"candidates_review.csv:{number}"
        position, name = row.get("position", ""), row.get("canonical_proposed", "")
        keep = row.get("keep", "").lower()
        if keep not in KEEP_VALUES:
            result.errors.append(f"{where}: keep='{row.get('keep')}' không hợp lệ (chỉ yes, no hoặc để trống)")
            continue
        if (position, name) in seen_keys:
            result.errors.append(f"{where}: trùng dòng ({position}, {name})")
            continue
        seen_keys.add((position, name))
        if keep == "":
            result.pending += 1
            continue
        if keep == "no":
            continue
        override = override_by_name.get(name, {})
        aliases = apply_override(row.get("aliases_proposed", ""), override.get("aliases"))
        category = apply_override(row.get("category", ""), override.get("category"))
        prerequisites = apply_override(row.get("prerequisites", ""), override.get("prerequisites"))
        renamed = rename.get(name, name) != name
        entries.append(Entry(
            where=where,
            canonical=rename.get(name, name),
            aliases=split_multi(aliases),
            position=position,
            category=category,
            prerequisites=[rename.get(p, p) for p in split_multi(prerequisites)],
            source_urls=split_multi(row.get("source_url", "")),
            auto_aliases=renamed_aliases(name, row.get("source_labels", "")) if renamed else [],
        ))

    for number, row in enumerate(additions, start=2):
        where = f"manual_additions.csv:{number}"
        positions = split_multi(row.get("position", ""))
        if not row.get("canonical") or not positions:
            result.errors.append(f"{where}: thiếu canonical hoặc position")
            continue
        for position in positions:
            entries.append(Entry(
                where=where,
                canonical=row["canonical"],
                aliases=split_multi(row.get("aliases", "")),
                position=position,
                category=row.get("category", ""),
                prerequisites=split_multi(row.get("prerequisites", "")),
                source_urls=split_multi(row.get("source_url", "")),
            ))
    return entries, rename


def merge_entries(entries: list[Entry], result: BuildResult) -> dict[str, TaxonomyRow]:
    merged: dict[str, TaxonomyRow] = {}
    spelling: dict[str, str] = {}  # match_key -> cách viết đầu tiên
    for entry in entries:
        name = entry.canonical
        if not name:
            result.errors.append(f"{entry.where}: canonical rỗng")
            continue
        if SEP in name:
            result.errors.append(f"{entry.where}: canonical '{name}' chứa dấu '{SEP}'")
            continue
        key = match_key(name)
        if not key:
            result.errors.append(f"{entry.where}: canonical '{name}' chỉ gồm dấu câu/khoảng trắng")
            continue
        if key in spelling and spelling[key] != name:
            result.errors.append(
                f"{entry.where}: canonical '{name}' trùng '{spelling[key]}' (chỉ khác hoa thường, "
                "khoảng trắng, ký tự toàn chiều rộng hoặc dấu câu bao ngoài); "
                "thống nhất một cách viết trong manual_overrides.csv"
            )
            continue
        spelling.setdefault(key, name)
        if entry.category not in CATEGORIES:
            result.errors.append(f"{entry.where}: category '{entry.category}' không thuộc {', '.join(CATEGORIES)}")
        if not split_multi(entry.position):
            result.errors.append(f"{entry.where}: thiếu position")
        if not entry.source_urls:
            result.errors.append(f"{entry.where}: '{name}' thiếu source_url")
        row = merged.setdefault(name, TaxonomyRow(name))
        row.categories.setdefault(entry.category, entry.where)
        for target, values in ((row.aliases, entry.aliases), (row.positions, [entry.position]),
                               (row.prerequisites, entry.prerequisites), (row.source_urls, entry.source_urls)):
            for value in values:
                if value and value not in target:
                    target.append(value)
        for auto in entry.auto_aliases:
            if auto not in row.auto_aliases:
                row.auto_aliases.append(auto)
    for row in merged.values():
        if len(row.categories) > 1:
            detail = "; ".join(f"{c} ({w})" for c, w in row.categories.items())
            result.errors.append(f"'{row.canonical}' có nhiều category khi gộp: {detail}; chốt một trong manual_overrides.csv")
    return merged


def check_aliases(merged: dict[str, TaxonomyRow], result: BuildResult) -> None:
    """Kiểm tra alias theo match_key, cùng quy tắc với load_taxonomy; bỏ alias thừa."""
    canonical_by_key = {match_key(name): name for name in merged}
    owner: dict[str, str] = {}
    for row in merged.values():
        own_key = match_key(row.canonical)
        cleaned = []
        cleaned_keys: set[str] = set()
        for alias in row.aliases:
            key = match_key(alias)
            if not key:
                result.warnings.append(f"bỏ alias '{alias}' của '{row.canonical}': chỉ gồm dấu câu/khoảng trắng")
                continue
            if key == own_key:
                continue  # alias trùng chính tên chuẩn thì bỏ, không phải lỗi
            if key in canonical_by_key:
                result.errors.append(f"alias '{alias}' của '{row.canonical}' trùng canonical '{canonical_by_key[key]}'")
            elif key in owner and owner[key] != row.canonical:
                result.errors.append(f"alias '{alias}' dùng cho cả '{owner[key]}' và '{row.canonical}'")
            else:
                owner[key] = row.canonical
                if key not in cleaned_keys:
                    cleaned_keys.add(key)
                    cleaned.append(alias)
        row.aliases = cleaned


def add_auto_aliases(merged: dict[str, TaxonomyRow], result: BuildResult) -> None:
    """Thêm alias tự sinh sau khi alias người nhập đã được kiểm tra (check_aliases).

    Alias tự sinh không bao giờ gây lỗi: trùng canonical/alias của kỹ năng khác thì bỏ và
    cảnh báo, để file ghi ra vẫn nạp được bằng load_taxonomy.
    """
    taken: dict[str, str] = {}  # match_key -> canonical đã sở hữu (tên chuẩn + alias người nhập)
    for row in merged.values():
        taken[match_key(row.canonical)] = row.canonical
        for alias in row.aliases:
            taken.setdefault(match_key(alias), row.canonical)

    # match_key -> [(canonical, alias, quy tắc)] ứng viên alias tự sinh
    proposals: dict[str, list[tuple[str, str, str]]] = {}
    for row in merged.values():
        candidates = row.auto_aliases + [(part, RULE_SLASH_PART) for part in canonical_parts(row.canonical)]
        seen_keys: set[str] = set()
        for alias, rule in candidates:
            key = match_key(alias)
            if not key or key in seen_keys or taken.get(key) == row.canonical:
                continue  # trống, lặp, trùng tên chuẩn hoặc alias sẵn có của chính kỹ năng này
            seen_keys.add(key)
            if key in taken:
                result.warnings.append(
                    f"bỏ alias tự sinh '{alias}' ({rule}) của '{row.canonical}': "
                    f"đã thuộc về '{taken[key]}'"
                )
                continue
            claims = proposals.setdefault(key, [])
            if all(name != row.canonical for name, _, _ in claims):
                claims.append((row.canonical, alias, rule))

    for key, claims in proposals.items():
        if len(claims) > 1:
            owners = ", ".join(f"'{name}'" for name, _, _ in claims)
            result.warnings.append(f"bỏ alias tự sinh '{claims[0][1]}': nhiều kỹ năng cùng sinh ra ({owners})")
            continue
        canonical, alias, rule = claims[0]
        merged[canonical].aliases.append(alias)
        result.auto_aliases.append((canonical, alias, rule))


def check_prerequisites(merged: dict[str, TaxonomyRow], result: BuildResult) -> None:
    for row in merged.values():
        for prerequisite in row.prerequisites:
            if prerequisite == row.canonical:
                result.errors.append(f"'{row.canonical}' tự làm tiên quyết của chính nó")
            elif prerequisite not in merged:
                result.errors.append(
                    f"tiên quyết '{prerequisite}' của '{row.canonical}' không có trong danh mục: "
                    f"giữ '{prerequisite}' (keep=yes) hoặc sửa prerequisites trong manual_overrides.csv ('-' để xóa)"
                )


def build(review: list[dict[str, str]], overrides: list[dict[str, str]],
          additions: list[dict[str, str]], strict: bool = False) -> BuildResult:
    """Ghép, kiểm tra và trả về các dòng taxonomy (chưa ghi file)."""
    result = BuildResult()
    entries, _ = collect_entries(review, overrides, additions, result)
    merged = merge_entries(entries, result)
    check_aliases(merged, result)
    add_auto_aliases(merged, result)
    check_prerequisites(merged, result)
    if result.pending:
        message = f"còn {result.pending} dòng chưa duyệt (keep trống), chưa đưa vào danh mục"
        (result.errors if strict else result.warnings).append(message)
    result.rows = [
        {
            "canonical": row.canonical,
            "aliases": join_multi(row.aliases),
            "position": join_multi(sorted(row.positions)),
            "category": next(iter(row.categories), ""),
            "prerequisites": join_multi(row.prerequisites),
            "source_url": join_multi(row.source_urls),
        }
        for row in sorted(merged.values(), key=lambda r: r.canonical.casefold())
    ]
    return result


def write_taxonomy(rows: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=TAXONOMY_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def ensure_manual_files(overrides_path: Path, additions_path: Path) -> None:
    """Tạo file sửa tay chỉ có dòng tiêu đề nếu chưa có."""
    for path, columns in ((overrides_path, OVERRIDE_COLUMNS), (additions_path, ADDITION_COLUMNS)):
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(",".join(columns) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sinh skill_taxonomy.csv từ ứng viên đã duyệt.")
    parser.add_argument("--review", type=Path, default=REVIEW_PATH)
    parser.add_argument("--overrides", type=Path, default=OVERRIDES_PATH)
    parser.add_argument("--additions", type=Path, default=ADDITIONS_PATH)
    parser.add_argument("--output", type=Path, default=TAXONOMY_PATH)
    parser.add_argument("--strict", action="store_true", help="dòng chưa duyệt cũng là lỗi")
    args = parser.parse_args(argv)

    if not args.review.exists():
        print(f"Không thấy {args.review}; chạy scripts/make_skill_candidates.py trước.", file=sys.stderr)
        return 1
    ensure_manual_files(args.overrides, args.additions)
    try:
        result = build(
            read_csv(args.review, ["position", "canonical_proposed", "keep"]),
            read_csv(args.overrides, ["canonical_proposed"]),
            read_csv(args.additions, ["canonical", "position", "source_url"]),
            strict=args.strict,
        )
    except ValueError as exc:
        print(f"[lỗi] {exc}", file=sys.stderr)
        return 1
    for warning in result.warnings:
        print(f"[cảnh báo] {warning}")
    for canonical, alias, rule in result.auto_aliases:
        print(f"[alias tự sinh] {canonical} <- {alias} ({rule})")
    if result.errors:
        for error in result.errors:
            print(f"[lỗi] {error}", file=sys.stderr)
        print(f"\n{len(result.errors)} lỗi; chưa ghi {args.output}.", file=sys.stderr)
        return 1
    if not result.rows:
        # Không ghi file rỗng: check_gold.py sẽ coi mọi canonical trong nhãn vàng là sai.
        print(f"Chưa có kỹ năng nào keep=yes; chưa ghi {args.output}.")
        return 0
    write_taxonomy(result.rows, args.output)
    counts: dict[str, int] = {}
    for row in result.rows:
        for position in split_multi(row["position"]):
            counts[position] = counts.get(position, 0) + 1
    summary = ", ".join(f"{p} {n}" for p, n in sorted(counts.items()))
    print(f"Đã ghi {args.output}: {len(result.rows)} kỹ năng ({summary}); "
          f"{len(result.auto_aliases)} alias tự sinh.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
