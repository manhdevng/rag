"""Test lộ trình học (career_rag/generation/learning_path.py) và evaluation/generation_metrics.py.

Không mạng, không khóa API: llm.invoke_structured và retriever.retrieve_context bị thay bằng
bản giả. Dữ liệu là bảng khoảng cách tự dựng, không đọc data/raw hay data/gold.
"""
from __future__ import annotations

import pytest

from career_rag import llm
from career_rag.generation import learning_path as lp
from career_rag.generation.learning_path import (
    NO_RAG_MESSAGE,
    NOTHING_TO_LEARN_MESSAGE,
    LearningPathDraft,
    StepDraft,
    build_learning_path,
    select_targets,
)
from career_rag.matching.gap import build_gap_report
from career_rag.matching.schema import SkillEvidence, SkillRequirement
from career_rag.rag import retriever
from career_rag.rag.retriever import RetrievalContext, RetrievedDoc
from evaluation.generation_metrics import evaluate_learning_paths, step_source_rate


def _gap(spec):
    """spec: [(canonical, level, evidence, group)]"""
    requirements = [SkillRequirement(c, lvl, group=g) for c, lvl, _, g in spec]
    evidences = [
        SkillEvidence(c, ev, quote="" if ev == "missing" else f"{c} trong CV")
        for c, _, ev, _ in spec
    ]
    return build_gap_report(requirements, evidences)


GAP = _gap([
    ("Docker", "preferred", "missing", None),
    ("Git", "required", "evidenced", None),
    ("SQL", "required", "partial", None),
    ("FastAPI", "required", "missing", None),
    ("Redis", "preferred", "partial", None),
])
EXPECTED_ORDER = ["FastAPI", "SQL", "Docker", "Redis"]


def _doc(slug: str, skill: str) -> RetrievedDoc:
    return RetrievedDoc(
        title=f"Khóa {slug}", publisher="NXB mẫu", url=f"https://example.org/{slug}",
        score=0.9, metadata={"skills": skill, "level": "beginner", "language": "vi"},
        document=f"Khóa {slug}\nTóm tắt: học {skill}",
    )


@pytest.fixture
def fake_retriever(monkeypatch):
    calls = []

    def fake(query, use_rag=True, position=None, skills=None, **kwargs):
        calls.append({"query": query, "position": position, "skills": list(skills or [])})
        skill = skills[0]
        docs = [] if skill == "Redis" else [_doc(skill.lower(), skill)]
        return RetrievalContext(query=query, use_rag=True, docs=docs)

    monkeypatch.setattr(retriever, "retrieve_context", fake)
    return calls


def _fake_llm(monkeypatch, draft: LearningPathDraft):
    seen = {"calls": 0, "prompt": ""}

    def fake(prompt, schema, namespace):
        assert schema is LearningPathDraft
        seen["calls"] += 1
        seen["prompt"] = prompt
        return draft

    monkeypatch.setattr(llm, "invoke_structured", fake)
    return seen


def _draft(ids_by_skill: dict[str, list[str]], extra=()):
    steps = [
        StepDraft(skill=skill, reason=f"Cần {skill}", actions=[f"Làm dự án {skill}"],
                  estimated_weeks=2, resource_ids=ids)
        for skill, ids in ids_by_skill.items()
    ]
    return LearningPathDraft(summary="Tóm tắt", steps=steps + list(extra))


def test_priority_order_and_evidenced_excluded():
    targets = select_targets(GAP)
    assert [t.skill for t in targets] == EXPECTED_ORDER
    assert "Git" not in [t.skill for t in targets]


