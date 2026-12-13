"""Test chế độ "vị trí khác" (vị trí không có trong danh mục) xuyên suốt các nhóm.

Không mạng, không khóa API: trích JD bằng hàm giả, mô hình và truy xuất bằng hàm giả. Dữ liệu
hư cấu; mã vị trí "vi_tri_a", "vi_tri_b" cố ý không trùng vị trí thật.

Kiểm tra cả hai chiều: vị trí khác chạy được trọn luồng mà không gắn link ngoài kho, và đường đi
cũ của vị trí trong danh mục cho đúng kết quả như khi không có tham số mới.
"""
from __future__ import annotations

import pytest

from career_rag import config, errors, llm, pipeline
from career_rag.extraction.jd_requirements import KEPT_RAW_WARNING, extract_requirements
from career_rag.extraction.position_detect import METHOD_USER, PositionDetection, PositionDraft
from career_rag.extraction.skill_extractor import JDSkillItem
from career_rag.generation import learning_path as lp
from career_rag.generation import mock_interview as mi
from career_rag.generation.learning_path import LearningPathDraft, StepDraft, build_learning_path
from career_rag.matching.normalizer import SkillTaxonomy, clean_skill_name
from career_rag.rag import retriever
from career_rag.rag.retriever import RetrievalContext, RetrievedDoc
from career_rag.ui import display, service

TAXONOMY = SkillTaxonomy.from_rows([
    {"canonical": "Python", "aliases": "Python 3", "position": "vi_tri_a"},
    {"canonical": "SQL", "aliases": "", "position": "vi_tri_a;vi_tri_b"},
    {"canonical": "Power BI", "aliases": "PowerBI", "position": "vi_tri_b"},
    {"canonical": "Git", "aliases": "", "position": "vi_tri_a"},
])
CV_TEXT = (
    "KỸ NĂNG\nPython, Git\nDỰ ÁN\n- Viết script Python kiểm thử tự động cho cửa hàng hư cấu\n"
    "- Dùng Git để quản lý mã nguồn nhóm"
)
JD = (
    "Kỹ sư kiểm thử phần mềm\n"
    "Yêu cầu:\n"
    "- Thành thạo Selenium và Python 3\n"
    "- Viết truy vấn SQL, biết PowerBI\n"
    "- Biết selenium WebDriver nâng cao, JMeter là lợi thế\n"
)
NAMES = ("Selenium", "Python 3", "SQL", "PowerBI", "selenium", "JMeter", "(Postman)")


def fake_extractor(lines):
    items = []
    for line in lines:
        for name in NAMES:
            if name in line.text:
                items.append(JDSkillItem(name=name, line=line.number, level="required", kind="tool"))
    return items


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("không được gọi mô hình thật")

    monkeypatch.setattr(llm, "get_chat_model", fail)
    monkeypatch.setattr(llm, "get_embedding_model", fail)
    monkeypatch.setattr(config, "LLM_PROVIDER", "google")
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")


# ---------------------------------------------------------------- chuẩn hóa

def test_normalize_any_position_and_clean_name():
    assert TAXONOMY.normalize_any_position("powerbi") == "Power BI"
    assert TAXONOMY.normalize_any_position("python 3") == "Python"
    assert TAXONOMY.normalize_any_position("Selenium") is None
    assert clean_skill_name('  "Selenium  WebDriver", ') == "Selenium WebDriver"
    assert clean_skill_name("(Postman)") == "Postman"


def test_normalize_any_position_rejects_ambiguous_alias(monkeypatch):
    # Danh mục hợp lệ không thể có alias mơ hồ; giả lập để kiểm tra lớp phòng vệ.
    def fake_normalize(raw, position=None):
        return {"vi_tri_a": "Python", "vi_tri_b": "SQL"}.get(position)

    monkeypatch.setattr(TAXONOMY, "normalize", fake_normalize)
    assert TAXONOMY.normalize_any_position("py") is None


# ---------------------------------------------------------------- trích yêu cầu JD

