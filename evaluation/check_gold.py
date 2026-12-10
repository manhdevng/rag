"""Kiểm tra định dạng bộ nhãn vàng theo data/gold/HUONG_DAN_GAN_NHAN.md.

Chỉ kiểm tra hình thức (JSON, trường, mã, số lượng, khớp danh mục); không đánh giá nhãn
đúng hay sai, việc đó do người gán quyết định.

    python -m evaluation.check_gold           # bản ghi chưa gán chỉ được đếm vào tiến độ
    python -m evaluation.check_gold --strict  # trước khi commit bản cuối: chưa gán cũng là lỗi

Mã thoát 1 nếu có lỗi.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from career_rag.matching.normalizer import match_key
from career_rag.matching.taxonomy_io import read_taxonomy_rows, split_multi
from evaluation.gold_schema import (
    CV_FILE,
    EVIDENCE,
    GOLD_DIR,
    JD_FILE,
    JDS_PER_CV,
    LEARNING_DIR,
    LEVELS,
    PAIRS_FILE,
    POSITIONS,
    QUERIES_FILE,
    TAXONOMY_PATH,
    cv_ids,
    eval_jd_ids,
    query_ids,
)

MAX_EMPTY_QUERIES_PER_POSITION = 2


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    progress: dict[str, tuple[int, int]] = field(default_factory=dict)

    def error(self, where: str, message: str) -> None:
        self.errors.append(f"{where}: {message}")

    def warn(self, where: str, message: str) -> None:
        self.warnings.append(f"{where}: {message}")


def load_jsonl(path: Path, report: Report) -> list[tuple[int, dict]]:
    """Đọc JSONL, trả về (số dòng, bản ghi); dòng trống và JSON hỏng được ghi lỗi."""
    records = []
    if not path.exists():
        report.error(path.name, "không tìm thấy file (chạy python -m evaluation.make_gold_skeleton)")
        return records
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        where = f"{path.name}:{number}"
        if not line.strip():
            report.error(where, "dòng trống")
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            report.error(where, f"JSON hỏng ({exc.msg})")
            continue
        if not isinstance(record, dict):
            report.error(where, "mỗi dòng phải là một đối tượng JSON")
            continue
        records.append((number, record))
    return records


def load_taxonomy(path: Path) -> set[str] | None:
    """Tập tên chuẩn trong danh mục; None nếu chưa có file.

    Chỉ cần cột canonical nên không dựng bảng tra alias của career_rag.matching.normalizer
    (bảng đó báo lỗi khi alias tranh chấp, còn ở đây chỉ kiểm tra tên trong nhãn vàng).
    """
    if not path.exists():
        return None
    return {row["canonical"].strip() for row in read_taxonomy_rows(path) if row.get("canonical", "").strip()}


@dataclass
class TaxonomyInfo:
    """Thông tin danh mục cần cho kiểm tra nhãn vàng: vị trí của từng tên chuẩn và khóa so khớp."""

    positions: dict[str, frozenset[str]]  # canonical -> vị trí (rỗng nếu file không có cột position)
    by_key: dict[str, str]  # match_key(canonical) -> canonical, để gợi ý khi chỉ sai hoa thường

    def __contains__(self, name: object) -> bool:
        return name in self.positions


def load_taxonomy_info(path: Path) -> TaxonomyInfo | None:
    """Như load_taxonomy nhưng giữ cả vị trí; None nếu chưa có file."""
    if not path.exists():
        return None
    positions: dict[str, frozenset[str]] = {}
    for row in read_taxonomy_rows(path):
        name = row.get("canonical", "").strip()
        if name:
            positions[name] = frozenset(split_multi(row.get("position", "")))
    return TaxonomyInfo(positions, {match_key(name): name for name in positions})


def load_learning_urls(directory: Path) -> set[str] | None:
    files = sorted(directory.glob("*.csv")) if directory.exists() else []
    if not files:
        return None
    urls = set()
    for path in files:
        with path.open(encoding="utf-8", newline="") as handle:
            urls.update(row["url"].strip() for row in csv.DictReader(handle) if row.get("url"))
    return urls


def is_nonempty_str(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def check_common(where: str, record: dict, id_key: str, list_key: str, report: Report) -> bool:
    """Kiểm tra mã, vị trí, notes và kiểu danh sách; trả về False nếu bản ghi hỏng nặng."""
    if not is_nonempty_str(record.get(id_key)):
        report.error(where, f"thiếu '{id_key}'")
        return False
    position = record.get("position")
    if position not in POSITIONS:
        report.error(where, f"'position' phải là một trong {', '.join(POSITIONS)}")
    elif not record[id_key].removeprefix("q_").startswith(position + "_"):
        report.error(where, f"'{record[id_key]}' không khớp position '{position}'")
    if not isinstance(record.get(list_key), list):
        report.error(where, f"'{list_key}' phải là danh sách")
        return False
    if not isinstance(record.get("notes", ""), str):
        report.error(where, "'notes' phải là chuỗi")
    return True


def check_canonical(where: str, name, taxonomy: TaxonomyInfo | None, report: Report,
                    position: str | None = None) -> bool:
    if not is_nonempty_str(name):
        report.error(where, "thiếu 'canonical'")
        return False
    if taxonomy is None:
        return True
    if name not in taxonomy:
        message = f"'{name}' không có trong skill_taxonomy.csv"
        suggestion = taxonomy.by_key.get(match_key(name))
        if suggestion:
            message += f"; ý bạn là '{suggestion}'?"
        report.error(where, message)
    else:
        check_position(where, name, taxonomy, report, position)
    return True


def check_position(where: str, name: str, taxonomy: TaxonomyInfo | None, report: Report,
                   position: str | None) -> None:
    """Cảnh báo khi tên chuẩn có trong danh mục nhưng không gắn vị trí của bản ghi.

    normalizer chỉ tra kỹ năng của đúng vị trí, nên hệ thống không bao giờ trích ra được
    nhãn này; đó có thể là thiếu sót của danh mục chứ không nhất thiết là nhãn sai.
    """
    if taxonomy is None or position not in POSITIONS or name not in taxonomy:
        return
    positions = taxonomy.positions[name]
    if positions and position not in positions:
        report.warn(where, f"'{name}' có trong danh mục nhưng chỉ gắn vị trí {', '.join(sorted(positions))}, "
                           f"không gắn '{position}'; hệ thống sẽ không trích ra được kỹ năng này")


def check_ids(name: str, seen: Counter, expected: list[str], report: Report) -> None:
    for item_id, count in seen.items():
        if count > 1:
            report.error(name, f"'{item_id}' bị trùng {count} lần")
    unknown = sorted(set(seen) - set(expected))
    missing = sorted(set(expected) - set(seen))
    if unknown:
        report.error(name, "mã ngoài tập đánh giá: " + ", ".join(unknown))
    if missing:
        report.error(name, f"thiếu {len(missing)} bản ghi: " + ", ".join(missing))


def check_skill_file(path: Path, id_key: str, expected: list[str], with_level: bool,
                     taxonomy: TaxonomyInfo | None, report: Report) -> dict[str, list[str]]:
    """Kiểm tra jd_skills hoặc cv_skills; trả về {mã: [canonical]} của bản ghi đã gán."""
    labeled: dict[str, list[str]] = {}
    seen: Counter = Counter()
    for number, record in load_jsonl(path, report):
        where = f"{path.name}:{number}"
        if not check_common(where, record, id_key, "skills", report):
            continue
        record_id = record[id_key]
        seen[record_id] += 1
        names, groups = [], Counter()
        for index, skill in enumerate(record["skills"], start=1):
            spot = f"{where} [{record_id}, kỹ năng {index}]"
            if not isinstance(skill, dict):
                report.error(spot, "mỗi kỹ năng phải là một đối tượng")
                continue
            if check_canonical(spot, skill.get("canonical"), taxonomy, report, record.get("position")):
                names.append(skill["canonical"])
            if not is_nonempty_str(skill.get("raw")):
                report.error(spot, "thiếu 'raw' (cách viết gốc trong văn bản)")
            if with_level:
                if skill.get("level") not in LEVELS:
                    report.error(spot, "'level' phải là required hoặc preferred")
                if "group" in skill:
                    if is_nonempty_str(skill["group"]):
                        groups[skill["group"]] += 1
                    else:
                        report.error(spot, "'group' phải là chuỗi khác rỗng")
        for name, count in Counter(names).items():
            if count > 1:
                report.error(where, f"[{record_id}] '{name}' xuất hiện {count} lần, chỉ ghi một lần")
        for group, count in groups.items():
            if count < 2:
                report.warn(where, f"[{record_id}] nhóm '{group}' chỉ có 1 kỹ năng")
        if names:
            labeled[record_id] = names
    check_ids(path.name, seen, expected, report)
    report.progress[path.name] = (len(labeled), len(expected))
    return labeled


def check_pairs(path: Path, jd_labeled: dict[str, list[str]], report: Report,
                taxonomy: TaxonomyInfo | None = None) -> None:
    expected_cvs = [cv_id for position in POSITIONS for cv_id in cv_ids(position)]
    expected_jds = {jd_id for position in POSITIONS for jd_id in eval_jd_ids(position)}
    pairs_per_cv: Counter = Counter()
    seen_pairs: Counter = Counter()
    done = 0
    for number, record in load_jsonl(path, report):
        where = f"{path.name}:{number}"
        cv_id, jd_id = record.get("cv_id"), record.get("jd_id")
        if cv_id not in expected_cvs:
            report.error(where, f"cv_id '{cv_id}' không hợp lệ")
            continue
        if jd_id not in expected_jds:
            report.error(where, f"jd_id '{jd_id}' không thuộc tập đánh giá")
            continue
        if cv_id.rsplit("_", 1)[0] != jd_id.rsplit("_", 1)[0]:
            report.error(where, f"{cv_id} và {jd_id} khác vị trí")
        pairs_per_cv[cv_id] += 1
        seen_pairs[(cv_id, jd_id)] += 1
        labels = record.get("labels")
        if not isinstance(labels, list):
            report.error(where, "'labels' phải là danh sách")
            continue

        complete = bool(labels)
        names = []
        for index, label in enumerate(labels, start=1):
            spot = f"{where} [{cv_id} × {jd_id}, yêu cầu {index}]"
            if not isinstance(label, dict):
                report.error(spot, "mỗi yêu cầu phải là một đối tượng")
                continue
            if is_nonempty_str(label.get("canonical")):
                names.append(label["canonical"])
                check_position(spot, label["canonical"], taxonomy, report, cv_id.rsplit("_", 1)[0])
            else:
                report.error(spot, "thiếu 'canonical'")
            evidence, quote = label.get("evidence"), label.get("quote", "")
            if evidence == "":
                complete = False
            elif evidence not in EVIDENCE:
                report.error(spot, "'evidence' phải là evidenced, partial hoặc missing")
            elif evidence == "missing" and is_nonempty_str(quote):
                report.error(spot, "nhãn missing thì 'quote' phải để trống")
            elif evidence != "missing" and not is_nonempty_str(quote):
                report.error(spot, f"nhãn {evidence} cần 'quote' trích từ CV")

        if labels and jd_id in jd_labeled and sorted(names) != sorted(jd_labeled[jd_id]):
            extra = sorted(set(names) - set(jd_labeled[jd_id]))
            lacking = sorted(set(jd_labeled[jd_id]) - set(names))
            detail = "; ".join(part for part in (
                "thừa " + ", ".join(extra) if extra else "",
                "thiếu " + ", ".join(lacking) if lacking else "",
            ) if part) or "có kỹ năng bị lặp"
            report.error(where, f"[{cv_id} × {jd_id}] danh sách yêu cầu không khớp jd_skills: {detail}")
        if complete:
            done += 1

    for pair, count in seen_pairs.items():
        if count > 1:
            report.error(path.name, f"cặp {pair[0]} × {pair[1]} bị trùng {count} lần")
    for cv_id in expected_cvs:
        if pairs_per_cv[cv_id] != JDS_PER_CV:
            report.error(path.name, f"{cv_id} có {pairs_per_cv[cv_id]} cặp, cần đúng {JDS_PER_CV}")
    report.progress[path.name] = (done, len(expected_cvs) * JDS_PER_CV)


def check_queries(path: Path, learning_urls: set[str] | None, report: Report) -> None:
    expected = [query_id for position in POSITIONS for query_id in query_ids(position)]
    seen: Counter = Counter()
    empty_relevant: defaultdict[str, list[str]] = defaultdict(list)
    done = 0
    for number, record in load_jsonl(path, report):
        where = f"{path.name}:{number}"
        if not check_common(where, record, "query_id", "relevant", report):
            continue
        query_id = record["query_id"]
        seen[query_id] += 1
        if not isinstance(record.get("query"), str):
            report.error(where, "'query' phải là chuỗi")
            continue
        if not record["query"].strip():
            continue
        done += 1
        relevant = record["relevant"]
        if not relevant:
            empty_relevant[record.get("position", "")].append(query_id)
            if not is_nonempty_str(record.get("notes")):
                report.error(where, f"[{query_id}] không có học liệu liên quan thì phải ghi lý do ở 'notes'")
        for url, count in Counter(relevant).items():
            if not is_nonempty_str(url):
                report.error(where, f"[{query_id}] URL rỗng hoặc không phải chuỗi")
            elif count > 1:
                report.error(where, f"[{query_id}] URL lặp: {url}")
            elif learning_urls is not None and url not in learning_urls:
                report.error(where, f"[{query_id}] URL không có trong data/raw/learning/: {url}")
    for position, ids in empty_relevant.items():
        if len(ids) > MAX_EMPTY_QUERIES_PER_POSITION:
            report.error(path.name, f"{position} có {len(ids)} câu không có học liệu liên quan "
                                    f"(tối đa {MAX_EMPTY_QUERIES_PER_POSITION}): " + ", ".join(ids))
    check_ids(path.name, seen, expected, report)
    report.progress[path.name] = (done, len(expected))


def check_all(gold_dir: Path = GOLD_DIR, taxonomy_path: Path = TAXONOMY_PATH,
              learning_dir: Path = LEARNING_DIR) -> Report:
    report = Report()
    taxonomy = load_taxonomy_info(taxonomy_path)
    if taxonomy is None:
        report.warn("skill_taxonomy.csv", "chưa có, bỏ qua kiểm tra tên kỹ năng chuẩn")
    learning_urls = load_learning_urls(learning_dir)
    if learning_urls is None:
        report.warn("data/raw/learning/", "chưa có học liệu, bỏ qua kiểm tra URL")

    all_jds = [jd_id for position in POSITIONS for jd_id in eval_jd_ids(position)]
    all_cvs = [cv_id for position in POSITIONS for cv_id in cv_ids(position)]
    jd_labeled = check_skill_file(gold_dir / JD_FILE, "jd_id", all_jds, True, taxonomy, report)
    check_skill_file(gold_dir / CV_FILE, "cv_id", all_cvs, False, taxonomy, report)
    check_pairs(gold_dir / PAIRS_FILE, jd_labeled, report, taxonomy)
    check_queries(gold_dir / QUERIES_FILE, learning_urls, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra định dạng bộ nhãn vàng.")
    parser.add_argument("--gold-dir", type=Path, default=GOLD_DIR)
    parser.add_argument("--strict", action="store_true", help="bản ghi chưa gán cũng tính là lỗi")
    args = parser.parse_args(argv)

    report = check_all(args.gold_dir)
    if args.strict:
        for name, (done, total) in report.progress.items():
            if done < total:
                report.error(name, f"còn {total - done}/{total} bản ghi chưa gán xong")

    print("Tiến độ gán nhãn:")
    for name, (done, total) in report.progress.items():
        print(f"  {name}: {done}/{total}")
    if report.warnings:
        print(f"\nCảnh báo ({len(report.warnings)}):")
        for line in report.warnings:
            print(f"  - {line}")
    if report.errors:
        print(f"\nLỗi ({len(report.errors)}):")
        for line in report.errors:
            print(f"  - {line}")
        return 1
    print("\nKhông có lỗi định dạng.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
