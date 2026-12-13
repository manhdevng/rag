"""Test lộ trình chia giai đoạn và kỹ năng củng cố theo phỏng vấn (việc 2).

Không mạng, không khóa API: llm.invoke_structured và retriever.retrieve_context bị thay bằng bản
giả. Bảng khoảng cách tự dựng, học liệu hư cấu (example.org).
"""
from __future__ import annotations

from career_rag import llm
from career_rag.generation import learning_path as lp
from career_rag.generation.learning_path import (
    LearningPathDraft,
    StageGoalDraft,
    StepDraft,
    build_learning_path,
    select_targets,
)
from career_rag.generation.mock_interview import (
    AnswerFeedback,
    InterviewQuestion,
    InterviewSession,
    InterviewTurn,
)
from career_rag.matching.gap import build_gap_report
from career_rag.matching.schema import SkillEvidence, SkillRequirement
from career_rag.rag import retriever
from career_rag.rag.retriever import RetrievalContext, RetrievedDoc
from career_rag.ui import display


def _gap(spec):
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


def _stages(targets):
    return [(t.skill, t.stage) for t in targets]


def test_stages_follow_level_and_evidence():
    assert _stages(select_targets(GAP)) == [
        ("FastAPI", 1), ("SQL", 2), ("Docker", 3), ("Redis", 3),
    ]


def test_prerequisite_pulled_into_stage_1_stays_before_dependent():
    targets = select_targets(GAP, prerequisites={"FastAPI": ["Docker"], "Redis": ["SQL"]})
    assert _stages(targets) == [("Docker", 1), ("FastAPI", 1), ("SQL", 2), ("Redis", 3)]


def test_reinforce_adds_evidenced_and_confirmed_skills_to_stage_2():
    targets = select_targets(GAP, confirmed=["SQL"], reinforce=["Git", "SQL", "Redis", "Kafka"])
    # Trong giai đoạn 2: bắt buộc trước ưu tiên, partial trước evidenced, rồi thứ tự JD.
    assert _stages(targets) == [("FastAPI", 1), ("SQL", 2), ("Git", 2), ("Redis", 2), ("Docker", 3)]
    assert [t.skill for t in targets if t.reinforce] == ["SQL", "Git", "Redis"]


def test_reinforce_keeps_required_missing_in_stage_1():
    targets = select_targets(GAP, reinforce=["FastAPI"])
    assert ("FastAPI", 1) in _stages(targets) and targets[0].reinforce


def test_reinforce_overrides_satisfied_group():
    gap = _gap([
        ("MySQL", "required", "missing", "db"),
        ("PostgreSQL", "required", "evidenced", "db"),
    ])
    assert select_targets(gap) == []
    assert _stages(select_targets(gap, reinforce=["PostgreSQL"])) == [("PostgreSQL", 2)]


def _doc(slug, skill, level):
    return RetrievedDoc(
        title=f"Khóa {slug}", publisher="NXB hư cấu", url=f"https://example.org/{slug}",
        score=0.9, metadata={"skills": skill, "level": level}, document=f"Khóa {slug}",
    )


def _fake(monkeypatch, draft):
    prompts = []

    def fake_llm(prompt, schema, namespace):
        prompts.append(prompt)
        return draft

    def fake_retrieve(query, use_rag=True, position=None, skills=None, **kwargs):
        docs = {"FastAPI": [_doc("adv", "FastAPI", "advanced"), _doc("beg", "FastAPI", "beginner"),
                            _doc("mid", "FastAPI", "intermediate")]}.get(skills[0], [])
        return RetrievalContext(query=query, use_rag=True, docs=docs)

    monkeypatch.setattr(llm, "invoke_structured", fake_llm)
    monkeypatch.setattr(retriever, "retrieve_context", fake_retrieve)
    return prompts