def test_custom_position_keeps_raw_and_uses_canonical_across_positions():
    jd = extract_requirements(JD, "Kỹ sư kiểm thử phần mềm", TAXONOMY, fake_extractor,
                              custom_position=True)
    names = [r.canonical for r in jd.requirements]
    # Python (vi_tri_a), SQL, Power BI (vi_tri_b) chuẩn hóa được; Selenium, JMeter giữ tên gốc;
    # "selenium" chỉ khác hoa thường nên gộp vào "Selenium".
    assert names == ["Selenium", "Python", "SQL", "Power BI", "JMeter"]
    assert jd.custom_position and jd.position == "Kỹ sư kiểm thử phần mềm"
    assert jd.kept_raw == ("Selenium", "JMeter")
    assert jd.unmapped == ()
    assert KEPT_RAW_WARNING.format(count=2, names="Selenium, JMeter") in jd.warnings
    levels = {r.canonical: r.level for r in jd.requirements}
    assert levels["JMeter"] == "preferred" and levels["Selenium"] == "required"


def test_catalog_position_unchanged_by_new_parameter():
    default = extract_requirements(JD, "vi_tri_a", TAXONOMY, fake_extractor)
    explicit = extract_requirements(JD, "vi_tri_a", TAXONOMY, fake_extractor, custom_position=False)
    assert default == explicit
    assert [r.canonical for r in default.requirements] == ["Python", "SQL"]
    assert not default.custom_position and default.kept_raw == ()
    assert {u.raw for u in default.unmapped} >= {"Selenium", "PowerBI", "JMeter"}


def test_catalog_position_still_rejects_unknown_code():
    with pytest.raises(errors.UnsupportedPositionError):
        extract_requirements(JD, "Kỹ sư kiểm thử phần mềm", TAXONOMY, fake_extractor)


# ---------------------------------------------------------------- pipeline

def test_full_pipeline_with_custom_position():
    result = pipeline.analyze(
        CV_TEXT, JD, "Kỹ sư kiểm thử phần mềm", classifier="rules", taxonomy=TAXONOMY,
        related_skills={}, skill_extractor=fake_extractor, custom_position=True,
    )
    assert result.custom_position and result.metadata["custom_position"] is True
    labels = {e.canonical: e.evidence for e in result.evidences}
    assert labels["Python"] == "evidenced"  # có trong mục dự án
    assert labels["Selenium"] == "missing" and labels["JMeter"] == "missing"
    assert result.gap_report.fit_score is not None


def test_pipeline_custom_position_needs_title():
    with pytest.raises(errors.UnsupportedPositionError) as info:
        pipeline.analyze(CV_TEXT, JD, "  ", classifier="rules", taxonomy=TAXONOMY,
                         related_skills={}, skill_extractor=fake_extractor, custom_position=True)
    assert str(info.value) == errors.MISSING_CUSTOM_POSITION_MESSAGE


def test_pipeline_catalog_path_unchanged():
    kwargs = dict(classifier="rules", taxonomy=TAXONOMY, related_skills={},
                  skill_extractor=fake_extractor)
    old = pipeline.analyze(CV_TEXT, JD, "vi_tri_a", **kwargs)
    new = pipeline.analyze(CV_TEXT, JD, "vi_tri_a", custom_position=False, **kwargs)
    assert old == new and not old.custom_position
    assert "custom_position" not in old.metadata


# ---------------------------------------------------------------- lộ trình học

def _custom_gap():
    return pipeline.analyze(
        CV_TEXT, JD, "Kỹ sư kiểm thử phần mềm", classifier="rules", taxonomy=TAXONOMY,
        related_skills={}, skill_extractor=fake_extractor, custom_position=True,
    ).gap_report


def _doc(slug, skills):
    return RetrievedDoc(title=f"Khóa {slug}", publisher="Nhà xuất bản hư cấu",
                        url=f"https://example.org/{slug}", score=0.9,
                        metadata={"skills": skills}, document=f"Khóa {slug}")


