"""Test cho career_rag/ui/service.py: đường lui sang bộ luật, JD mẫu, chuẩn bị bước sinh.

Không mạng, không khóa API thật: mô hình bị thay bằng hàm báo lỗi, JD trích bằng hàm giả.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from career_rag import config, errors, llm
from career_rag.extraction.skill_extractor import JDSkillItem
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.ui import display, service
from evaluation.gold_schema import EVAL_JD_NUMBERS

TAXONOMY = SkillTaxonomy.from_rows([
    {"canonical": "Python", "aliases": "", "position": "backend", "prerequisites": ""},
    {"canonical": "FastAPI", "aliases": "", "position": "backend", "prerequisites": "Python"},
    {"canonical": "Docker", "aliases": "", "position": "backend", "prerequisites": ""},
])
CV_TEXT = "SKILLS\nPython, Docker\nPROJECTS\n- Built REST API with FastAPI serving 2000 users"
JD = "Yêu cầu:\n- Thành thạo Python, FastAPI\n- Biết Docker"


class FakeExtractor:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self, lines):
        self.calls += 1
        return [
            JDSkillItem(name=name, line=line.number, level="required", kind="tool")
            for line in lines for name in ("Python", "FastAPI", "Docker") if name in line.text
        ]


@pytest.fixture(autouse=True)
def model_unavailable(monkeypatch):
    """Mọi lần gọi mô hình thật đều lỗi, giống khi hết hạn mức."""
    def fail(*args, **kwargs):
        raise RuntimeError("429 quota exceeded")

    monkeypatch.setattr(llm, "get_chat_model", fail)
    monkeypatch.setattr(llm, "get_embedding_model", fail)
    monkeypatch.setattr(config, "LLM_PROVIDER", "google")


@pytest.fixture
def with_key(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "khoa-gia")


@pytest.fixture
def no_key(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")


def test_llm_failure_falls_back_to_rules_without_new_jd_call(with_key):
    extractor = FakeExtractor()
    outcome = service.run_analysis(
        CV_TEXT, JD, "backend", TAXONOMY, related_skills={}, skill_extractor=extractor
    )
    assert outcome.requested_classifier == "llm"
    assert outcome.classifier == "rule"
    assert "RuntimeError" in outcome.fallback_reason
    assert "429" not in outcome.fallback_reason  # không lộ nội dung lỗi
    assert extractor.calls == 1
    labels = {e.canonical: e.evidence for e in outcome.result.evidences}
    assert labels["FastAPI"] == "evidenced"


def test_missing_key_uses_rules_when_jd_extractor_given(no_key):
    outcome = service.run_analysis(
        CV_TEXT, JD, "backend", TAXONOMY, related_skills={}, skill_extractor=FakeExtractor()
    )
    assert outcome.classifier == "rule"
    assert outcome.fallback_reason == display.NO_KEY_FALLBACK_NOTE


def test_missing_key_extracts_jd_by_rules(no_key, monkeypatch):
    from career_rag.extraction import skill_extractor

    def must_not_run(lines):
        raise AssertionError("không được gọi trích JD bằng mô hình khi thiếu khóa")

    monkeypatch.setattr(skill_extractor, "extract_jd_skills", must_not_run)
    outcome = service.run_analysis(CV_TEXT, JD, "backend", TAXONOMY, related_skills={})
    assert outcome.jd_extraction == "rules"
    assert outcome.classifier == "rule"
    assert outcome.fallback_reason == display.JD_RULES_NO_KEY_NOTE
    assert [r.canonical for r in outcome.result.jd.requirements] == ["Python", "FastAPI", "Docker"]
    labels = {e.canonical: e.evidence for e in outcome.result.evidences}
    assert labels["FastAPI"] == "evidenced"


def test_jd_extraction_error_falls_back_to_rules(with_key):
    calls = []

    def broken(lines):
        calls.append(1)
        raise RuntimeError("429 quota exceeded")

    outcome = service.run_analysis(
        CV_TEXT, JD, "backend", TAXONOMY, related_skills={}, skill_extractor=broken
    )
    assert len(calls) == 1  # lời gọi mô hình hỏng không bị thử lại
    assert outcome.jd_extraction == "rules"
    assert outcome.classifier == "rule"
    assert "RuntimeError" in outcome.fallback_reason
    assert "429" not in outcome.fallback_reason  # không lộ nội dung lỗi
    assert display.JD_RULES_LIMIT_NOTE in outcome.fallback_reason
    assert [r.canonical for r in outcome.result.jd.requirements] == ["Python", "FastAPI", "Docker"]


def test_llm_jd_extraction_is_reported(with_key):
    outcome = service.run_analysis(
        CV_TEXT, JD, "backend", TAXONOMY, related_skills={}, skill_extractor=FakeExtractor()
    )
    assert outcome.jd_extraction == "llm"


def test_default_extractor_goes_through_skill_extractor(with_key, monkeypatch):
    from career_rag.extraction import skill_extractor

    fake = FakeExtractor()
    monkeypatch.setattr(skill_extractor, "extract_jd_skills", fake)
    outcome = service.run_analysis(CV_TEXT, JD, "backend", TAXONOMY, related_skills={})
    assert fake.calls == 1 and outcome.classifier == "rule"


def test_user_errors_are_not_swallowed(with_key):
    with pytest.raises(errors.EmptyCVError):
        service.run_analysis("   ", JD, "backend", TAXONOMY, related_skills={}, skill_extractor=FakeExtractor())
    with pytest.raises(ValueError):
        service.run_analysis(CV_TEXT, JD, "backend", TAXONOMY, classifier="khac")


def test_taxonomy_not_ready_message_hides_path(tmp_path):
    missing = tmp_path / "khong_co.csv"
    with pytest.raises(errors.TaxonomyNotReadyError) as info:
        service.load_app_taxonomy(missing)
    assert str(tmp_path) not in errors.to_user_message(info.value)
    assert "build_skill_taxonomy" in str(info.value)


def test_prerequisites_from_taxonomy():
    assert service.prerequisites_from_taxonomy(TAXONOMY) == {"FastAPI": ("Python",)}


class FakeCollection:
    def __init__(self, count: int) -> None:
        self._count = count

    def count(self) -> int:
        return self._count


def test_prepare_generation_checks_in_order(no_key, monkeypatch):
    opened: list[int] = []

    def get_collection():
        opened.append(1)
        return FakeCollection(3)

    with pytest.raises(errors.MissingAPIKeyError):
        service.prepare_generation(True, get_collection)
    assert opened == []  # thiếu khóa thì không mở kho

    monkeypatch.setattr(config, "GOOGLE_API_KEY", "khoa-gia")
    assert service.prepare_generation(False, get_collection) is None
    collection = service.prepare_generation(True, get_collection)
    assert collection.count() == 3

    def empty():
        return FakeCollection(0)

    resources, note = service.optional_resources(empty)
    assert resources is None and "ingest_learning" in note


def _write_jd(directory: Path, name: str, title: str, body: str) -> None:
    (directory / name).write_text(
        f"position: backend\ntitle: {title}\ncompany: X\n---\n{body}\n", encoding="utf-8"
    )


def test_sample_jds_only_from_dev_set_and_eval_files_never_opened(tmp_path, monkeypatch):
    _write_jd(tmp_path, "backend_01.txt", "JD đánh giá", "KHÔNG ĐƯỢC ĐỌC")
    _write_jd(tmp_path, "backend_10.txt", "JD đánh giá", "KHÔNG ĐƯỢC ĐỌC")
    _write_jd(tmp_path, "backend_11.txt", "Junior Python", "Yêu cầu:\n- Python")
    _write_jd(tmp_path, "backend_12.txt", "Fresher Backend", "Yêu cầu:\n- Docker")
    _write_jd(tmp_path, "data_analyst_11.txt", "DA", "SQL")
    _write_jd(tmp_path, "backend_21.txt", "Ngoài tập", "x")

    opened: list[str] = []
    original = Path.read_text

    def spy(self, *args, **kwargs):
        opened.append(self.name)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", spy)
    samples = service.list_sample_jds("backend", tmp_path)
    assert [sample.number for sample in samples] == [11, 12]
    assert samples[0].label == "Junior Python (backend_11)"
    assert service.read_sample_jd(samples[0]) == "Yêu cầu:\n- Python"
    assert not {"backend_01.txt", "backend_10.txt", "backend_21.txt"} & set(opened)

    with pytest.raises(ValueError):
        service.read_sample_jd(service.SampleJD(tmp_path / "backend_01.txt", 1, "x"))


def test_sample_jds_empty_when_directory_empty_or_missing(tmp_path):
    assert service.list_sample_jds("backend", tmp_path) == []
    assert service.list_sample_jds("backend", tmp_path / "chua_co") == []


def test_dev_jd_numbers_never_overlap_eval_set():
    assert not set(config.DEV_JD_NUMBERS) & set(EVAL_JD_NUMBERS)