def test_rag_maps_ids_and_drops_unknown(monkeypatch, fake_retriever):
    # Mô hình trả theo thứ tự lộn xộn, trích một mã lạ và một kỹ năng không có trong danh sách.
    draft = _draft(
        {"Docker": ["TL3"], "FastAPI": ["TL1", "TL99"], "SQL": ["tl2"], "Redis": ["TL1"]},
        extra=[StepDraft(skill="Git", reason="Ôn Git https://bad.example/git", resource_ids=[])],
    )
    seen = _fake_llm(monkeypatch, draft)
    path = build_learning_path(GAP, "backend")

    assert [s.skill for s in path.steps] == EXPECTED_ORDER
    assert all(call["position"] == "backend" for call in fake_retriever)
    assert [call["skills"] for call in fake_retriever] == [[s] for s in EXPECTED_ORDER]
    # Prompt không chứa link, chỉ chứa mã.
    assert "https://" not in seen["prompt"] and "[TL1]" in seen["prompt"]

    fastapi, sql, docker, redis = path.steps
    assert fastapi.sources == ({"title": "Khóa fastapi", "publisher": "NXB mẫu",
                                "url": "https://example.org/fastapi"},)
    assert sql.resource_ids == ("TL2",)
    assert docker.sources[0]["url"] == "https://example.org/docker"
    # Redis không có học liệu trong kho; TL1 có trong ngữ cảnh nhưng truy xuất cho FastAPI → bị loại.
    assert redis.resource_ids == () and redis.sources == ()
    assert redis.note == lp.STEP_NO_DOCS_NOTE
    assert path.cross_skill_citations == ("Redis: TL1",)
    assert path.dropped_citations == ("FastAPI: TL99",)
    # Prompt ghi rõ mã được phép cho từng kỹ năng.
    assert "CV chưa nhắc tới — mã học liệu được dùng: TL1\n" in seen["prompt"]
    assert "mã học liệu được dùng: không có" in seen["prompt"]
    assert path.dropped_skills == ("Git",)
    assert path.metadata["prompt_version"] == lp.PROMPT_VERSION
    assert path.metadata["use_rag"] is True
    # Mọi URL trong đầu ra đều thuộc ngữ cảnh đã truy xuất.
    metrics = evaluate_learning_paths([path])
    assert metrics.citations.in_context_rate == 1.0
    assert metrics.n_dropped_citations == 1
    assert metrics.n_cross_skill_citations == 1
    assert step_source_rate(path) == 0.75


def test_text_urls_removed_and_missing_step_noted(monkeypatch, fake_retriever):
    draft = LearningPathDraft(summary="Xem https://fake.example/x", steps=[
        StepDraft(skill="FastAPI", reason="Đọc https://fake.example/fastapi nhé",
                  actions=["https://fake.example/only-link"], resource_ids=[]),
    ])
    _fake_llm(monkeypatch, draft)
    path = build_learning_path(GAP, "backend")
    text = path.to_markdown()
    assert "fake.example" not in text
    assert path.removed_text_urls == 3
    assert path.steps[0].actions == ()
    assert path.steps[1].note == lp.STEP_MISSING_FROM_MODEL_NOTE
    assert step_source_rate(path) == 0.0


