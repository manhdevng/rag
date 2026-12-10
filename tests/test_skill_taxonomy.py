"""Test cho scripts/make_skill_candidates.py và scripts/build_skill_taxonomy.py.

Chạy offline: dữ liệu nguồn và quyết định keep trong test là dữ liệu giả lập viết tay,
không phải quyết định thật của sinh viên.
"""
from __future__ import annotations

import csv
import json

from career_rag.matching import normalizer
from evaluation import check_gold
from scripts import build_skill_taxonomy as build_mod
from scripts import make_skill_candidates as make_mod
from scripts.fetch_skill_sources import parse_onet_flags
from scripts.skill_taxonomy_common import ADDITION_COLUMNS, REVIEW_COLUMNS, TAXONOMY_COLUMNS


def review_row(position, name, keep="", **extra):
    row = {c: "" for c in REVIEW_COLUMNS}
    row.update(position=position, canonical_proposed=name, keep=keep, category="cong_cu",
               source_url=f"https://example.org/{name}")
    row.update(extra)
    return row


def run_build(review, overrides=(), additions=(), strict=False):
    return build_mod.build(list(review), list(overrides), list(additions), strict=strict)


def by_name(result):
    return {row["canonical"]: row for row in result.rows}


# ---------- build_skill_taxonomy ----------

def test_only_keep_yes_is_included_and_pending_is_warning():
    result = run_build([
        review_row("backend", "Git", "yes"),
        review_row("backend", "COBOL", "no"),
        review_row("backend", "Perl", ""),
    ])
    assert not result.errors
    assert list(by_name(result)) == ["Git"]
    assert result.pending == 1 and result.warnings


def test_strict_turns_pending_into_error():
    result = run_build([review_row("backend", "Git", "yes"), review_row("backend", "Perl")], strict=True)
    assert any("chưa duyệt" in e for e in result.errors)


def test_unknown_keep_value_is_error():
    result = run_build([review_row("backend", "Git", "maybe")])
    assert any("keep" in e for e in result.errors)


def test_same_skill_in_two_positions_becomes_one_row():
    result = run_build([
        review_row("backend", "SQL", "yes", category="ngon_ngu_lap_trinh", aliases_proposed="T-SQL"),
        review_row("data_analyst", "SQL", "Yes", category="ngon_ngu_lap_trinh",
                   source_url="https://example.org/onet"),
    ])
    assert not result.errors
    row = by_name(result)["SQL"]
    assert row["position"] == "backend;data_analyst"
    assert row["source_url"] == "https://example.org/SQL;https://example.org/onet"


def test_alias_shared_by_two_canonicals_is_error():
    result = run_build([
        review_row("backend", "PostgreSQL", "yes", aliases_proposed="Postgres"),
        review_row("backend", "MySQL", "yes", aliases_proposed="postgres"),
    ])
    assert any("alias 'postgres'" in e for e in result.errors)


def test_alias_equal_to_other_canonical_is_error():
    result = run_build([
        review_row("backend", "Excel", "yes", aliases_proposed="Google Sheets"),
        review_row("backend", "Google Sheets", "yes"),
    ])
    assert any("trùng canonical" in e for e in result.errors)


def test_case_only_duplicate_canonical_is_error():
    result = run_build([review_row("backend", "Statistics", "yes"),
                        review_row("data_analyst", "statistics", "yes")])
    assert any("hoa thường" in e for e in result.errors)


def test_missing_prerequisite_is_error_until_cleared_by_override():
    review = [review_row("backend", "PostgreSQL", "yes", prerequisites="Relational Databases"),
              review_row("backend", "Relational Databases", "no")]
    assert any("tiên quyết 'Relational Databases'" in e for e in run_build(review).errors)
    cleared = run_build(review, overrides=[{"canonical_proposed": "PostgreSQL", "prerequisites": "-"}])
    assert not cleared.errors
    assert by_name(cleared)["PostgreSQL"]["prerequisites"] == ""


def test_override_renames_merges_and_follows_prerequisites():
    review = [
        review_row("backend", "Relational Databases", "yes", category="kien_thuc"),
        review_row("backend", "PostgreSQL", "yes", prerequisites="Relational Databases"),
        review_row("data_analyst", "Microsoft Excel", "yes", aliases_proposed="MS Excel"),
        review_row("digital_mkt", "Excel", "yes"),
    ]
    overrides = [
        {"canonical_proposed": "Relational Databases", "canonical": "Cơ sở dữ liệu quan hệ"},
        {"canonical_proposed": "Microsoft Excel", "canonical": "Excel"},
    ]
    result = run_build(review, overrides)
    assert not result.errors
    rows = by_name(result)
    assert rows["PostgreSQL"]["prerequisites"] == "Cơ sở dữ liệu quan hệ"
    assert rows["Excel"]["position"] == "data_analyst;digital_mkt"
    assert rows["Excel"]["aliases"] == "MS Excel;Microsoft Excel"  # tên gốc tự thành alias
    assert "Microsoft Excel" not in rows


