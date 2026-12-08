"""Test cho career_rag/matching/normalizer.py.

Chạy offline, không cần khóa API. Danh mục dùng trong test là taxonomy mẫu viết tay
trong tmp_path, không phải data/processed/skill_taxonomy.csv thật.
"""
from __future__ import annotations

import csv

import pytest

from career_rag import config
from career_rag.matching.normalizer import (
    MappedSkill,
    TaxonomyError,
    load_taxonomy,
    match_key,
)
from career_rag.matching.taxonomy_io import TAXONOMY_COLUMNS

SAMPLE_ROWS = [
    ("C", "", "backend", "ngon_ngu_lap_trinh"),
    ("C#", "C Sharp;CSharp", "backend", "ngon_ngu_lap_trinh"),
    ("C++", "CPP", "backend", "ngon_ngu_lap_trinh"),
    (".NET", "dotnet;.NET Core", "backend", "framework"),
    ("Node.js", "NodeJS;Node JS", "backend", "framework"),
    ("Python", "py;Python 3", "backend;data_analyst", "ngon_ngu_lap_trinh"),
    ("SQL", "", "backend;data_analyst", "ngon_ngu_lap_trinh"),
    ("Power BI", "PowerBI;Microsoft Power BI", "data_analyst", "cong_cu"),
    ("SEO", "Search Engine Optimization", "digital_mkt", "ky_thuat"),
]


def write_taxonomy(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=TAXONOMY_COLUMNS)
        writer.writeheader()
        for canonical, aliases, position, category in rows:
            writer.writerow({
                "canonical": canonical, "aliases": aliases, "position": position,
                "category": category, "prerequisites": "",
                "source_url": f"https://example.org/{canonical}",
            })
    return path


@pytest.fixture
def taxonomy(tmp_path):
    return load_taxonomy(write_taxonomy(tmp_path / "skill_taxonomy.csv", SAMPLE_ROWS))


def test_default_path_comes_from_config():
    assert config.SKILL_TAXONOMY_PATH == config.PROCESSED_DIR / "skill_taxonomy.csv"


def test_canonical_itself_matches(taxonomy):
    assert taxonomy.normalize("Python") == "Python"
    assert taxonomy.normalize("Node.js") == "Node.js"


def test_alias_ignores_case(taxonomy):
    assert taxonomy.normalize("POWERBI") == "Power BI"
    assert taxonomy.normalize("nodejs") == "Node.js"
    assert taxonomy.normalize("python") == "Python"


def test_extra_whitespace_and_unicode(taxonomy):
    assert taxonomy.normalize("  microsoft   power\tbi ") == "Power BI"
    assert taxonomy.normalize("Ｃ＃") == "C#"  # ký tự toàn chiều rộng, NFKC
    assert taxonomy.normalize("C♯") == "C#"
    assert taxonomy.normalize('"SQL",') == "SQL"
    assert taxonomy.normalize("(SQL)") == "SQL"


def test_c_sharp_and_c_are_distinct(taxonomy):
    assert taxonomy.normalize("C") == "C"
    assert taxonomy.normalize("c#") == "C#"
    assert taxonomy.normalize("C #") is None  # không đoán: muốn khớp thì thêm alias
    assert match_key("C#") != match_key("C")


def test_c_plus_plus(taxonomy):
    assert taxonomy.normalize("c++") == "C++"
    assert taxonomy.normalize("cpp") == "C++"
    assert taxonomy.normalize("C+") is None


def test_dot_net_keeps_leading_dot(taxonomy):
    assert taxonomy.normalize(".net") == ".NET"
    assert taxonomy.normalize(".NET core") == ".NET"
    assert taxonomy.normalize("NET") is None


def test_unknown_skill_returns_none(taxonomy):
    assert taxonomy.normalize("Kubernetes") is None
    assert taxonomy.normalize("") is None
    assert taxonomy.normalize("   ") is None


def test_normalize_many_splits_mapped_and_unmapped(taxonomy):
    mapped, unmapped = taxonomy.normalize_many(["NodeJS", "Rust", "c#", "Python 3", "Rust"])
    assert mapped == [
        MappedSkill("NodeJS", "Node.js"),
        MappedSkill("c#", "C#"),
        MappedSkill("Python 3", "Python"),
    ]
    assert unmapped == ["Rust", "Rust"]


def test_position_restricts_results(taxonomy):
    assert taxonomy.normalize("PowerBI", position="data_analyst") == "Power BI"
    assert taxonomy.normalize("PowerBI", position="backend") is None
    assert taxonomy.normalize("py", position="backend") == "Python"  # thuộc hai vị trí
    mapped, unmapped = taxonomy.normalize_many(["SEO", "SQL"], position="digital_mkt")
    assert mapped == [MappedSkill("SEO", "SEO")]
    assert unmapped == ["SQL"]


def test_unknown_position_raises(taxonomy):
    with pytest.raises(ValueError, match="data_analist"):
        taxonomy.normalize("SQL", position="data_analist")


def test_alias_shared_by_two_canonicals_raises(tmp_path):
    path = write_taxonomy(tmp_path / "t.csv", [
        ("JavaScript", "JS", "backend", "ngon_ngu_lap_trinh"),
        ("JSON", "js", "backend", "kien_thuc"),
    ])
    with pytest.raises(TaxonomyError, match="alias 'js' của 'JSON' đã thuộc về 'JavaScript'"):
        load_taxonomy(path)


def test_alias_equal_to_other_canonical_raises_regardless_of_order(tmp_path):
    path = write_taxonomy(tmp_path / "t.csv", [
        ("C#", "c", "backend", "ngon_ngu_lap_trinh"),
        ("C", "", "backend", "ngon_ngu_lap_trinh"),
    ])
    with pytest.raises(TaxonomyError, match="alias 'c' của 'C#' đã thuộc về 'C'"):
        load_taxonomy(path)


def test_canonicals_differing_only_by_case_raise(tmp_path):
    path = write_taxonomy(tmp_path / "t.csv", [
        ("Python", "", "backend", "ngon_ngu_lap_trinh"),
        ("python", "", "data_analyst", "ngon_ngu_lap_trinh"),
    ])
    with pytest.raises(TaxonomyError, match="trùng khóa"):
        load_taxonomy(path)


def test_alias_repeating_own_canonical_is_fine(tmp_path):
    path = write_taxonomy(tmp_path / "t.csv", [("Git", "git;GIT", "backend", "cong_cu")])
    assert load_taxonomy(path).normalize("git") == "Git"


def test_missing_position_or_column_raises(tmp_path):
    path = write_taxonomy(tmp_path / "t.csv", [("Git", "", "", "cong_cu")])
    with pytest.raises(TaxonomyError, match="thiếu position"):
        load_taxonomy(path)
    bad = tmp_path / "bad.csv"
    bad.write_text("canonical,aliases\nGit,\n", encoding="utf-8")
    with pytest.raises(TaxonomyError, match="thiếu cột position"):
        load_taxonomy(bad)


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_taxonomy(tmp_path / "khong_co.csv")
