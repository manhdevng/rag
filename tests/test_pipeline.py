"""Test cho pipeline.py và errors.py — PDF giả tạo bằng fitz trong bộ nhớ, không mạng, không khóa API."""
from __future__ import annotations

import fitz
import pytest

from career_rag import config, errors, llm, pipeline
from career_rag.extraction.skill_extractor import JDSkillItem
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.matching.schema import SkillEvidence
from career_rag.rag.store import KnowledgeBaseError

TAXONOMY = SkillTaxonomy.from_rows([
    {"canonical": "Python", "aliases": "", "position": "backend", "category": "language"},
    {"canonical": "FastAPI", "aliases": "", "position": "backend", "category": "framework"},
    {"canonical": "Docker", "aliases": "", "position": "backend", "category": "devops"},
    {"canonical": "Kubernetes", "aliases": "K8s", "position": "backend", "category": "devops"},
])

CV_LINES = [
    "Nguyen Van Gia",
    "Email: gia@example.com",
    "SKILLS",
    "Python, Docker, Git",
    "PROJECTS",
    "Booking system",
    "- Built REST API with FastAPI serving 2000 users",
]

JD = """Yêu cầu:
- Thành thạo Python, FastAPI
- Biết Kubernetes là lợi thế
Ưu tiên:
- Docker, Terraform
"""


def fake_extractor(lines) -> list[JDSkillItem]:
    names = ("Python", "FastAPI", "Kubernetes", "Docker", "Terraform")
    return [
        JDSkillItem(name=name, line=line.number, level="required", kind="tool")
        for line in lines for name in names if name in line.text
    ]


def make_pdf(pages: list[list[str]]) -> bytes:
    document = fitz.open()
    for lines in pages:
        page = document.new_page()
        for number, line in enumerate(lines):
            page.insert_text((72, 72 + 16 * number), line, fontsize=11)
    data = document.tobytes()
    document.close()
    return data


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("test không được gọi mô hình")

    monkeypatch.setattr(llm, "get_chat_model", fail)
    monkeypatch.setattr(llm, "get_embedding_model", fail)


@pytest.fixture
def no_api_key(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "google")
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")


def test_analyze_pdf_bytes_with_rules(no_api_key):
    result = pipeline.analyze(
        make_pdf([CV_LINES]), JD, "backend", classifier="rules", taxonomy=TAXONOMY,
        related_skills={}, skill_extractor=fake_extractor,
    )
    assert "FastAPI" in result.cv_text and result.cv.n_pages == 1
    assert result.classifier == "rule"
    labels = {e.canonical: e.evidence for e in result.evidences}
    assert labels == {"Python": "partial", "FastAPI": "evidenced",
                      "Kubernetes": "missing", "Docker": "partial"}
    levels = {r.canonical: r.level for r in result.jd.requirements}
    assert levels["Kubernetes"] == "preferred" and levels["Python"] == "required"
    assert [u.raw for u in result.jd.unmapped] == ["Terraform"]
    # (2*0.5 + 2*1 + 1*0 + 1*0.5) / (2+2+1+1)
    assert result.gap_report.fit_score == pytest.approx(3.5 / 6)
    assert any("Terraform" in w for w in result.warnings)


def test_analyze_accepts_text_and_custom_classifier(no_api_key):
    class FakeClassifier:
        name = "fake"

        def __init__(self):
            self.seen = None

        def classify(self, cv_text, requirements):
            self.seen = cv_text
            return [SkillEvidence(r.canonical, "missing") for r in requirements]

    fake = FakeClassifier()
    result = pipeline.analyze("  Python developer  ", JD, "backend", classifier=fake,
                              taxonomy=TAXONOMY, related_skills={}, skill_extractor=fake_extractor)
    assert fake.seen == "Python developer"
    assert result.gap_report.fit_score == 0
    assert result.cv.n_pages == 0


def test_llm_classifier_without_key_fails_before_any_work(no_api_key):
    called = []

    def extractor(lines):
        called.append(lines)
        return []

    with pytest.raises(errors.MissingAPIKeyError, match="GOOGLE_API_KEY"):
        pipeline.analyze(make_pdf([CV_LINES]), JD, "backend", classifier="llm",
                         taxonomy=TAXONOMY, related_skills={}, skill_extractor=extractor)
    with pytest.raises(errors.MissingAPIKeyError):  # bộ trích mặc định cũng cần mô hình
        pipeline.analyze(make_pdf([CV_LINES]), JD, "backend", classifier="rules",
                         taxonomy=TAXONOMY, related_skills={})
    assert called == []


def test_scanned_pdf_is_rejected_with_friendly_message():
    with pytest.raises(errors.PDFNoTextError, match="ảnh hoặc bản scan"):
        pipeline.read_cv(make_pdf([[]]))


def test_low_text_page_only_warns():
    cv = pipeline.read_cv(make_pdf([CV_LINES, []]))
    assert cv.n_pages == 2
    assert cv.warnings and "Trang 2" in cv.warnings[0]


def test_invalid_and_empty_cv():
    with pytest.raises(errors.InvalidPDFError):
        pipeline.read_cv(b"day khong phai pdf")
    with pytest.raises(errors.EmptyCVError):
        pipeline.read_cv(b"")
    with pytest.raises(errors.EmptyCVError):
        pipeline.read_cv("   ")


