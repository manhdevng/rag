"""Test cho career_rag/rag/kb_gaps.py và scripts/show_kb_gaps.py (không mạng, không mô hình)."""
from __future__ import annotations

import datetime as dt

from career_rag import config
from career_rag.generation.learning_path import LearningPath, LearningStep
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.rag import kb_gaps
from scripts import show_kb_gaps

TAXONOMY = SkillTaxonomy.from_rows([
    {"canonical": "Python", "aliases": "", "position": "backend", "prerequisites": ""},
    {"canonical": "Redis", "aliases": "", "position": "backend", "prerequisites": ""},
])
KB_SOURCE = {"title": "Tài liệu Python hư cấu", "publisher": "NXB Hư Cấu", "url": "https://example.com/py"}
WEB_A = {"title": "Bài viết Lakehouse A", "publisher": "example.org", "url": "https://example.org/a"}
WEB_B = {"title": "Bài viết Lakehouse B", "publisher": "example.net", "url": "https://example.net/b"}


def step(skill, sources=(), web_sources=()):
    return LearningStep(
        order=1, skill=skill, level="required", evidence="missing", reason="", actions=(),
        estimated_weeks=None, resource_ids=(), sources=tuple(sources), web_sources=tuple(web_sources),
    )


def path_of(*steps, use_rag=True, position="backend"):
    return LearningPath(position=position, use_rag=use_rag, steps=tuple(steps))


def test_records_only_steps_without_kb_sources():
    path = path_of(step("Python", sources=[KB_SOURCE]), step("Redis"), step("Data Lakehouse"))
    recorded = kb_gaps.record_learning_gaps(path, TAXONOMY, today=dt.date(2026, 12, 13))
    assert recorded == ["Redis", "Data Lakehouse"]
    rows = {row["skill"]: row for row in kb_gaps.read_gaps()}
    assert set(rows) == {"Redis", "Data Lakehouse"}
    assert rows["Redis"]["in_taxonomy"] == "yes"
    assert rows["Data Lakehouse"]["in_taxonomy"] == "no"
    assert rows["Redis"]["times_seen"] == "1"
    assert rows["Redis"]["first_seen"] == "2026-12-13"


def test_no_rag_path_is_not_recorded():
    assert kb_gaps.record_learning_gaps(path_of(step("Redis"), use_rag=False), TAXONOMY) == []
    assert not config.KB_GAPS_PATH.exists()


def test_merges_counts_dates_and_web_candidates():
    first = path_of(step("data lakehouse", web_sources=[WEB_A]), position="Kỹ sư dữ liệu")
    second = path_of(step("Data Lakehouse", web_sources=[WEB_A, WEB_B]), position="kỹ sư dữ liệu")
    kb_gaps.record_learning_gaps(first, TAXONOMY, custom_position=True, today=dt.date(2026, 12, 1))
    kb_gaps.record_learning_gaps(second, TAXONOMY, custom_position=True, today=dt.date(2026, 12, 13))
    rows = kb_gaps.read_gaps()
    assert len(rows) == 1  # cùng kỹ năng và vị trí, khác hoa thường
    row = rows[0]
    assert row["times_seen"] == "2"
    assert row["first_seen"] == "2026-12-01" and row["last_seen"] == "2026-12-13"
    assert row["custom_position"] == "yes"
    candidates = row["web_candidates"].split(kb_gaps.CANDIDATE_SEP)
    assert candidates == [
        f"Bài viết Lakehouse A{kb_gaps.FIELD_SEP}https://example.org/a",
        f"Bài viết Lakehouse B{kb_gaps.FIELD_SEP}https://example.net/b",
    ]


def test_web_candidates_capped(monkeypatch):
    monkeypatch.setattr(config, "KB_GAPS_MAX_WEB_CANDIDATES", 1)
    kb_gaps.record_learning_gaps(path_of(step("Kafka", web_sources=[WEB_A, WEB_B])), TAXONOMY)
    assert kb_gaps.read_gaps()[0]["web_candidates"].count("https://") == 1


def test_same_skill_different_positions_kept_apart():
    kb_gaps.record_learning_gaps(path_of(step("Kafka"), position="backend"), TAXONOMY)
    kb_gaps.record_learning_gaps(path_of(step("Kafka"), position="data_analyst"), TAXONOMY)
    assert len(kb_gaps.read_gaps()) == 2


def test_write_failure_never_raises(monkeypatch, tmp_path):
    blocker = tmp_path / "la_file"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(config, "KB_GAPS_PATH", blocker / "kb_gaps.csv")  # cha là file → lỗi
    assert kb_gaps.record_learning_gaps(path_of(step("Redis")), TAXONOMY) == []


def test_show_script_lists_sorted(capsys):
    kb_gaps.record_learning_gaps(path_of(step("Redis")), TAXONOMY)
    kb_gaps.record_learning_gaps(path_of(step("Kafka", web_sources=[WEB_A])), TAXONOMY)
    kb_gaps.record_learning_gaps(path_of(step("Kafka")), TAXONOMY)
    assert show_kb_gaps.main([]) == 0
    out = capsys.readouterr().out
    assert out.index("Kafka") < out.index("Redis")  # gặp 2 lần đứng trước
    assert "gợi ý web (chưa duyệt): Bài viết Lakehouse A" in out
    assert "ngoài danh mục kỹ năng" in out  # Kafka không có trong TAXONOMY test


def test_show_script_empty(capsys):
    assert show_kb_gaps.main([]) == 0
    assert "Chưa có kỹ năng nào" in capsys.readouterr().out