def test_custom_learning_path_retrieves_without_position_and_never_invents_links(monkeypatch):
    calls = []

    def fake_retrieve(query, use_rag=True, position=None, skills=None, **kwargs):
        calls.append((position, tuple(skills)))
        skill = skills[0]
        docs = {
            "SQL": [_doc("sql", "SQL"), _doc("lac-de", "Excel")],  # tài liệu sai kỹ năng bị bỏ
            "Power BI": [],
        }.get(skill, [])
        return RetrievalContext(query=query, use_rag=True, docs=docs)

    prompts = []

    def fake_llm(prompt, schema, namespace):
        prompts.append(prompt)
        return LearningPathDraft(summary="Xem https://bia.example.net/khoa", steps=[
            StepDraft(skill="Selenium", reason="Cần cho kiểm thử https://bia.example.net/a",
                      actions=["Tự học"], resource_ids=["TL1"]),
            StepDraft(skill="SQL", reason="Cần truy vấn", actions=["Làm bài"], resource_ids=["TL1", "TL2"]),
            StepDraft(skill="Power BI", reason="Báo cáo", actions=[], resource_ids=[]),
            StepDraft(skill="JMeter", reason="Kiểm thử tải", actions=[], resource_ids=["TL9"]),
        ])

    monkeypatch.setattr(retriever, "retrieve_context", fake_retrieve)
    monkeypatch.setattr(llm, "invoke_structured", fake_llm)
    path = build_learning_path(
        _custom_gap(), "Kỹ sư kiểm thử phần mềm", use_rag=True, taxonomy=TAXONOMY,
        custom_position=True,
    )
    # Không lọc vị trí; kỹ năng ngoài danh mục (Selenium, JMeter) không truy xuất.
    assert calls == [(None, ("SQL",)), (None, ("Power BI",))]
    assert "vị trí Kỹ sư kiểm thử phần mềm" in prompts[0]
    steps = {step.skill: step for step in path.steps}
    assert [s["url"] for s in steps["SQL"].sources] == ["https://example.org/sql"]
    for skill in ("Selenium", "Power BI", "JMeter"):
        assert steps[skill].sources == ()
        assert steps[skill].note == lp.STEP_NO_KB_DOCS_NOTE
    assert {s["url"] for s in path.sources} == {"https://example.org/sql"}
    assert "example.net" not in path.to_markdown() and "example.net" not in display.learning_path_markdown(path)
    assert path.metadata["custom_position"] is True


def test_custom_learning_path_no_docs_at_all_has_no_links(monkeypatch):
    monkeypatch.setattr(retriever, "retrieve_context",
                        lambda query, **kw: RetrievalContext(query=query, use_rag=True, docs=[]))
    monkeypatch.setattr(llm, "invoke_structured", lambda prompt, schema, namespace: LearningPathDraft(
        steps=[StepDraft(skill="Selenium", reason="x", resource_ids=["TL1"])]
    ))
    path = build_learning_path(_custom_gap(), "Kỹ sư kiểm thử phần mềm", taxonomy=TAXONOMY,
                               custom_position=True)
    assert path.sources == () and path.message == lp.NO_DOCS_MESSAGE
    notes = {step.skill: step.note for step in path.steps}
    assert notes["Selenium"] == lp.STEP_NO_KB_DOCS_NOTE
    assert all(step.sources == () for step in path.steps)
    assert display.sources_markdown(path.sources) == f"_{display.NO_SOURCES_USED_NOTE}_"


def test_custom_learning_path_without_rag_has_no_links(monkeypatch):
    monkeypatch.setattr(retriever, "retrieve_context", lambda *a, **k: pytest.fail("không được truy xuất"))
    monkeypatch.setattr(llm, "invoke_structured", lambda prompt, schema, namespace: LearningPathDraft(
        summary="Học tại https://bia.example.net",
        steps=[StepDraft(skill="Selenium", reason="Xem www và https://bia.example.net/x",
                         actions=["Đọc https://bia.example.net/y"], resource_ids=["TL1"])],
    ))
    path = build_learning_path(_custom_gap(), "Kỹ sư kiểm thử phần mềm", use_rag=False,
                               taxonomy=TAXONOMY, custom_position=True)
    assert path.sources == () and path.message == lp.NO_RAG_MESSAGE
    assert "http" not in path.to_markdown()
    assert path.removed_text_urls == 3


def test_catalog_learning_path_still_filters_by_position(monkeypatch):
    calls = []

    def fake_retrieve(query, use_rag=True, position=None, skills=None, **kwargs):
        calls.append(position)
        return RetrievalContext(query=query, use_rag=True, docs=[])

    monkeypatch.setattr(retriever, "retrieve_context", fake_retrieve)
    monkeypatch.setattr(llm, "invoke_structured",
                        lambda prompt, schema, namespace: LearningPathDraft(steps=[]))
    gap = pipeline.analyze(CV_TEXT, JD, "vi_tri_b", classifier="rules", taxonomy=TAXONOMY,
                           related_skills={}, skill_extractor=fake_extractor).gap_report
    path = build_learning_path(gap, "vi_tri_b", taxonomy=TAXONOMY)
    assert calls and set(calls) == {"vi_tri_b"}
    assert "custom_position" not in path.metadata