def test_override_for_unknown_candidate_is_error():
    result = run_build([review_row("backend", "Git", "yes")],
                       overrides=[{"canonical_proposed": "Gti", "canonical": "Git"}])
    assert any("không có trong candidates_review" in e for e in result.errors)


def test_category_conflict_and_unknown_category_are_errors():
    conflict = run_build([review_row("backend", "Tableau", "yes", category="cong_cu"),
                          review_row("data_analyst", "Tableau", "yes", category="kien_thuc")])
    assert any("nhiều category" in e for e in conflict.errors)
    unknown = run_build([review_row("backend", "Git", "yes", category="tool")])
    assert any("category 'tool'" in e for e in unknown.errors)


def test_manual_addition_requires_source_url():
    ok = run_build([], additions=[{"canonical": "FastAPI", "position": "backend", "category": "framework",
                                   "source_url": "https://fastapi.tiangolo.com/"}])
    assert not ok.errors and by_name(ok)["FastAPI"]["position"] == "backend"
    missing = run_build([], additions=[{"canonical": "FastAPI", "position": "backend", "category": "framework"}])
    assert any("thiếu source_url" in e for e in missing.errors)


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def test_main_writes_taxonomy_readable_by_check_gold(tmp_path):
    review = tmp_path / "candidates_review.csv"
    write_csv(review, REVIEW_COLUMNS, [
        review_row("backend", "SQL", "yes", category="ngon_ngu_lap_trinh"),
        review_row("data_analyst", "SQL", "yes", category="ngon_ngu_lap_trinh"),
        review_row("backend", "COBOL", "no"),
    ])
    output = tmp_path / "skill_taxonomy.csv"
    code = build_mod.main(["--review", str(review), "--overrides", str(tmp_path / "o.csv"),
                           "--additions", str(tmp_path / "a.csv"), "--output", str(output)])
    assert code == 0
    assert (tmp_path / "o.csv").read_text(encoding="utf-8").startswith("canonical_proposed,canonical")
    with output.open(encoding="utf-8", newline="") as handle:
        assert csv.DictReader(handle).fieldnames == TAXONOMY_COLUMNS
    assert check_gold.load_taxonomy(output) == {"SQL"}


def test_main_does_not_write_on_error_or_when_nothing_kept(tmp_path):
    review = tmp_path / "candidates_review.csv"
    output = tmp_path / "skill_taxonomy.csv"
    args = ["--review", str(review), "--overrides", str(tmp_path / "o.csv"),
            "--additions", str(tmp_path / "a.csv"), "--output", str(output)]
    write_csv(review, REVIEW_COLUMNS, [review_row("backend", "Git", "")])
    assert build_mod.main(args) == 0 and not output.exists()
    write_csv(review, REVIEW_COLUMNS, [review_row("backend", "Git", "có")])
    assert build_mod.main(args) == 1 and not output.exists()



# ---------- bất biến: build ghi ra được thì load_taxonomy nạp được ----------

def build_then_load(tmp_path, review, additions=()):
    """Chạy main() trên file tạm; trả về (mã thoát, đường dẫn đầu ra)."""
    review_path = tmp_path / "candidates_review.csv"
    additions_path = tmp_path / "a.csv"
    write_csv(review_path, REVIEW_COLUMNS, list(review))
    write_csv(additions_path, ADDITION_COLUMNS, list(additions))
    output = tmp_path / "skill_taxonomy.csv"
    code = build_mod.main(["--review", str(review_path), "--overrides", str(tmp_path / "o.csv"),
                           "--additions", str(additions_path), "--output", str(output)])
    return code, output


def test_aliases_differing_only_by_whitespace_or_fullwidth_are_rejected(tmp_path):
    # 'Node  JS' (hai dấu cách) và 'Ｎｏｄｅ JS' (toàn chiều rộng) cùng match_key với 'node js'.
    for other_alias in ("Node  JS", "Ｎｏｄｅ JS", "(node js)"):
        review = [review_row("backend", "Node.js", "yes", aliases_proposed="Node JS"),
                  review_row("backend", "Deno", "yes", aliases_proposed=other_alias)]
        result = run_build(review)
        assert any("dùng cho cả" in e for e in result.errors), other_alias
        code, output = build_then_load(tmp_path, review)
        assert code == 1 and not output.exists()


