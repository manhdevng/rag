"""Test cho career_rag/rag/learning_io.py. Học liệu và danh mục là dữ liệu giả trong tmp_path."""
from __future__ import annotations

import csv

import pytest

from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.rag.learning_io import (
    REQUIRED_COLUMNS,
    LearningDataError,
    load_learning_dir,
    read_learning_csv,
)
from career_rag.rag.store import resource_document

GOOD_ROW = {
    "title": "Hướng dẫn FastAPI", "publisher": "FastAPI", "url": "https://example.org/fastapi",
    "skills": "fastapi; Python 3", "level": "beginner", "duration_hours": "4",
    "language": "en", "accessed": "2026-12-01", "summary": "Tự viết: dựng API đầu tiên.",
}


def write_csv(path, rows, columns=(*REQUIRED_COLUMNS, "summary")):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return path


@pytest.fixture
def taxonomy():
    return SkillTaxonomy.from_rows([
        {"canonical": "FastAPI", "aliases": "fast api", "position": "backend"},
        {"canonical": "Python", "aliases": "Python 3;py", "position": "backend;data_analyst"},
    ])


def test_valid_csv_reads_structured_records(tmp_path, taxonomy):
    path = write_csv(tmp_path / "backend.csv", [GOOD_ROW, {**GOOD_ROW, "url": "http://example.org/x",
                                                            "duration_hours": ""}])
    result = read_learning_csv(path, taxonomy)
    first = result.resources[0]
    assert first.position == "backend"
    assert first.skills == ("FastAPI", "Python")
    assert first.duration_hours == 4.0
    assert first.summary.startswith("Tự viết")
    assert result.resources[1].duration_hours is None
    assert result.warnings == []


def test_nine_column_file_with_summary_is_read(tmp_path):
    columns = (*REQUIRED_COLUMNS, "summary")
    assert len(columns) == 9
    path = write_csv(tmp_path / "backend.csv", [GOOD_ROW], columns=columns)
    resource = read_learning_csv(path).resources[0]
    assert resource.summary == GOOD_ROW["summary"]
    # summary có mặt thì được đưa vào văn bản nhúng.
    assert f"Tóm tắt: {GOOD_ROW['summary']}" in resource_document(resource)


def test_summary_column_is_optional(tmp_path):
    assert len(REQUIRED_COLUMNS) == 8
    path = write_csv(tmp_path / "backend.csv", [GOOD_ROW], columns=REQUIRED_COLUMNS)
    resource = read_learning_csv(path).resources[0]
    assert resource.summary == ""
    assert "Tóm tắt" not in resource_document(resource)


def test_missing_column_raises(tmp_path):
    columns = [c for c in REQUIRED_COLUMNS if c != "level"]
    path = write_csv(tmp_path / "backend.csv", [GOOD_ROW], columns=columns)
    with pytest.raises(LearningDataError, match="thiếu cột level"):
        read_learning_csv(path)


@pytest.mark.parametrize("field, value, message", [
    ("level", "expert", "level 'expert'"),
    ("url", "example.org/no-scheme", "http:// hoặc https://"),
    ("url", "ftp://example.org", "http:// hoặc https://"),
    ("accessed", "01/12/2026", "accessed"),
    ("accessed", "2026-02-30", "accessed"),
    ("duration_hours", "-1", "duration_hours"),
    ("language", "fr", "language 'fr'"),
    ("skills", " ; ", "skills"),
    ("title", "", "thiếu title"),
])
def test_invalid_row_raises(tmp_path, field, value, message):
    path = write_csv(tmp_path / "backend.csv", [{**GOOD_ROW, field: value}])
    with pytest.raises(LearningDataError, match=message):
        read_learning_csv(path)


def test_errors_are_collected_not_first_only(tmp_path):
    rows = [{**GOOD_ROW, "level": "x"}, {**GOOD_ROW, "url": "bad", "accessed": "hôm qua"}]
    with pytest.raises(LearningDataError) as info:
        read_learning_csv(write_csv(tmp_path / "backend.csv", rows))
    text = str(info.value)
    assert "backend.csv:2" in text and "backend.csv:3" in text and "accessed" in text


def test_duplicate_url_in_file_raises(tmp_path):
    path = write_csv(tmp_path / "backend.csv", [GOOD_ROW, GOOD_ROW])
    with pytest.raises(LearningDataError, match="url trùng"):
        read_learning_csv(path)