def test_input_errors(no_api_key):
    kwargs = dict(classifier="rules", taxonomy=TAXONOMY, related_skills={},
                  skill_extractor=fake_extractor)
    with pytest.raises(errors.EmptyJDError):
        pipeline.analyze(make_pdf([CV_LINES]), "  ", "backend", **kwargs)
    with pytest.raises(errors.UnsupportedPositionError, match="Vị trí 'tester'"):
        pipeline.analyze(make_pdf([CV_LINES]), JD, "tester", **kwargs)
    with pytest.raises(ValueError):
        pipeline.analyze(make_pdf([CV_LINES]), JD, "backend", classifier="abc",
                         taxonomy=TAXONOMY, related_skills={}, skill_extractor=fake_extractor)


class FakeCollection:
    def __init__(self, count: int):
        self._count = count

    def count(self) -> int:
        return self._count


def test_generation_readiness(no_api_key, monkeypatch):
    with pytest.raises(errors.MissingAPIKeyError):
        pipeline.ensure_generation_ready(use_rag=False)

    monkeypatch.setattr(config, "GOOGLE_API_KEY", "khoa-gia")
    pipeline.ensure_generation_ready(use_rag=False)
    pipeline.ensure_generation_ready(use_rag=True, collection=FakeCollection(3))
    with pytest.raises(errors.KnowledgeBaseNotReadyError, match="ingest_learning"):
        pipeline.ensure_generation_ready(use_rag=True, collection=FakeCollection(0))

    class Broken:
        def count(self):
            raise KnowledgeBaseError("Chưa có kho học liệu")

    with pytest.raises(errors.KnowledgeBaseNotReadyError, match="ingest_learning") as info:
        errors.check_knowledge_base(Broken())
    # Chi tiết cho người phát triển nằm ở ngoại lệ gốc, không ở thông báo hiển thị.
    assert "Chưa có kho" in str(info.value.__cause__)
    assert "Chưa có kho" not in str(info.value)


def test_to_user_message_does_not_leak_details():
    assert errors.to_user_message(errors.EmptyJDError("JD trống")) == "JD trống"
    assert "ingest_learning" in errors.to_user_message(KnowledgeBaseError("x"))
    message = errors.to_user_message(RuntimeError("sk-bimat-123"))
    assert "sk-bimat-123" not in message and "RuntimeError" in message


def test_knowledge_base_errors_do_not_show_server_paths():
    secret_path = str(config.CHROMA_DIR)
    detail = KnowledgeBaseError(f"Kho được nạp bằng model khác; xóa {secret_path} rồi nạp lại.")
    message = errors.to_user_message(detail)
    assert secret_path not in message and "ingest_learning" in message

    class Broken:
        def count(self):
            raise detail

    with pytest.raises(errors.KnowledgeBaseNotReadyError) as info:
        errors.check_knowledge_base(Broken())
    assert secret_path not in str(info.value)
    assert secret_path not in errors.to_user_message(info.value)
    assert info.value.__cause__ is detail


# ---------------------------------------------------------------- việc C: JD có quá ít kỹ năng

def test_few_skills_warning_threshold(monkeypatch):
    monkeypatch.setattr(config, "JD_MIN_SKILLS_WARNING", 4)
    assert pipeline.few_skills_warning(4) == ""
    assert pipeline.few_skills_warning(10) == ""
    text = pipeline.few_skills_warning(2)
    assert "2 yêu cầu kỹ năng" in text and "ít hơn 4" in text and "JD đầy đủ hơn" in text
    assert pipeline.few_skills_warning(0) == pipeline.NO_SCORED_SKILLS_WARNING
    assert pipeline.few_skills_warning(3, threshold=2) == ""


def test_analyze_warns_when_jd_has_few_skills(no_api_key, monkeypatch):
    monkeypatch.setattr(config, "JD_MIN_SKILLS_WARNING", 4)
    soft_jd = "Yêu cầu:\n- Giao tiếp tốt, chịu được áp lực\n- Biết Python là lợi thế"
    result = pipeline.analyze("Trần Văn Hư Cấu\nSKILLS\nPython", soft_jd, "backend",
                              classifier="rules", taxonomy=TAXONOMY, related_skills={},
                              skill_extractor=fake_extractor)
    assert len(result.jd.requirements) == 1
    assert pipeline.FEW_SKILLS_WARNING.format(count=1, threshold=4) in result.warnings
    assert result.metadata["few_skills_warning"] is True
    # Không đổi kết quả trích JD (chỉ số 1 đo trên JDRequirements).
    assert not any("ít hơn 4" in w for w in result.jd.warnings)


def test_analyze_no_warning_when_jd_has_enough_skills(no_api_key, monkeypatch):
    monkeypatch.setattr(config, "JD_MIN_SKILLS_WARNING", 4)
    result = pipeline.analyze("Python developer", JD, "backend", classifier="rules",
                              taxonomy=TAXONOMY, related_skills={}, skill_extractor=fake_extractor)
    assert len(result.jd.requirements) == 4
    assert not any("yêu cầu kỹ năng cụ thể" in w for w in result.warnings)
    assert "few_skills_warning" not in result.metadata


def test_analyze_warns_when_no_scored_skill_but_jd_was_read(no_api_key):
    soft_jd = "Yêu cầu:\n- Giao tiếp tốt, chịu được áp lực"
    result = pipeline.analyze("Python developer", soft_jd, "backend", classifier="rules",
                              taxonomy=TAXONOMY, related_skills={}, skill_extractor=fake_extractor)
    assert result.jd.requirements == ()
    assert pipeline.NO_SCORED_SKILLS_WARNING in result.warnings