def test_alias_equal_to_other_canonical_by_match_key_is_rejected(tmp_path):
    review = [review_row("backend", "C#", "yes", category="ngon_ngu_lap_trinh"),
              review_row("backend", "Visual C++", "yes", aliases_proposed="C♯")]
    result = run_build(review)
    assert any("trùng canonical 'C#'" in e for e in result.errors)
    code, output = build_then_load(tmp_path, review)
    assert code == 1 and not output.exists()


def test_canonicals_differing_only_by_fullwidth_are_rejected():
    result = run_build([review_row("backend", "SQL", "yes"), review_row("data_analyst", "ＳＱＬ", "yes")])
    assert any("trùng 'SQL'" in e for e in result.errors)


def test_canonical_with_empty_match_key_is_rejected():
    result = run_build([review_row("backend", "\"()\"", "yes")])
    assert any("chỉ gồm dấu câu" in e for e in result.errors)


def test_aliases_equal_to_own_canonical_by_match_key_are_dropped():
    result = run_build([review_row("backend", "PostgreSQL", "yes",
                                   aliases_proposed="postgresql;Postgres;POSTGRES ;Ｐｏｓｔｇｒｅｓ")])
    assert not result.errors
    assert by_name(result)["PostgreSQL"]["aliases"] == "Postgres"


def test_built_taxonomy_loads_with_normalizer(tmp_path):
    review = [
        review_row("backend", "C#", "yes", category="ngon_ngu_lap_trinh", aliases_proposed="C Sharp;c♯"),
        review_row("backend", "C++", "yes", category="ngon_ngu_lap_trinh", aliases_proposed="cpp"),
        review_row("backend", "SQL", "yes", category="ngon_ngu_lap_trinh", aliases_proposed="T-SQL"),
        review_row("data_analyst", "SQL", "yes", category="ngon_ngu_lap_trinh", aliases_proposed="ＳＱＬ;(sql)"),
        review_row("backend", "Node.js", "yes", aliases_proposed="NodeJS;Node  JS"),
        review_row("backend", "COBOL", "no"),
    ]
    additions = [{"canonical": ".NET", "aliases": "dotnet", "position": "backend", "category": "framework",
                  "source_url": "https://example.org/dotnet"}]
    code, output = build_then_load(tmp_path, review, additions)
    assert code == 0 and output.exists()
    taxonomy = normalizer.load_taxonomy(output)
    assert set(taxonomy.entries) == {"C#", "C++", "SQL", "Node.js", ".NET"}
    assert taxonomy.normalize("C♯") == "C#"
    assert taxonomy.normalize("c sharp") == "C#"
    assert taxonomy.normalize("Node JS") == "Node.js"
    assert taxonomy.normalize("ｓｑｌ", position="data_analyst") == "SQL"
    assert taxonomy.normalize("C") is None
    assert check_gold.load_taxonomy(output) == set(taxonomy.entries)


# ---------- alias tự sinh ----------

def test_renamed_candidate_keeps_original_name_and_short_labels_as_aliases(tmp_path):
    review = [
        review_row("backend", "Unit Testing", "yes", category="ky_thuat", source_labels="Unit Testing"),
        review_row("data_analyst", "Data cleaning", "yes", category="ky_thuat",
                   source_labels="perform data cleansing", aliases_proposed="data cleansing"),
        review_row("data_analyst", "Looker", "yes", source_labels="Google Looker Analytics"),
        review_row("digital_mkt", "SEO", "yes", category="ky_thuat",
                   source_labels="conduct search engine optimisation"),
    ]
    overrides = [
        {"canonical_proposed": "Unit Testing", "canonical": "Unit test"},
        {"canonical_proposed": "Data cleaning", "canonical": "Làm sạch dữ liệu"},
        {"canonical_proposed": "Looker", "canonical": "Looker Studio"},
    ]
    result = run_build(review, overrides)
    assert not result.errors
    rows = by_name(result)
    assert rows["Unit test"]["aliases"] == "Unit Testing"
    # Nhãn ESCO dạng câu viết thường không thành alias; alias người nhập đứng trước.
    assert rows["Làm sạch dữ liệu"]["aliases"] == "data cleansing;Data cleaning"
    assert rows["Looker Studio"]["aliases"] == "Looker;Google Looker Analytics"
    assert rows["SEO"]["aliases"] == ""  # không đổi tên thì không tự sinh
    assert ("Unit test", "Unit Testing", build_mod.RULE_RENAMED) in result.auto_aliases

    write_csv(tmp_path / "o.csv", ["canonical_proposed", "canonical"], overrides)
    review_path = tmp_path / "r.csv"
    write_csv(review_path, REVIEW_COLUMNS, review)
    output = tmp_path / "skill_taxonomy.csv"
    assert build_mod.main(["--review", str(review_path), "--overrides", str(tmp_path / "o.csv"),
                           "--additions", str(tmp_path / "a.csv"), "--output", str(output)]) == 0
    taxonomy = normalizer.load_taxonomy(output)
    assert taxonomy.normalize("unit testing", position="backend") == "Unit test"
    assert taxonomy.normalize("Data cleaning", position="data_analyst") == "Làm sạch dữ liệu"