def test_unmapped_skill_is_reported_not_dropped_silently(tmp_path, taxonomy):
    path = write_csv(tmp_path / "backend.csv", [{**GOOD_ROW, "skills": "FastAPI;Kỹ năng lạ"}])
    result = read_learning_csv(path, taxonomy)
    assert result.resources[0].skills == ("FastAPI",)
    assert result.resources[0].unmapped_skills == ("Kỹ năng lạ",)
    assert any("Kỹ năng lạ" in warning for warning in result.warnings)


def test_load_dir_reads_every_position_and_requires_files(tmp_path):
    write_csv(tmp_path / "backend.csv", [GOOD_ROW])
    write_csv(tmp_path / "data_analyst.csv", [GOOD_ROW])
    positions = sorted(r.position for r in load_learning_dir(tmp_path).resources)
    assert positions == ["backend", "data_analyst"]
    with pytest.raises(FileNotFoundError):
        load_learning_dir(tmp_path / "khong_co")


# ---------------------------------------------------------------- file bổ sung (bo_sung_*.csv)

SUPPLEMENT_COLUMNS = (*REQUIRED_COLUMNS, "summary", "position")
EXTRA_ROW = {
    **GOOD_ROW, "title": "Khóa Python hư cấu", "url": "https://example.org/python-them",
    "skills": "Python", "position": "backend; data_analyst",
}


def test_supplement_row_becomes_one_resource_per_position(tmp_path, taxonomy):
    path = write_csv(tmp_path / "bo_sung_2026-12.csv", [EXTRA_ROW], SUPPLEMENT_COLUMNS)
    resources = read_learning_csv(path, taxonomy).resources
    assert [r.position for r in resources] == ["backend", "data_analyst"]
    assert all(r.url == "https://example.org/python-them" for r in resources)
    assert all(r.skills == ("Python",) for r in resources)


def test_supplement_requires_position_column(tmp_path):
    path = write_csv(tmp_path / "bo_sung_a.csv", [GOOD_ROW])  # không có cột position
    with pytest.raises(LearningDataError, match="thiếu cột position"):
        read_learning_csv(path)


def test_supplement_empty_or_unknown_position_rejected(tmp_path, taxonomy):
    rows = [{**EXTRA_ROW, "position": ""},
            {**EXTRA_ROW, "url": "https://example.org/khac", "position": "frontend"}]
    path = write_csv(tmp_path / "bo_sung_a.csv", rows, SUPPLEMENT_COLUMNS)
    with pytest.raises(LearningDataError) as info:
        read_learning_csv(path, taxonomy)
    message = str(info.value)
    assert "bo_sung_a.csv:2: thiếu position" in message
    assert "bo_sung_a.csv:3: mã vị trí không có trong danh mục: frontend" in message


def test_supplement_unknown_position_allowed_without_taxonomy(tmp_path):
    row = {**EXTRA_ROW, "position": "frontend"}
    path = write_csv(tmp_path / "bo_sung_a.csv", [row], SUPPLEMENT_COLUMNS)
    assert read_learning_csv(path).resources[0].position == "frontend"


def test_load_dir_merges_main_and_supplement_files(tmp_path, taxonomy):
    write_csv(tmp_path / "backend.csv", [GOOD_ROW])
    write_csv(tmp_path / "bo_sung_2026-12.csv", [EXTRA_ROW], SUPPLEMENT_COLUMNS)
    pairs = sorted((r.position, r.url) for r in load_learning_dir(tmp_path, taxonomy).resources)
    assert pairs == [
        ("backend", "https://example.org/fastapi"),
        ("backend", "https://example.org/python-them"),
        ("data_analyst", "https://example.org/python-them"),
    ]


def test_load_dir_rejects_same_url_same_position_across_files(tmp_path, taxonomy):
    write_csv(tmp_path / "backend.csv", [GOOD_ROW])
    duplicate = {**GOOD_ROW, "position": "backend"}
    write_csv(tmp_path / "bo_sung_a.csv", [duplicate], SUPPLEMENT_COLUMNS)
    with pytest.raises(LearningDataError, match="url đã có trong backend.csv cho vị trí backend"):
        load_learning_dir(tmp_path, taxonomy)


def test_load_dir_same_url_different_positions_is_fine(tmp_path, taxonomy):
    write_csv(tmp_path / "backend.csv", [GOOD_ROW])
    write_csv(tmp_path / "bo_sung_a.csv", [{**GOOD_ROW, "position": "data_analyst"}],
              SUPPLEMENT_COLUMNS)
    assert len(load_learning_dir(tmp_path, taxonomy).resources) == 2


def test_position_column_in_main_file_is_ignored(tmp_path):
    path = write_csv(tmp_path / "backend.csv", [{**GOOD_ROW, "position": "data_analyst"}],
                     SUPPLEMENT_COLUMNS)
    assert read_learning_csv(path).resources[0].position == "backend"
