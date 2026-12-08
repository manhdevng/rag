"""Test cho related_skills.py — đọc bảng kỹ năng gần, không cần mạng."""
from __future__ import annotations

import pytest

from career_rag import config
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.matching.related_skills import load_related_skills, read_related_pairs

HEADER = "skill_a,skill_b,note\n"


def _taxonomy() -> SkillTaxonomy:
    return SkillTaxonomy.from_rows([
        {"canonical": "PostgreSQL", "aliases": "Postgres", "position": "backend", "category": "database"},
        {"canonical": "MySQL", "aliases": "", "position": "backend", "category": "database"},
        {"canonical": "Python", "aliases": "", "position": "backend", "category": "language"},
    ])


def _write(tmp_path, body: str):
    path = tmp_path / "related_skills.csv"
    path.write_text(HEADER + body, encoding="utf-8")
    return path


def test_header_only_file_gives_empty_table(tmp_path):
    assert load_related_skills(_write(tmp_path, ""), _taxonomy()) == {}


def test_missing_file_gives_empty_table(tmp_path):
    assert load_related_skills(tmp_path / "khong_co.csv") == {}


def test_committed_file_has_header_only():
    # File thật do sinh viên điền; lúc tạo chỉ có tiêu đề.
    assert config.RELATED_SKILLS_PATH.read_text(encoding="utf-8").splitlines()[0] == HEADER.strip()
    assert isinstance(load_related_skills(), dict)


def test_valid_pair_is_symmetric_and_case_insensitive(tmp_path):
    path = _write(tmp_path, "postgresql, MySQL ,cùng là CSDL quan hệ\n\n")
    assert read_related_pairs(path, _taxonomy()) == [("PostgreSQL", "MySQL")]
    table = load_related_skills(path, _taxonomy())
    assert table == {"PostgreSQL": frozenset({"MySQL"}), "MySQL": frozenset({"PostgreSQL"})}


def test_unknown_canonical_or_alias_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="không có trong danh mục"):
        load_related_skills(_write(tmp_path, "PostgreSQL,MariaDB,\n"), _taxonomy())
    with pytest.raises(ValueError, match="hãy ghi tên chuẩn 'PostgreSQL'"):
        load_related_skills(_write(tmp_path, "Postgres,MySQL,\n"), _taxonomy())


def test_incomplete_row_and_category_mismatch_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="dòng 2"):
        load_related_skills(_write(tmp_path, "PostgreSQL,,\n"))
    with pytest.raises(ValueError, match="category"):
        load_related_skills(_write(tmp_path, "MySQL,Python,\n"), _taxonomy())


def test_without_taxonomy_names_are_kept(tmp_path):
    assert load_related_skills(_write(tmp_path, "A,B,\n")) == {"A": frozenset({"B"}), "B": frozenset({"A"})}