def test_path_has_stages_weeks_goals_and_sorted_resources(monkeypatch):
    draft = LearningPathDraft(
        steps=[
            StepDraft(skill="FastAPI", reason="r", estimated_weeks=3, resource_ids=["TL1", "TL2", "TL3"]),
            StepDraft(skill="SQL", reason="r", estimated_weeks=2),
            StepDraft(skill="Docker", reason="r", estimated_weeks=1),
            StepDraft(skill="Redis", reason="r", estimated_weeks=2),
        ],
        stage_goals=[
            StageGoalDraft(stage=1, goal="Tự viết một API nhỏ https://bia.example.net"),
            StageGoalDraft(stage=3, goal="Đóng gói và thêm bộ nhớ đệm cho API tự viết"),
        ],
    )
    prompts = _fake(monkeypatch, draft)
    path = build_learning_path(GAP, "backend")
    prompt = prompts[0]
    assert lp.PROMPT_VERSION == "learning-path-v3" and "[learning-path-v3]" in prompt
    assert "Giai đoạn 1 — Nền tảng:" in prompt and "Giai đoạn 3 — Nâng cao / lợi thế:" in prompt
    assert "stage_goals" in prompt

    assert [(s.number, s.title, s.total_weeks) for s in path.stages] == [
        (1, "Nền tảng", 3), (2, "Củng cố", 2), (3, "Nâng cao / lợi thế", 3),
    ]
    first, second, third = path.stages
    assert first.goal == "Tự viết một API nhỏ" and "http" not in first.goal
    assert not second.goal_from_model and "SQL" in second.goal
    assert path.metadata["n_stage_goals_fallback"] == 1
    assert path.removed_text_urls == 1
    # Học liệu sắp beginner → intermediate → advanced.
    assert [s["url"].rsplit("/", 1)[1] for s in path.steps[0].sources] == ["beg", "mid", "adv"]

    text = display.learning_path_markdown(path)
    assert text.index("Giai đoạn 1. Nền tảng") < text.index("Bước 1. FastAPI")
    assert text.index("Giai đoạn 2. Củng cố") < text.index("Bước 2. SQL")
    assert "khoảng 3 tuần" in text and "Mục tiêu đầu ra" in text
    assert "## Giai đoạn 1. Nền tảng — 3 tuần" in path.to_markdown()
    assert path.to_rows()[0]["Giai đoạn"] == "Nền tảng"


def test_empty_stage_not_shown(monkeypatch):
    gap = _gap([("FastAPI", "required", "missing", None), ("Docker", "preferred", "missing", None)])
    _fake(monkeypatch, LearningPathDraft(steps=[StepDraft(skill="FastAPI", reason="r")]))
    path = build_learning_path(gap, "backend", use_rag=False)
    assert [s.number for s in path.stages] == [1, 3]
    assert path.stages[0].total_weeks is None
    assert "Giai đoạn 2" not in display.learning_path_markdown(path)


def test_reinforce_skills_reach_path_and_prompt(monkeypatch):
    prompts = _fake(monkeypatch, LearningPathDraft(steps=[]))
    path = build_learning_path(GAP, "backend", use_rag=False, confirmed_skills=["SQL"],
                               reinforce_skills=["git", "SQL"])
    assert [(s.skill, s.stage, s.reinforce) for s in path.steps][:3] == [
        ("FastAPI", 1, False), ("SQL", 2, True), ("Git", 2, True),
    ]
    assert path.reinforced == ("SQL", "Git")
    assert path.skipped_confirmed == ()  # SQL vẫn vào lộ trình vì phỏng vấn cho thấy cần củng cố
    assert "phỏng vấn thử cho thấy cần củng cố" in prompts[0]
    assert path.metadata["n_reinforced"] == 2
    assert lp.REINFORCED_NOTE.format(skills="SQL, Git") in display.learning_path_markdown(path)


def test_default_without_reinforce_selects_same_skills(monkeypatch):
    _fake(monkeypatch, LearningPathDraft(steps=[]))
    path = build_learning_path(GAP, "backend", use_rag=False)
    assert [s.skill for s in path.steps] == ["FastAPI", "SQL", "Docker", "Redis"]
    assert path.reinforced == () and path.reinforced_note == ""


def _session(needs):
    questions = tuple(
        InterviewQuestion(index=i, skill=skill, level="required", evidence="partial",
                          kind="application", text=f"Hỏi {skill}?")
        for i, (skill, _) in enumerate(needs)
    )
    turns = tuple(
        InterviewTurn(i, "Trả lời", AnswerFeedback(question_index=i, needs_work=flag))
        for i, (_, flag) in enumerate(needs)
    )
    return InterviewSession(position="backend", questions=questions, turns=turns)


def test_reinforce_selection_defaults_to_needs_work_and_user_can_override():
    session = _session([("SQL", True), ("Git", False)])
    assert display.reinforce_candidates(session) == [("SQL", True), ("Git", False)]
    assert display.selected_reinforce_skills(session, {}, "r::") == ("SQL",)
    state = {"r::SQL": False, "r::Git": True}
    assert display.selected_reinforce_skills(session, state, "r::") == ("Git",)
    assert display.selected_reinforce_skills(None, {}, "r::") == ()
    assert display.reinforce_hint("SQL") == "Bạn có thể cần củng cố SQL."
