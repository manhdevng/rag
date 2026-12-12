"""Lộ trình học theo khoảng cách kỹ năng, có dẫn nguồn học liệu (roadmap tuần 7).

Đầu vào là bảng khoảng cách (career_rag/matching/gap.py) của MỘT cặp CV–JD. Đầu ra là
LearningPath: các bước học, mỗi bước một kỹ năng, kèm học liệu đã được kiểm chứng.

Chọn kỹ năng (tất định, không hỏi mô hình):
- Chỉ kỹ năng `missing` và `partial`. Kỹ năng `evidenced` không bao giờ vào lộ trình.
- Nhóm "chọn một trong nhiều": chỉ lập cho thành viên đang được tính (`counted`); nhóm đã
  có thành viên `evidenced` thì bỏ cả nhóm. Các thành viên khác được nêu là lựa chọn thay thế.
- Thứ tự: bắt buộc trước ưu tiên, `missing` trước `partial`, rồi theo thứ tự trong JD.
  Mức của nhóm lấy theo trọng số nhóm (nhóm có thành viên bắt buộc là bắt buộc).
- Nếu truyền `prerequisites` (thường lấy từ cột prerequisites của skill_taxonomy.csv), kỹ
  năng tiên quyết đang nằm trong lộ trình được đưa lên ngay trước kỹ năng phụ thuộc nó, kể cả
  khi mức ưu tiên thấp hơn; còn lại giữ thứ tự ưu tiên. Có vòng thì bỏ qua cạnh tạo vòng.
- Kỹ năng người dùng tự xác nhận là có (`confirmed_skills`, bước 3 trên giao diện; quyết định
  12/12/2026) được coi như đã có: không vào lộ trình dù nhãn là `missing` hay `partial`. Nhóm
  "chọn một" có thành viên đã xác nhận được coi là đã đáp ứng (bỏ cả nhóm), như với thành viên
  `evidenced`. Kỹ năng tiên quyết đã xác nhận cũng không bị kéo lên (nó không còn trong lộ
  trình). Tên được chuẩn hóa bằng normalizer.normalize_confirmed_skills (cùng hàm với gợi ý
  sửa CV). Các kỹ năng bị bỏ vì xác nhận ghi ở `LearningPath.skipped_confirmed` và
  metadata["n_skipped_confirmed"]. Mặc định rỗng: hành vi như trước. Mẫu prompt không đổi
  (prompt vẫn chỉ chứa kỹ năng cần học), nên không tăng PROMPT_VERSION.
Thứ tự bước do code quyết định; mô hình chỉ viết nội dung cho từng bước.

Dẫn nguồn (ADR 0001 mục 4, chỉ số 6 và 8):
- use_rag=True: mỗi kỹ năng truy xuất tối đa config.LEARNING_PATH_DOCS_PER_SKILL học liệu,
  lọc theo vị trí và kỹ năng. Mỗi học liệu được gán một mã (TL1, TL2, ...). Prompt chỉ đưa
  mã, tên, nhà phát hành, tóm tắt — KHÔNG đưa link, để mô hình không có link nào để chép.
- Mô hình chỉ trả mã học liệu. Code ánh xạ mã → (tên, nhà phát hành, url) từ kết quả truy
  xuất. Mã không có trong ngữ cảnh bị loại và ghi vào `dropped_citations`.
- Ràng buộc theo kỹ năng (quyết định 6, bản chặt): mỗi bước chỉ giữ mã học liệu đã được truy
  xuất cho CHÍNH kỹ năng của bước đó (nhóm "chọn một": kỹ năng của bước là thành viên được
  tính, nên học liệu truy xuất cho thành viên đó là hợp lệ). Mã có trong ngữ cảnh nhưng chỉ
  được truy xuất cho kỹ năng khác bị loại và ghi vào `cross_skill_citations`. Một học liệu
  (cùng url, cùng mã) truy xuất được cho nhiều kỹ năng thì hợp lệ ở tất cả các kỹ năng đó.
  Prompt ghi rõ mã được phép cho từng kỹ năng.
- Mọi URL mô hình tự viết trong chữ (lý do, việc cần làm, tóm tắt) bị xóa và đếm ở
  `removed_text_urls`. URL trong đầu ra chỉ có thể đến từ kho học liệu.
- use_rag=False (cấu hình đối chứng): không truy xuất, không có nguồn; đầu ra ghi rõ không có
  nguồn được kiểm chứng. Hai cấu hình dùng chung quy tắc prompt, chỉ khác phần học liệu.

Không bịa hồ sơ: prompt chỉ chứa tên kỹ năng, mức yêu cầu và nhãn minh chứng; không chứa
nội dung CV, không liệt kê kỹ năng người dùng đã có, và cấm khẳng định người dùng có kinh nghiệm.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from career_rag import config, llm
from career_rag.matching.gap import LEVEL_WEIGHTS, GapItem, GapReport
from career_rag.matching.normalizer import SkillTaxonomy, match_key, normalize_confirmed_skills
from career_rag.matching.schema import EVIDENCE_DISPLAY, LEVEL_DISPLAY
from career_rag.rag import retriever
from career_rag.rag.citations import extract_urls
from career_rag.rag.learning_io import LEVEL_DISPLAY as LEARNING_LEVEL_DISPLAY
from career_rag.rag.retriever import RetrievedDoc

# Đổi nội dung prompt thì tăng phiên bản: phiên bản nằm trong prompt nên cache cũ tự hết hiệu
# lực, và kết quả đo ở evaluation/results/ ghi kèm phiên bản này.
PROMPT_VERSION = "learning-path-v2"
CACHE_NAMESPACE = "learning_path"
RESOURCE_ID_PREFIX = "TL"

TARGET_EVIDENCE: tuple[str, ...] = ("missing", "partial")

NO_REQUIREMENTS_MESSAGE = "JD chưa có yêu cầu kỹ năng nào nên chưa lập được lộ trình."
NOTHING_TO_LEARN_MESSAGE = (
    "CV đã có minh chứng cho mọi kỹ năng JD yêu cầu; không có kỹ năng nào cần đưa vào lộ trình."
)
NO_RAG_MESSAGE = (
    "Lộ trình này sinh KHÔNG dùng RAG: không truy xuất học liệu, không có nguồn được kiểm chứng."
)
NO_DOCS_MESSAGE = (
    "Không tìm thấy học liệu phù hợp trong kho cho kỹ năng nào; lộ trình không có nguồn để dẫn."
)
ALL_CONFIRMED_MESSAGE = (
    "Mọi kỹ năng CV còn thiếu minh chứng đều đã được bạn xác nhận là có, nên không còn kỹ năng "
    "nào cần đưa vào lộ trình. Hãy bổ sung minh chứng cho các kỹ năng đó vào CV (xem phần gợi ý "
    "sửa CV)."
)
SKIPPED_CONFIRMED_NOTE = "Không đưa vào lộ trình vì bạn đã xác nhận là có: {skills}."
STEP_NO_DOCS_NOTE = "Kho học liệu chưa có tài liệu phù hợp cho kỹ năng này."
STEP_NO_VALID_CITATION_NOTE = "Chưa có học liệu được kiểm chứng cho bước này."
STEP_MISSING_FROM_MODEL_NOTE = "Mô hình không trả về nội dung cho kỹ năng này."


# ---------------------------------------------------------------- schema Structured Output

class StepDraft(BaseModel):
    """Nội dung mô hình viết cho một kỹ năng."""

    skill: str = Field(description="Tên kỹ năng, chép đúng như trong danh sách")
    reason: str = Field(description="Vì sao cần học kỹ năng này cho vị trí, 1–2 câu")
    actions: list[str] = Field(default_factory=list, description="2–4 việc cụ thể cần làm")
    estimated_weeks: int | None = Field(
        default=None, ge=0, description="Số tuần ước tính, học bán thời gian"
    )
    resource_ids: list[str] = Field(
        default_factory=list,
        description="Mã học liệu (ví dụ TL1) lấy từ danh sách học liệu; không có thì để trống",
    )


class LearningPathDraft(BaseModel):
    """Schema Structured Output: một bước cho mỗi kỹ năng."""

    summary: str = Field(default="", description="Tóm tắt lộ trình, 1–2 câu")
    steps: list[StepDraft]


# ---------------------------------------------------------------- kết quả

@dataclass(frozen=True)
class LearningTarget:
    """Một kỹ năng cần đưa vào lộ trình, đã xác định mức ưu tiên."""

    skill: str
    level: str
    evidence: str
    alternatives: tuple[str, ...] = ()


@dataclass(frozen=True)
class LearningStep:
    """Một bước của lộ trình. `sources` chỉ chứa học liệu có trong ngữ cảnh đã truy xuất."""

    order: int
    skill: str
    level: str
    evidence: str
    reason: str
    actions: tuple[str, ...]
    estimated_weeks: int | None
    resource_ids: tuple[str, ...]
    sources: tuple[dict[str, str], ...]
    alternatives: tuple[str, ...] = ()
    note: str = ""

    @property
    def has_verified_source(self) -> bool:
        return bool(self.sources)


@dataclass(frozen=True)
class LearningPath:
    """Lộ trình học và mọi thông tin cần để kiểm chứng nguồn.

    - `sources`: học liệu đã được trích dẫn trong lộ trình (không trùng url).
    - `retrieved_sources`: mọi học liệu đã đưa vào ngữ cảnh (để đo chỉ số 6).
    - `dropped_citations`: mã học liệu mô hình trích nhưng không có trong ngữ cảnh, dạng
      "<kỹ năng>: <mã>".
    - `cross_skill_citations`: mã có trong ngữ cảnh nhưng không được truy xuất cho kỹ năng của
      bước trích nó (đã bị loại), cùng dạng "<kỹ năng>: <mã>".
    - `removed_text_urls`: số URL mô hình tự viết vào chữ và đã bị xóa.
    - `dropped_skills`: kỹ năng mô hình viết thêm mà không có trong danh sách cần học.
    - `skipped_confirmed`: kỹ năng lẽ ra vào lộ trình nhưng bị bỏ vì người dùng đã xác nhận là có.
    """

    position: str
    use_rag: bool
    steps: tuple[LearningStep, ...] = ()
    summary: str = ""
    message: str = ""
    sources: tuple[dict[str, str], ...] = ()
    retrieved_sources: tuple[dict[str, str], ...] = ()
    dropped_citations: tuple[str, ...] = ()
    cross_skill_citations: tuple[str, ...] = ()
    removed_text_urls: int = 0
    dropped_skills: tuple[str, ...] = ()
    skipped_confirmed: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        return not self.steps

    @property
    def skipped_confirmed_note(self) -> str:
        """Câu ghi kỹ năng bị bỏ vì người dùng đã xác nhận; rỗng nếu không bỏ kỹ năng nào."""
        if not self.skipped_confirmed:
            return ""
        return SKIPPED_CONFIRMED_NOTE.format(skills=", ".join(self.skipped_confirmed))

    @property
    def retrieved_urls(self) -> list[str]:
        return [source["url"] for source in self.retrieved_sources]

    def to_rows(self) -> list[dict[str, str]]:
        """Các dòng hiển thị (tiếng Việt), mỗi bước một dòng."""
        rows = []
        for step in self.steps:
            rows.append({
                "Bước": str(step.order),
                "Kỹ năng": step.skill,
                "Mức yêu cầu": LEVEL_DISPLAY[step.level],
                "Hiện trạng trong CV": EVIDENCE_DISPLAY[step.evidence],
                "Lý do": step.reason,
                "Việc cần làm": "; ".join(step.actions),
                "Thời gian ước tính": (
                    f"{step.estimated_weeks} tuần" if step.estimated_weeks is not None else ""
                ),
                "Học liệu": "; ".join(f"{s['title']} ({s['url']})" for s in step.sources),
                "Ghi chú": step.note,
            })
        return rows

    def to_markdown(self) -> str:
        """Bản Markdown để hiển thị; mọi link trong đây đều lấy từ kho học liệu."""
        lines = [f"## Lộ trình học cho vị trí {self.position}"]
        if self.message:
            lines.append(f"_{self.message}_")
        if self.summary:
            lines.append(self.summary)
        if self.skipped_confirmed:
            lines.append(f"_{self.skipped_confirmed_note}_")
        for step in self.steps:
            lines.append(
                f"### Bước {step.order}. {step.skill} "
                f"({LEVEL_DISPLAY[step.level]} — {EVIDENCE_DISPLAY[step.evidence]})"
            )
            if step.reason:
                lines.append(step.reason)
            if step.alternatives:
                lines.append("JD chấp nhận thay bằng: " + ", ".join(step.alternatives) + ".")
            lines.extend(f"- {action}" for action in step.actions)
            if step.estimated_weeks is not None:
                lines.append(f"Thời gian ước tính: {step.estimated_weeks} tuần.")
            if step.sources:
                lines.append("Học liệu:")
                lines.extend(
                    f"- [{s['title']}]({s['url']}) — {s['publisher']}" for s in step.sources
                )
            elif step.note:
                lines.append(f"_{step.note}_")
        return "\n\n".join(lines)


# ---------------------------------------------------------------- chọn và sắp kỹ năng

def _target_level(item: GapItem) -> str:
    # Trọng số của nhóm là trọng số lớn nhất trong nhóm, nên nhóm có thành viên bắt buộc
    # được coi là bắt buộc dù thành viên được tính chỉ là ưu tiên.
    return "required" if item.weight >= LEVEL_WEIGHTS["required"] else item.requirement.level


def select_targets(
    gap_report: GapReport,
    prerequisites: Mapping[str, Iterable[str]] | None = None,
    confirmed: Iterable[str] = (),
) -> list[LearningTarget]:
    """Các kỹ năng cần học, đã sắp thứ tự (xem docstring module). Không gọi mô hình.

    `confirmed`: tên kỹ năng đã xác nhận (đã chuẩn hóa); so theo match_key. Kỹ năng đã xác nhận
    và mọi nhóm "chọn một" có thành viên đã xác nhận bị bỏ.
    """
    confirmed_keys = {match_key(skill) for skill in confirmed}
    group_members: dict[str, list[str]] = {}
    confirmed_groups: set[str] = set()
    for item in gap_report.items:
        group = item.requirement.group
        if group:
            group_members.setdefault(group, []).append(item.requirement.canonical)
            if match_key(item.requirement.canonical) in confirmed_keys:
                confirmed_groups.add(group)

    candidates: list[tuple[tuple[int, int, int], LearningTarget]] = []
    for index, item in enumerate(gap_report.items):
        if not item.counted or item.evidence.evidence not in TARGET_EVIDENCE:
            continue
        skill = item.requirement.canonical
        if match_key(skill) in confirmed_keys or (item.requirement.group or "") in confirmed_groups:
            continue
        level = _target_level(item)
        alternatives = tuple(
            other for other in group_members.get(item.requirement.group or "", []) if other != skill
        )
        key = (0 if level == "required" else 1, TARGET_EVIDENCE.index(item.evidence.evidence), index)
        candidates.append((key, LearningTarget(skill, level, item.evidence.evidence, alternatives)))
    ordered = [target for _, target in sorted(candidates, key=lambda pair: pair[0])]
    if prerequisites:
        ordered = _apply_prerequisites(ordered, prerequisites)
    return ordered


def _apply_prerequisites(
    targets: list[LearningTarget], prerequisites: Mapping[str, Iterable[str]]
) -> list[LearningTarget]:
    """Duyệt theo thứ tự ưu tiên; trước khi xếp một kỹ năng thì xếp các tiên quyết của nó
    (cũng đang nằm trong lộ trình) ngay trước nó. Chỉ xét tiên quyết trực tiếp giữa các kỹ năng
    trong lộ trình; gặp vòng thì bỏ qua cạnh tạo vòng."""
    by_skill = {target.skill: target for target in targets}
    rank = {target.skill: index for index, target in enumerate(targets)}
    placed: set[str] = set()
    visiting: set[str] = set()
    result: list[LearningTarget] = []

    def place(skill: str) -> None:
        if skill in placed or skill in visiting:
            return
        visiting.add(skill)
        needed = sorted(
            {p for p in prerequisites.get(skill, ()) if p in by_skill and p != skill},
            key=rank.__getitem__,
        )
        for prerequisite in needed:
            place(prerequisite)
        visiting.discard(skill)
        placed.add(skill)
        result.append(by_skill[skill])

    for target in targets:
        place(target.skill)
    return result


# ---------------------------------------------------------------- truy xuất

@dataclass
class _Context:
    """Học liệu đã truy xuất, gán mã TL1, TL2, ... theo thứ tự xuất hiện, không trùng url."""

    docs: dict[str, RetrievedDoc] = field(default_factory=dict)
    by_skill: dict[str, list[str]] = field(default_factory=dict)
    _id_by_url: dict[str, str] = field(default_factory=dict)

    def add(self, skill: str, doc: RetrievedDoc) -> None:
        resource_id = self._id_by_url.get(doc.url)
        if resource_id is None:
            resource_id = f"{RESOURCE_ID_PREFIX}{len(self.docs) + 1}"
            self._id_by_url[doc.url] = resource_id
            self.docs[resource_id] = doc
        ids = self.by_skill.setdefault(skill, [])
        if resource_id not in ids:
            ids.append(resource_id)


def retrieval_query(skill: str) -> str:
    """Câu truy vấn cho một kỹ năng; vị trí và kỹ năng đã lọc bằng siêu dữ liệu."""
    return f"Tài liệu học {skill}"


def _retrieve(
    targets: Sequence[LearningTarget],
    position: str,
    level: str | Sequence[str] | None,
    language: str | Sequence[str] | None,
    k: int,
    collection: Any,
) -> _Context:
    context = _Context()
    for target in targets:
        result = retriever.retrieve_context(
            retrieval_query(target.skill), use_rag=True, position=position,
            skills=[target.skill], level=level, language=language, k=k, collection=collection,
        )
        context.by_skill.setdefault(target.skill, [])
        for doc in result.docs:
            context.add(target.skill, doc)
    return context


# ---------------------------------------------------------------- prompt

def _doc_block(resource_id: str, doc: RetrievedDoc, skills: Sequence[str]) -> str:
    """Mô tả một học liệu cho prompt: không có link (link do code gắn sau)."""
    meta = doc.metadata
    parts = [f"[{resource_id}] {doc.title} — {doc.publisher}"]
    parts.append(f"Dạy: {', '.join(doc.skills) or ', '.join(skills)}")
    level = meta.get("level")
    if level:
        parts.append(f"Mức độ: {LEARNING_LEVEL_DISPLAY.get(level, level)}")
    if meta.get("duration_hours") is not None:
        parts.append(f"Thời lượng: {float(meta['duration_hours']):g} giờ")
    if meta.get("language"):
        parts.append(f"Ngôn ngữ: {meta['language']}")
    summary = _summary_from_document(doc.document)
    if summary:
        parts.append(f"Tóm tắt: {summary}")
    return "\n".join(parts)


def _summary_from_document(document: str) -> str:
    for line in (document or "").splitlines():
        if line.startswith("Tóm tắt:"):
            return line.removeprefix("Tóm tắt:").strip()
    return ""


def build_prompt(
    position: str, targets: Sequence[LearningTarget], context: _Context | None
) -> str:
    """Prompt lập lộ trình. `context` None là cấu hình không RAG."""
    skill_lines = []
    for number, target in enumerate(targets, start=1):
        status = (
            "CV chưa nhắc tới" if target.evidence == "missing"
            else "CV mới liệt kê tên, chưa có minh chứng đã sử dụng"
        )
        line = f"{number}. {target.skill} — {LEVEL_DISPLAY[target.level]} — {status}"
        if target.alternatives:
            line += f" (JD chấp nhận thay bằng: {', '.join(target.alternatives)})"
        if context is not None and context.docs:
            allowed = context.by_skill.get(target.skill, [])
            line += f" — mã học liệu được dùng: {', '.join(allowed) if allowed else 'không có'}"
        skill_lines.append(line)

    rules = (
        f"[{PROMPT_VERSION}]\n"
        f"Bạn là cố vấn học tập, lập lộ trình học cho một người muốn ứng tuyển vị trí {position}.\n"
        "Danh sách kỹ năng cần bổ sung dưới đây đã được sắp theo thứ tự ưu tiên.\n"
        "Quy tắc:\n"
        "- Viết đúng một bước cho mỗi kỹ năng trong danh sách, chép đúng tên kỹ năng.\n"
        "- Chỉ nói về các kỹ năng trong danh sách. Không thêm kỹ năng khác, không nhận xét "
        "người dùng đã có kỹ năng nào.\n"
        "- Không khẳng định người dùng có kinh nghiệm hay đã thành thạo bất cứ thứ gì. Với "
        "kỹ năng 'CV mới liệt kê tên', gợi ý cách tạo minh chứng sử dụng (ví dụ một dự án nhỏ), "
        "không suy ra trình độ hiện tại.\n"
        "- reason: 1–2 câu, vì sao kỹ năng cần cho vị trí. actions: 2–4 việc cụ thể, làm được. "
        "estimated_weeks: số tuần ước tính nếu học bán thời gian.\n"
        "- Không viết bất kỳ link hay URL nào trong mọi trường.\n"
    )
    if context is None:
        resources = (
            "Không có danh sách học liệu. Để resource_ids trống cho mọi bước.\n"
        )
    elif not context.docs:
        resources = (
            "Danh sách học liệu: trống. Để resource_ids trống cho mọi bước.\n"
        )
    else:
        blocks = []
        for resource_id, doc in context.docs.items():
            skills = [s for s, ids in context.by_skill.items() if resource_id in ids]
            blocks.append(_doc_block(resource_id, doc, skills))
        resources = (
            "- resource_ids: CHỈ dùng các mã ghi ở mục 'mã học liệu được dùng' của chính kỹ "
            f"năng đó (ví dụ {RESOURCE_ID_PREFIX}1); mã của kỹ năng khác sẽ bị loại. Kỹ năng "
            "ghi 'không có' thì để trống, không tự nghĩ ra học liệu khác.\n\n"
            "Danh sách học liệu:\n" + "\n\n".join(blocks) + "\n"
        )
    return f"{rules}{resources}\nKỹ năng cần bổ sung:\n" + "\n".join(skill_lines)


# ---------------------------------------------------------------- hậu kiểm

def _strip_urls(text: str) -> tuple[str, int]:
    """Xóa mọi URL mô hình tự viết; trả về chữ đã làm sạch và số URL đã xóa."""
    removed = 0
    urls = extract_urls(text)
    while urls:
        for url in urls:
            removed += text.count(url)
            text = text.replace(url, "")
        urls = extract_urls(text)
    if removed:
        text = " ".join(text.split())
    return text.strip(), removed


@dataclass
class _Assembled:
    steps: list[LearningStep]
    summary: str
    dropped_citations: list[str]
    cross_skill_citations: list[str]
    removed_text_urls: int
    dropped_skills: list[str]


def _assemble(
    targets: Sequence[LearningTarget],
    draft: LearningPathDraft,
    context: _Context | None,
) -> _Assembled:
    drafts: dict[str, StepDraft] = {}
    target_keys = {match_key(target.skill) for target in targets}
    dropped_skills: list[str] = []
    for step in draft.steps:
        key = match_key(step.skill)
        if key not in target_keys:
            dropped_skills.append(step.skill)
            continue
        drafts.setdefault(key, step)

    summary, removed_urls = _strip_urls(draft.summary)
    dropped_citations: list[str] = []
    cross_skill_citations: list[str] = []
    steps: list[LearningStep] = []
    for order, target in enumerate(targets, start=1):
        step_draft = drafts.get(match_key(target.skill))
        if step_draft is None:
            steps.append(LearningStep(
                order=order, skill=target.skill, level=target.level, evidence=target.evidence,
                reason="", actions=(), estimated_weeks=None, resource_ids=(), sources=(),
                alternatives=target.alternatives, note=STEP_MISSING_FROM_MODEL_NOTE,
            ))
            continue

        reason, removed = _strip_urls(step_draft.reason)
        removed_urls += removed
        actions: list[str] = []
        for action in step_draft.actions:
            clean, removed = _strip_urls(action)
            removed_urls += removed
            if clean:
                actions.append(clean)

        # Chỉ học liệu truy xuất cho chính kỹ năng này; học liệu trùng url truy xuất cho nhiều
        # kỹ năng có chung một mã và mã đó nằm trong by_skill của từng kỹ năng.
        allowed_ids = set(context.by_skill.get(target.skill, ())) if context is not None else set()
        valid_ids: list[str] = []
        for raw_id in step_draft.resource_ids:
            resource_id = raw_id.strip().strip("[]").upper()
            if context is None or resource_id not in context.docs:
                dropped_citations.append(f"{target.skill}: {raw_id}")
            elif resource_id not in allowed_ids:
                cross_skill_citations.append(f"{target.skill}: {raw_id}")
            elif resource_id not in valid_ids:
                valid_ids.append(resource_id)
        sources = tuple(context.docs[i].as_source() for i in valid_ids) if context else ()

        note = ""
        if context is not None and not sources:
            note = STEP_NO_DOCS_NOTE if not context.by_skill.get(target.skill) else (
                STEP_NO_VALID_CITATION_NOTE
            )
        steps.append(LearningStep(
            order=order, skill=target.skill, level=target.level, evidence=target.evidence,
            reason=reason, actions=tuple(actions), estimated_weeks=step_draft.estimated_weeks,
            resource_ids=tuple(valid_ids), sources=sources,
            alternatives=target.alternatives, note=note,
        ))
    return _Assembled(
        steps, summary, dropped_citations, cross_skill_citations, removed_urls, dropped_skills
    )


def _unique_sources(steps: Iterable[LearningStep]) -> tuple[dict[str, str], ...]:
    seen: set[str] = set()
    sources: list[dict[str, str]] = []
    for step in steps:
        for source in step.sources:
            if source["url"] not in seen:
                seen.add(source["url"])
                sources.append(source)
    return tuple(sources)


# ---------------------------------------------------------------- hàm chính

def build_learning_path(
    gap_report: GapReport,
    position: str,
    use_rag: bool = True,
    level: str | Sequence[str] | None = None,
    language: str | Sequence[str] | None = None,
    prerequisites: Mapping[str, Iterable[str]] | None = None,
    docs_per_skill: int | None = None,
    collection: Any = None,
    confirmed_skills: Iterable[str] = (),
    taxonomy: SkillTaxonomy | None = None,
) -> LearningPath:
    """Lập lộ trình học cho các kỹ năng còn thiếu trong `gap_report` (xem docstring module).

    `position` là mã vị trí (backend, data_analyst, ...) dùng để lọc học liệu. `level`,
    `language` lọc thêm theo siêu dữ liệu học liệu. Không có kỹ năng nào cần học thì trả lộ
    trình rỗng và không gọi mô hình. `confirmed_skills`: kỹ năng người dùng tự xác nhận là có,
    bị loại khỏi lộ trình; `taxonomy` dùng để chuẩn hóa tên các kỹ năng này. Kho chưa nạp
    thì store.KnowledgeBaseError được báo lên, không âm thầm chuyển sang chế độ không RAG.
    """
    if not position or not position.strip():
        raise ValueError("Thiếu mã vị trí")
    k = config.LEARNING_PATH_DOCS_PER_SKILL if docs_per_skill is None else docs_per_skill
    metadata: dict[str, Any] = {
        "prompt_version": PROMPT_VERSION,
        **llm.model_metadata(),
        "use_rag": use_rag,
        "docs_per_skill": k if use_rag else 0,
        "level": level,
        "language": language,
    }

    confirmed = normalize_confirmed_skills(confirmed_skills, taxonomy)
    targets = select_targets(gap_report, prerequisites, confirmed)
    kept = {target.skill for target in targets}
    skipped = tuple(
        target.skill for target in select_targets(gap_report) if target.skill not in kept
    ) if confirmed else ()
    metadata["n_confirmed_skills"] = len(confirmed)
    metadata["n_skipped_confirmed"] = len(skipped)
    metadata["n_targets"] = len(targets)
    if not targets:
        if not gap_report.items:
            message = NO_REQUIREMENTS_MESSAGE
        else:
            message = ALL_CONFIRMED_MESSAGE if skipped else NOTHING_TO_LEARN_MESSAGE
        return LearningPath(
            position=position, use_rag=use_rag, message=message, skipped_confirmed=skipped,
            metadata=metadata,
        )

    context = _retrieve(targets, position, level, language, k, collection) if use_rag else None
    draft = llm.invoke_structured(
        build_prompt(position, targets, context), LearningPathDraft, CACHE_NAMESPACE
    )
    assembled = _assemble(targets, draft, context)

    if context is None:
        message = NO_RAG_MESSAGE
    elif not context.docs:
        message = NO_DOCS_MESSAGE
    else:
        message = ""
    return LearningPath(
        position=position,
        use_rag=use_rag,
        steps=tuple(assembled.steps),
        summary=assembled.summary,
        message=message,
        sources=_unique_sources(assembled.steps),
        retrieved_sources=tuple(doc.as_source() for doc in context.docs.values()) if context else (),
        dropped_citations=tuple(assembled.dropped_citations),
        cross_skill_citations=tuple(assembled.cross_skill_citations),
        removed_text_urls=assembled.removed_text_urls,
        dropped_skills=tuple(assembled.dropped_skills),
        skipped_confirmed=skipped,
        metadata=metadata,
    )