# ---------------------------------------------------------------- phỏng vấn mô phỏng

def test_custom_interview_uses_title_and_unfiltered_resources(monkeypatch):
    calls = []

    def fake_retrieve(query, use_rag=True, position=None, skills=None, k=None, **kwargs):
        calls.append((position, tuple(skills)))
        return RetrievalContext(query=query, use_rag=True,
                                docs=[_doc("sql", "SQL"), _doc("lac-de", "Excel")])

    prompts = []

    def fake_llm(prompt, schema, namespace):
        prompts.append(prompt)
        return mi.QuestionDraftList(questions=[])

    monkeypatch.setattr(retriever, "retrieve_context", fake_retrieve)
    monkeypatch.setattr(llm, "invoke_structured", fake_llm)
    session = mi.start_interview(_custom_gap(), "Kỹ sư kiểm thử phần mềm", n_questions=5,
                                 taxonomy=TAXONOMY, custom_position=True)
    assert "vị trí Kỹ sư kiểm thử phần mềm" in prompts[0]
    assert all(position is None for position, _ in calls)
    assert all(skills[0] in TAXONOMY for _, skills in calls)  # kỹ năng ngoài danh mục: không truy xuất
    by_skill = {q.skill: q for q in session.questions}
    if "Selenium" in by_skill:
        assert by_skill["Selenium"].sources == () and by_skill["Selenium"].note == mi.NO_RESOURCES_NOTE
    for question in session.questions:
        assert all(s["url"] != "https://example.org/lac-de" for s in question.sources)


# ---------------------------------------------------------------- giao diện (service, display)

def test_resolve_position_choices():
    other = service.resolve_position(display.POSITION_OTHER, JD, TAXONOMY, custom_title="  Kỹ sư  QA ")
    assert other == PositionDetection(code=None, title="Kỹ sư QA", method=METHOD_USER)
    catalog = service.resolve_position("vi_tri_a", JD, TAXONOMY)
    assert catalog.code == "vi_tri_a" and catalog.position == "vi_tri_a"
    with pytest.raises(errors.UnsupportedPositionError):
        service.resolve_position(display.POSITION_OTHER, JD, TAXONOMY, custom_title=" ")
    with pytest.raises(errors.UnsupportedPositionError):
        service.resolve_position("khong_co", JD, TAXONOMY)
    auto = service.resolve_position(
        display.POSITION_AUTO, JD, TAXONOMY,
        classify=lambda prompt: PositionDraft(position_code="", job_title="Kỹ sư kiểm thử phần mềm"),
    )
    assert auto.code is None and auto.title == "Kỹ sư kiểm thử phần mềm"


def test_analyze_for_position_custom_and_catalog():
    custom = service.analyze_for_position(
        CV_TEXT, JD, PositionDetection(None, "Kỹ sư kiểm thử phần mềm", METHOD_USER), TAXONOMY,
        related_skills={}, classifier="rules", skill_extractor=fake_extractor,
    )
    assert custom.result.custom_position and custom.detection.title == "Kỹ sư kiểm thử phần mềm"
    catalog = service.analyze_for_position(
        CV_TEXT, JD, PositionDetection("vi_tri_a", "vi_tri_a", METHOD_USER), TAXONOMY,
        related_skills={}, classifier="rules", skill_extractor=fake_extractor,
    )
    direct = service.run_analysis(CV_TEXT, JD, "vi_tri_a", TAXONOMY, related_skills={},
                                  classifier="rules", skill_extractor=fake_extractor)
    assert catalog.result == direct.result and not catalog.result.custom_position


def test_display_helpers():
    options = display.position_choice_options(["vi_tri_b", "vi_tri_a"])
    assert options == [display.POSITION_AUTO, "vi_tri_a", "vi_tri_b", display.POSITION_OTHER]
    assert display.position_choice_options(["vi_tri_a"], include_auto=False) == ["vi_tri_a", display.POSITION_OTHER]
    assert display.position_choice_label(display.POSITION_AUTO) == "Tự nhận diện từ JD"
    assert display.position_choice_label("vi_tri_a") == "vi_tri_a"
    assert display.detection_caption("Kỹ sư QA", True, "llm") == (
        "Vị trí: Kỹ sư QA (vị trí khác) — mô hình nhận diện từ JD."
    )