def test_no_rag_does_not_retrieve_and_has_no_urls(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("use_rag=False không được truy xuất")

    monkeypatch.setattr(retriever, "retrieve_context", boom)
    seen = _fake_llm(monkeypatch, _draft({s: ["TL1"] for s in EXPECTED_ORDER}))
    path = build_learning_path(GAP, "backend", use_rag=False)

    assert path.use_rag is False and path.metadata["use_rag"] is False
    assert path.message == NO_RAG_MESSAGE
    assert path.sources == () and path.retrieved_sources == ()
    assert all(not step.sources for step in path.steps)
    assert len(path.dropped_citations) == 4
    assert "http" not in path.to_markdown().replace(NO_RAG_MESSAGE, "")
    assert "Danh sách học liệu:" not in seen["prompt"]
    assert evaluate_learning_paths([path]).citations.n_cited == 0


@pytest.mark.parametrize("spec", [[], [("Git", "required", "evidenced", None)]])
def test_nothing_to_learn_skips_llm(monkeypatch, spec):
    def boom(*args, **kwargs):
        raise AssertionError("Không được gọi mô hình hay truy xuất")

    monkeypatch.setattr(llm, "invoke_structured", boom)
    monkeypatch.setattr(retriever, "retrieve_context", boom)
    path = build_learning_path(_gap(spec), "backend")
    assert path.is_empty and path.sources == ()
    if spec:
        assert path.message == NOTHING_TO_LEARN_MESSAGE
    assert step_source_rate(path) is None


def test_group_satisfied_is_skipped_and_unsatisfied_uses_counted_member():
    gap = _gap([
        ("MySQL", "required", "missing", "db"),
        ("PostgreSQL", "required", "evidenced", "db"),
        ("Flask", "preferred", "missing", "web"),
        ("Django", "preferred", "missing", "web"),
    ])
    targets = select_targets(gap)
    assert [t.skill for t in targets] == ["Flask"]
    assert targets[0].alternatives == ("Django",)


def test_prerequisites_pull_skill_forward():
    targets = select_targets(GAP, prerequisites={"FastAPI": ["Docker"]})
    assert [t.skill for t in targets] == ["Docker", "FastAPI", "SQL", "Redis"]


def test_prerequisite_cycle_does_not_hang():
    targets = select_targets(GAP, prerequisites={"FastAPI": ["SQL"], "SQL": ["FastAPI"]})
    assert sorted(t.skill for t in targets) == sorted(EXPECTED_ORDER)


def test_cross_skill_citation_dropped_when_skill_has_own_docs(monkeypatch, fake_retriever):
    # SQL có học liệu riêng (TL2) nhưng chỉ trích TL3 của Docker → bước không còn nguồn hợp lệ.
    _fake_llm(monkeypatch, _draft({"FastAPI": ["TL1"], "SQL": ["TL3"], "Docker": ["TL3"]}))
    path = build_learning_path(GAP, "backend")
    sql = path.steps[1]
    assert sql.skill == "SQL" and sql.resource_ids == ()
    assert sql.note == lp.STEP_NO_VALID_CITATION_NOTE
    assert path.steps[2].resource_ids == ("TL3",)
    assert path.cross_skill_citations == ("SQL: TL3",)
    assert path.dropped_citations == ()


def test_shared_doc_valid_for_every_skill_it_was_retrieved_for(monkeypatch):
    shared = RetrievedDoc(
        title="Khóa backend", publisher="NXB mẫu", url="https://example.org/backend",
        score=0.9, metadata={"skills": "FastAPI|SQL"}, document="Khóa backend",
    )

    def fake(query, use_rag=True, position=None, skills=None, **kwargs):
        skill = skills[0]
        docs = {"FastAPI": [shared], "SQL": [shared, _doc("sql", "SQL")]}.get(skill, [])
        return RetrievalContext(query=query, use_rag=True, docs=docs)

    monkeypatch.setattr(retriever, "retrieve_context", fake)
    seen = _fake_llm(monkeypatch, _draft({"FastAPI": ["TL1"], "SQL": ["TL1", "TL2"],
                                          "Docker": ["TL1"]}))
    path = build_learning_path(GAP, "backend")
    fastapi, sql, docker, _ = path.steps
    # Cùng url → cùng một mã TL1, hợp lệ cho cả FastAPI lẫn SQL.
    assert seen["prompt"].count("[TL1]") == 1
    assert fastapi.resource_ids == ("TL1",)
    assert sql.resource_ids == ("TL1", "TL2")
    assert docker.resource_ids == ()
    assert path.cross_skill_citations == ("Docker: TL1",)
    assert [s["url"] for s in path.sources] == [
        "https://example.org/backend", "https://example.org/sql",
    ]


def test_group_step_uses_docs_retrieved_for_counted_member(monkeypatch):
    gap = _gap([
        ("Flask", "preferred", "missing", "web"),
        ("Django", "preferred", "missing", "web"),
    ])
    queried = []

    def fake(query, use_rag=True, position=None, skills=None, **kwargs):
        queried.append(skills[0])
        return RetrievalContext(query=query, use_rag=True, docs=[_doc(skills[0].lower(), skills[0])])

    monkeypatch.setattr(retriever, "retrieve_context", fake)
    _fake_llm(monkeypatch, _draft({"Flask": ["TL1"]}))
    path = build_learning_path(gap, "backend")
    assert queried == ["Flask"]
    assert path.steps[0].resource_ids == ("TL1",)
    assert path.cross_skill_citations == ()


# ---------------------------------------------------------------- kỹ năng người dùng tự xác nhận

def test_confirmed_skills_are_skipped_and_reported(monkeypatch, fake_retriever):
    # Tên viết khác hoa thường vẫn khớp (match_key); kỹ năng evidenced xác nhận thêm không đổi gì.
    seen = _fake_llm(monkeypatch, _draft({"FastAPI": ["TL1"], "Redis": []}))
    path = build_learning_path(GAP, "backend", confirmed_skills=["sql", " Docker ", "Git"])

    assert [s.skill for s in path.steps] == ["FastAPI", "Redis"]
    assert path.skipped_confirmed == ("SQL", "Docker")
    assert path.metadata["n_confirmed_skills"] == 3
    assert path.metadata["n_skipped_confirmed"] == 2
    # Không truy xuất và không đưa vào prompt kỹ năng đã xác nhận.
    assert [call["skills"] for call in fake_retriever] == [["FastAPI"], ["Redis"]]
    assert "SQL" not in seen["prompt"] and "Docker" not in seen["prompt"]
    assert lp.SKIPPED_CONFIRMED_NOTE.format(skills="SQL, Docker") in path.to_markdown()


def test_default_without_confirmed_is_unchanged(monkeypatch, fake_retriever):
    _fake_llm(monkeypatch, _draft({s: [] for s in EXPECTED_ORDER}))
    path = build_learning_path(GAP, "backend")
    assert [s.skill for s in path.steps] == EXPECTED_ORDER
    assert path.skipped_confirmed == () and path.metadata["n_skipped_confirmed"] == 0
    assert path.skipped_confirmed_note == ""


def test_confirmed_group_member_satisfies_group():
    gap = _gap([
        ("Flask", "preferred", "missing", "web"),
        ("Django", "preferred", "missing", "web"),
        ("SQL", "required", "missing", None),
    ])
    # Django không phải thành viên được tính, nhưng đã xác nhận nên cả nhóm coi như đáp ứng.
    assert [t.skill for t in select_targets(gap, confirmed=["Django"])] == ["SQL"]
    assert [t.skill for t in select_targets(gap)] == ["SQL", "Flask"]


def test_confirmed_prerequisite_is_not_pulled_forward():
    targets = select_targets(GAP, prerequisites={"FastAPI": ["Docker"]}, confirmed=["Docker"])
    assert [t.skill for t in targets] == ["FastAPI", "SQL", "Redis"]


def test_all_remaining_confirmed_skips_llm(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("Không được gọi mô hình hay truy xuất")

    monkeypatch.setattr(llm, "invoke_structured", boom)
    monkeypatch.setattr(retriever, "retrieve_context", boom)
    path = build_learning_path(GAP, "backend", confirmed_skills=EXPECTED_ORDER)
    assert path.is_empty and path.sources == ()
    assert path.message == lp.ALL_CONFIRMED_MESSAGE
    assert path.skipped_confirmed == tuple(EXPECTED_ORDER)


def test_confirmed_alias_normalized_through_taxonomy():
    from career_rag.matching.normalizer import SkillTaxonomy, normalize_confirmed_skills

    taxonomy = SkillTaxonomy.from_rows([
        {"canonical": "PostgreSQL", "aliases": "Postgres", "position": "backend"},
    ])
    gap = _gap([("PostgreSQL", "required", "missing", None), ("SQL", "required", "missing", None)])
    confirmed = normalize_confirmed_skills(["postgres", "Postgres", ""], taxonomy)
    assert confirmed == ("PostgreSQL",)
    assert [t.skill for t in select_targets(gap, confirmed=confirmed)] == ["SQL"]