def test_slash_canonical_is_split_only_on_spaced_slash():
    additions = [
        {"canonical": name, "position": position, "category": "ky_thuat", "source_url": "https://example.org/x"}
        for name, position in (("Agile / Scrum", "backend"), ("CI/CD", "backend"),
                               ("A/B test / tối ưu chuyển đổi", "digital_mkt"), ("C / R", "data_analyst"))
    ]
    result = run_build([], additions=additions)
    assert not result.errors
    rows = by_name(result)
    assert rows["Agile / Scrum"]["aliases"] == "Agile;Scrum"
    assert rows["CI/CD"]["aliases"] == ""
    assert rows["A/B test / tối ưu chuyển đổi"]["aliases"] == "A/B test;tối ưu chuyển đổi"
    assert rows["C / R"]["aliases"] == ""  # phần quá ngắn thì bỏ


def test_auto_alias_conflict_is_warning_and_output_still_loads(tmp_path):
    review = [
        review_row("backend", "UNIX Shell", "yes", source_labels="UNIX Shell"),
        review_row("backend", "Linux", "yes"),
        review_row("data_analyst", "Shell", "yes", aliases_proposed="UNIX Shell"),
    ]
    overrides = [{"canonical_proposed": "UNIX Shell", "canonical": "Linux / Shell"}]
    additions = [{"canonical": "Excel / Sheets", "position": "data_analyst", "category": "cong_cu",
                  "source_url": "https://example.org/x"},
                 {"canonical": "Sheets / Docs", "position": "digital_mkt", "category": "cong_cu",
                  "source_url": "https://example.org/y"}]
    result = run_build(review, overrides, additions)
    assert not result.errors
    rows = by_name(result)
    # 'Linux' và 'Shell' là canonical khác, 'UNIX Shell' là alias người nhập của 'Shell' (vị trí khác).
    assert rows["Linux / Shell"]["aliases"] == ""
    assert rows["Excel / Sheets"]["aliases"] == "Excel"
    assert rows["Sheets / Docs"]["aliases"] == "Docs"  # 'Sheets' do hai kỹ năng cùng sinh: bỏ cả hai
    warnings = "\n".join(result.warnings)
    assert "bỏ alias tự sinh 'Linux'" in warnings and "đã thuộc về 'Linux'" in warnings
    assert "bỏ alias tự sinh 'UNIX Shell'" in warnings and "đã thuộc về 'Shell'" in warnings
    assert "nhiều kỹ năng cùng sinh ra" in warnings

    write_csv(tmp_path / "o.csv", ["canonical_proposed", "canonical"], overrides)
    review_path = tmp_path / "r.csv"
    write_csv(review_path, REVIEW_COLUMNS, review)
    write_csv(tmp_path / "a.csv", ADDITION_COLUMNS, additions)
    output = tmp_path / "skill_taxonomy.csv"
    assert build_mod.main(["--review", str(review_path), "--overrides", str(tmp_path / "o.csv"),
                           "--additions", str(tmp_path / "a.csv"), "--output", str(output)]) == 0
    taxonomy = normalizer.load_taxonomy(output)
    assert taxonomy.normalize("Excel", position="data_analyst") == "Excel / Sheets"
    assert taxonomy.normalize("Sheets") is None


# ---------- make_skill_candidates ----------

def write_fake_raw(raw_dir):
    (raw_dir / "esco").mkdir(parents=True)
    (raw_dir / "onet").mkdir()
    (raw_dir / "roadmap_sh").mkdir()
    (raw_dir / "esco" / "backend.json").write_text(json.dumps({
        "position": "backend", "accessed": "2026-12-03",
        "occupation": {"title": "software developer"},
        "skills": [{"title": "Python (computer programming)", "relation": "optional",
                    "skill_type": "knowledge", "reuse_level": "sector specific", "url": "https://esco.example/py",
                    "alt_labels": ["Python2"]}],
    }), encoding="utf-8")
    (raw_dir / "onet" / "backend.json").write_text(json.dumps({
        "position": "backend", "accessed": "2026-12-03",
        "occupation": {"url": "https://onet.example/15-1252.00"},
        "technology_flags": {"PostgreSQL": ["Hot Technology"]},
        "tables": {
            "technology": {"rows": [{"Category": "DBMS", "Example": "PostgreSQL"},
                                    {"Category": "Misc", "Example": "PuTTY"}]},
            "essential_skills": {"rows": [{"Importance": "72", "Essential Skill": "Critical Thinking"},
                                         {"Importance": "28", "Essential Skill": "Science"}]},
            "knowledge": {"rows": []},
        },
    }), encoding="utf-8")
    (raw_dir / "roadmap_sh" / "backend.json").write_text(json.dumps({
        "position": "backend", "accessed": "2026-12-03", "page_url": "https://roadmap.sh/backend",
        "nodes": [
            {"id": "t1", "type": "topic", "label": "Relational Databases", "x": 0, "y": 1},
            {"id": "s1", "type": "subtopic", "label": "PostgreSQL", "x": 0, "y": 2},
            {"id": "s2", "type": "subtopic", "label": "Python", "x": 0, "y": 3},
            {"id": "s3", "type": "subtopic", "label": "What is HTTP?", "x": 0, "y": 4},
        ],
        "edges": [{"source": "t1", "target": "s1"}],
    }), encoding="utf-8")


def test_candidates_merge_sources_and_leave_keep_empty(tmp_path):
    raw_dir = tmp_path / "raw"
    write_fake_raw(raw_dir)
    review = tmp_path / "candidates_review.csv"
    assert make_mod.main(raw_dir, review) == 0
    with review.open(encoding="utf-8", newline="") as handle:
        rows = {r["canonical_proposed"]: r for r in csv.DictReader(handle)}
    assert set(rows) == {"Python", "PostgreSQL", "Relational Databases", "Critical Thinking"}
    assert rows["Python"]["source"] == "ESCO;roadmap.sh"
    assert rows["Python"]["source_labels"] == "Python (computer programming);Python"
    assert rows["PostgreSQL"]["source"] == "O*NET;roadmap.sh"
    assert rows["PostgreSQL"]["prerequisites"] == "Relational Databases"
    assert rows["PostgreSQL"]["aliases_proposed"] == "Postgres;psql"
    assert rows["Critical Thinking"]["category"] == "ky_nang_mem"
    assert all(r["keep"] == "" for r in rows.values())


def test_regenerating_candidates_keeps_student_decisions(tmp_path):
    raw_dir = tmp_path / "raw"
    write_fake_raw(raw_dir)
    review = tmp_path / "candidates_review.csv"
    make_mod.main(raw_dir, review)
    with review.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        if row["canonical_proposed"] == "Python":
            row.update(keep="yes", note="ghi chú của sinh viên")
    rows.append(review_row("backend", "Bỏ khỏi nguồn", "no", note="đã quyết định"))
    write_csv(review, REVIEW_COLUMNS, rows)

    make_mod.main(raw_dir, review)
    with review.open(encoding="utf-8", newline="") as handle:
        after = {r["canonical_proposed"]: r for r in csv.DictReader(handle)}
    assert after["Python"]["keep"] == "yes" and after["Python"]["note"] == "ghi chú của sinh viên"
    assert after["Bỏ khỏi nguồn"]["keep"] == "no"


# ---------- fetch_skill_sources (phần phân tích HTML, không gọi mạng) ----------

def test_parse_onet_flags_reads_hot_and_in_demand():
    html = (
        '<a href="/search/tech/example?e=Git&amp;j=15-1252.00" class="x" title="In-Demand Hot Technology">'
        '<a href="/search/tech/example?e=Microsoft%20Excel&amp;j=15-1252.00" title="Hot Technology">'
        '<a href="/search/tech/example?e=Other&amp;j=99-9999.00" title="Hot Technology">'
    )
    assert parse_onet_flags(html, "15-1252.00") == {
        "Git": ["In-Demand Hot Technology"],
        "Microsoft Excel": ["Hot Technology"],
    }
