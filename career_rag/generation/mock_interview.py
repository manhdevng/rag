"""Phỏng vấn mô phỏng bằng văn bản theo JD đã chọn (roadmap tuần 8, chỉ số 9).

Hai bước, đều là hàm thuần; trạng thái phiên là dataclass bất biến (InterviewSession) để
Streamlit giữ trong st.session_state ở tuần 9:

1. start_interview(gap_report, position, n_questions) → InterviewSession có bộ câu hỏi.
2. submit_answer(session, answer) → (phiên mới, AnswerFeedback) cho câu đang hỏi.

Chọn kỹ năng để hỏi (tất định, plan_targets, không hỏi mô hình):
- Chỉ kỹ năng đang được tính trong bảng khoảng cách (nhóm "chọn một" chỉ hỏi thành viên được
  tính). Bắt buộc trước ưu tiên.
- Trong cùng một mức, xen kẽ ba nhóm minh chứng theo thứ tự evidenced → partial → missing,
  rồi theo thứ tự trong JD. Như vậy vài câu đầu đã có cả câu về kinh nghiệm CV thể hiện và
  câu về kỹ năng còn yếu/thiếu để người dùng chuẩn bị.
- Nếu đã cắt theo `n_questions` mà không còn câu nào về kỹ năng partial/missing trong khi JD có
  những kỹ năng đó, câu cuối được thay bằng kỹ năng partial/missing đầu tiên.
- Dạng câu hỏi theo nhãn minh chứng: evidenced → kể lại trải nghiệm đã dùng; partial → hiểu
  biết và cách áp dụng; missing → kiến thức nền và cách tiếp cận, KHÔNG giả định đã dùng.
- Kỹ năng người dùng tự xác nhận là có (`confirmed_skills`, bước 3 trên giao diện; quyết định
  12/12/2026) mà CV chưa có minh chứng (`missing`/`partial`) không còn bị coi là "chưa có":
  * Khi xếp thứ tự, nó được xếp vào nhóm `partial` (CV có tín hiệu nhưng chưa có minh chứng
    dùng), và vẫn tính là kỹ năng "yếu" cho luật thay câu cuối ở trên, vì CV vẫn chưa chứng
    minh được nó — đây đúng là kỹ năng người dùng cần chuẩn bị trả lời.
  * Dạng câu hỏi riêng `proof` (chứng minh): hỏi người dùng mô tả một tình huống cụ thể đã dùng
    kỹ năng để chứng minh điều họ xác nhận; không hỏi kiến thức nền nữa, và mô hình không được
    tự nêu dự án hay kết quả thay người dùng.
  * Nhóm "chọn một": nếu thành viên được tính chưa có minh chứng mà một thành viên khác của
    nhóm đã được xác nhận, câu hỏi chuyển sang thành viên đã xác nhận (nhóm được coi là đáp ứng
    bởi thành viên đó, giống lộ trình học).
  * `evidence` của câu hỏi vẫn giữ đúng nhãn của CV (missing/partial) để hiển thị trung thực;
    cờ `confirmed` cho biết người dùng đã xác nhận. Kỹ năng đã `evidenced` không đổi gì.
  Tên được chuẩn hóa bằng normalizer.normalize_confirmed_skills (cùng hàm với gợi ý sửa CV).
  Mặc định rỗng: hành vi như trước.
Mô hình chỉ viết câu chữ của từng câu hỏi; kỹ năng mô hình trả thêm bị bỏ, kỹ năng mô hình bỏ
sót thì dùng câu hỏi mẫu do code sinh, nên số câu hỏi luôn đúng như kế hoạch.

Nhận xét câu trả lời:
- Ba tiêu chí cố định, chỉ nhận xét định tính: đúng trọng tâm, cụ thể, có ví dụ. Thêm điểm
  mạnh (mỗi điểm mạnh phải trích nguyên văn một đoạn của chính câu trả lời, không có thì bỏ),
  gợi ý cải thiện, và khung trả lời gợi ý có chỗ trống [...] để người dùng tự điền.
- KHÔNG chấm điểm, không kết luận tuyển/không tuyển, không xếp hạng. Câu nào trong nhận xét
  có dạng điểm số ("7/10") hoặc kết luận tuyển dụng bị xóa và đếm ở `removed_verdicts`.
- Không khẳng định người dùng có kinh nghiệm họ không nêu: prompt cấm; điểm mạnh phải có trích
  dẫn từ câu trả lời; khung trả lời có con số không có trong câu trả lời thì bị bỏ (con số bịa
  là dấu hiệu "điền hộ" kinh nghiệm).
- Câu trả lời rỗng thì không gọi mô hình.

Nguồn (quyết định): học liệu KHÔNG được đưa cho mô hình làm "đáp án tham chiếu" khi nhận xét,
vì kho chỉ có siêu dữ liệu và tóm tắt khóa học do sinh viên viết, không phải đáp án phỏng vấn;
dùng làm căn cứ chấm sẽ khiến nhận xét bám vào tóm tắt khóa học. Thay vào đó, khi bắt đầu phiên,
mỗi câu hỏi được truy xuất tối đa config.INTERVIEW_DOCS_PER_QUESTION học liệu cho chính kỹ năng
của câu (lọc theo vị trí và kỹ năng, như learning_path) và gắn kèm làm "học liệu tham khảo";
tên và link do code lấy từ kho, mô hình không thấy. Tắt bằng attach_resources=False.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Literal

from pydantic import BaseModel, Field

from career_rag import config, llm
from career_rag.matching.cv_sections import normalize_text, quote_in_text
from career_rag.matching.gap import GapItem, GapReport
from career_rag.matching.normalizer import SkillTaxonomy, match_key, normalize_confirmed_skills
from career_rag.matching.schema import EVIDENCE_DISPLAY, LEVEL_DISPLAY
from career_rag.rag import retriever
from career_rag.rag.citations import extract_urls

# v2 (12/12/2026): thêm dạng câu hỏi `proof` cho kỹ năng người dùng tự xác nhận, và dòng
# "người dùng tự xác nhận có" trong prompt nhận xét.
QUESTIONS_PROMPT_VERSION = "interview-questions-v2"
FEEDBACK_PROMPT_VERSION = "interview-feedback-v2"
QUESTIONS_CACHE_NAMESPACE = "interview_questions"
FEEDBACK_CACHE_NAMESPACE = "interview_feedback"

EVIDENCE_ORDER: tuple[str, ...] = ("evidenced", "partial", "missing")

# Dạng câu hỏi theo nhãn minh chứng.
QUESTION_KINDS: dict[str, str] = {
    "evidenced": "experience",
    "partial": "application",
    "missing": "foundation",
}
# Dạng câu hỏi cho kỹ năng người dùng tự xác nhận mà CV chưa có minh chứng.
PROOF_KIND = "proof"
QUESTION_KIND_DISPLAY: dict[str, str] = {
    "experience": "Kinh nghiệm đã có trong CV",
    "application": "Hiểu biết và cách áp dụng",
    "foundation": "Kiến thức nền, cách tiếp cận",
    PROOF_KIND: "Chứng minh kỹ năng bạn đã xác nhận",
}
_KIND_INSTRUCTIONS: dict[str, str] = {
    "experience": "CV có minh chứng đã dùng; hỏi người dùng kể lại một tình huống cụ thể đã dùng kỹ năng này",
    "application": "CV mới liệt kê tên; hỏi hiểu biết và cách áp dụng, không giả định đã dùng trong dự án",
    "foundation": "CV chưa nhắc tới; hỏi kiến thức nền hoặc cách tiếp cận, KHÔNG giả định đã dùng",
    PROOF_KIND: (
        "người dùng tự xác nhận có kỹ năng này nhưng CV chưa có minh chứng; hỏi người dùng mô tả "
        "một tình huống cụ thể đã dùng để chứng minh, KHÔNG tự nêu dự án hay kết quả thay họ"
    ),
}
_FALLBACK_QUESTIONS: dict[str, str] = {
    "experience": "Hãy kể về một tình huống cụ thể bạn đã dùng {skill}: bối cảnh, việc bạn làm và kết quả.",
    "application": "{skill} dùng để giải quyết vấn đề gì? Bạn sẽ áp dụng nó thế nào trong công việc ở vị trí này?",
    "foundation": "Bạn hiểu {skill} là gì và vì sao vị trí này cần nó? Nếu cần dùng ngay, bạn sẽ bắt đầu từ đâu?",
    PROOF_KIND: (
        "Bạn cho biết mình có kỹ năng {skill} dù CV chưa thể hiện rõ. Hãy kể một tình huống cụ "
        "thể bạn đã dùng nó: bối cảnh, việc bạn làm và kết quả."
    ),
}

CRITERIA: tuple[str, ...] = ("relevance", "specificity", "example")
CRITERIA_DISPLAY: dict[str, str] = {
    "relevance": "Đúng trọng tâm",
    "specificity": "Cụ thể",
    "example": "Có ví dụ",
}
CRITERION_MISSING_NOTE = "Chưa có nhận xét cho tiêu chí này."

NO_REQUIREMENTS_MESSAGE = "JD chưa có yêu cầu kỹ năng nào nên chưa tạo được câu hỏi phỏng vấn."
EMPTY_ANSWER_MESSAGE = "Bạn chưa nhập câu trả lời nên chưa có nhận xét."
NO_RESOURCES_NOTE = "Kho chưa có học liệu tham khảo cho kỹ năng này."
FINISHED_MESSAGE = "Đã hết câu hỏi của phiên phỏng vấn."
FEEDBACK_DISCLAIMER = (
    "Nhận xét chỉ để bạn luyện tập, không phải điểm số hay kết luận tuyển dụng."
)

# Dấu hiệu chấm điểm hoặc kết luận tuyển dụng trong nhận xét (đã casefold).
_VERDICT_RE = re.compile(
    r"\d+(?:[.,]\d+)?\s*/\s*(?:5|10|100)(?!\d)"
    r"|\b(?:điểm số|chấm điểm|cho điểm|đạt điểm|xếp hạng|xếp loại)\b"
    r"|\b(?:nên|không nên|sẽ|sẽ không|được|không được|đủ điều kiện|trúng)\s+tuyển\b"
    r"|\b(?:đậu|trượt|đỗ|rớt)\s+(?:phỏng vấn|vòng)\b|\bloại ứng viên\b"
    r"|\b(?:hire|hired|reject|rejected|pass the interview|fail the interview|rank|ranking|score)\b"
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
_PLACEHOLDER_RE = re.compile(r"\[[^\[\]]*\]")


# ---------------------------------------------------------------- schema Structured Output

class QuestionDraft(BaseModel):
    skill: str = Field(description="Tên kỹ năng, chép đúng như trong danh sách")
    question: str = Field(description="Câu hỏi phỏng vấn, 1–2 câu, tiếng Việt")


class QuestionDraftList(BaseModel):
    """Schema Structured Output: một câu hỏi cho mỗi kỹ năng."""

    questions: list[QuestionDraft]


class CriterionComment(BaseModel):
    criterion: Literal["relevance", "specificity", "example"]
    comment: str = Field(description="Nhận xét định tính 1–2 câu, không cho điểm")


class StrengthDraft(BaseModel):
    quote: str = Field(description="Đoạn chép NGUYÊN VĂN từ câu trả lời của người dùng")
    comment: str = Field(description="Vì sao đoạn này tốt, 1 câu")


class FeedbackDraft(BaseModel):
    """Schema Structured Output: nhận xét một câu trả lời."""

    criteria: list[CriterionComment]
    strengths: list[StrengthDraft] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list, description="2–4 gợi ý cải thiện")
    answer_outline: list[str] = Field(
        default_factory=list,
        description="Khung trả lời gợi ý, mỗi ý một dòng, dùng chỗ trống [...] cho chi tiết người dùng tự điền",
    )


# ---------------------------------------------------------------- kết quả, trạng thái phiên

@dataclass(frozen=True)
class QuestionTarget:
    """Một kỹ năng sẽ hỏi. `evidence` là nhãn của CV; `confirmed`: người dùng tự xác nhận có."""

    skill: str
    level: str
    evidence: str
    confirmed: bool = False

    @property
    def kind(self) -> str:
        if self.confirmed and self.evidence != "evidenced":
            return PROOF_KIND
        return QUESTION_KINDS[self.evidence]

    @property
    def planning_evidence(self) -> str:
        """Nhãn dùng khi xếp thứ tự: kỹ năng đã xác nhận mà chưa có minh chứng tính là partial."""
        if self.confirmed and self.evidence != "evidenced":
            return "partial"
        return self.evidence


@dataclass(frozen=True)
class InterviewQuestion:
    """Một câu hỏi. `sources`: học liệu tham khảo cho kỹ năng (tên, nhà phát hành, link từ kho)."""

    index: int
    skill: str
    level: str
    evidence: str
    kind: str
    text: str
    from_model: bool = True
    sources: tuple[dict[str, str], ...] = ()
    note: str = ""
    confirmed: bool = False


@dataclass(frozen=True)
class AnswerFeedback:
    """Nhận xét một câu trả lời; chỉ định tính, không có điểm số.

    - `criteria`: (mã tiêu chí, tên hiển thị, nhận xét), đúng thứ tự CRITERIA.
    - `strengths`: (đoạn trích từ câu trả lời, nhận xét); chỉ giữ đoạn trích có thật.
    - `removed_verdicts`: số câu bị xóa vì có dạng điểm số hay kết luận tuyển dụng.
    - `dropped_strengths`: số điểm mạnh bị bỏ vì đoạn trích không có trong câu trả lời.
    - `outline_dropped`: khung trả lời bị bỏ vì chứa con số không có trong câu trả lời.
    """

    question_index: int
    criteria: tuple[tuple[str, str, str], ...] = ()
    strengths: tuple[tuple[str, str], ...] = ()
    improvements: tuple[str, ...] = ()
    answer_outline: tuple[str, ...] = ()
    sources: tuple[dict[str, str], ...] = ()
    message: str = ""
    removed_verdicts: int = 0
    removed_urls: int = 0
    dropped_strengths: int = 0
    outline_dropped: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_markdown(self) -> str:
        lines = []
        if self.message:
            lines.append(f"_{self.message}_")
        for _, label, comment in self.criteria:
            lines.append(f"- **{label}:** {comment}")
        if self.strengths:
            lines.append("Điểm tốt:")
            lines.extend(f"- \"{quote}\": {comment}" for quote, comment in self.strengths)
        if self.improvements:
            lines.append("Gợi ý cải thiện:")
            lines.extend(f"- {item}" for item in self.improvements)
        if self.answer_outline:
            lines.append("Khung trả lời gợi ý (thay [...] bằng trải nghiệm thật của bạn):")
            lines.extend(f"- {item}" for item in self.answer_outline)
        if self.sources:
            lines.append("Học liệu tham khảo:")
            lines.extend(f"- [{s['title']}]({s['url']}) — {s['publisher']}" for s in self.sources)
        lines.append(f"_{FEEDBACK_DISCLAIMER}_")
        return "\n\n".join(lines)


@dataclass(frozen=True)
class InterviewTurn:
    question_index: int
    answer: str
    feedback: AnswerFeedback


@dataclass(frozen=True)
class InterviewSession:
    """Trạng thái một phiên phỏng vấn; mọi hàm trả phiên MỚI, không sửa phiên cũ."""

    position: str
    questions: tuple[InterviewQuestion, ...] = ()
    turns: tuple[InterviewTurn, ...] = ()
    message: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def answered(self) -> set[int]:
        return {turn.question_index for turn in self.turns}

    @property
    def next_index(self) -> int | None:
        """Câu hỏi đầu tiên chưa trả lời; None nếu đã hết."""
        answered = self.answered
        for question in self.questions:
            if question.index not in answered:
                return question.index
        return None

    @property
    def is_finished(self) -> bool:
        return self.next_index is None

    @property
    def current_question(self) -> InterviewQuestion | None:
        index = self.next_index
        return None if index is None else self.questions[index]

    @property
    def sources(self) -> tuple[dict[str, str], ...]:
        """Mọi học liệu tham khảo của phiên, không trùng url."""
        seen: set[str] = set()
        result: list[dict[str, str]] = []
        for question in self.questions:
            for source in question.sources:
                if source["url"] not in seen:
                    seen.add(source["url"])
                    result.append(source)
        return tuple(result)


# ---------------------------------------------------------------- chọn kỹ năng để hỏi

def _interleave(targets: Sequence[QuestionTarget]) -> list[QuestionTarget]:
    buckets = {
        label: [t for t in targets if t.planning_evidence == label] for label in EVIDENCE_ORDER
    }
    result: list[QuestionTarget] = []
    while any(buckets.values()):
        for label in EVIDENCE_ORDER:
            if buckets[label]:
                result.append(buckets[label].pop(0))
    return result


def _to_targets(gap_report: GapReport, confirmed: Iterable[str]) -> list[QuestionTarget]:
    """Một QuestionTarget cho mỗi kỹ năng đang được tính, theo thứ tự JD.

    Nhóm "chọn một" mà thành viên được tính chưa có minh chứng và có thành viên khác đã xác
    nhận: hỏi thành viên đã xác nhận (đầu tiên theo thứ tự JD) thay cho thành viên được tính.
    """
    confirmed_keys = {match_key(skill) for skill in confirmed}
    confirmed_in_group: dict[str, GapItem] = {}
    for item in gap_report.items:
        group = item.requirement.group
        if group and match_key(item.requirement.canonical) in confirmed_keys:
            confirmed_in_group.setdefault(group, item)
    targets: list[QuestionTarget] = []
    for item in gap_report.items:
        if not item.counted:
            continue
        if (
            item.evidence.evidence != "evidenced"
            and match_key(item.requirement.canonical) not in confirmed_keys
            and item.requirement.group in confirmed_in_group
        ):
            item = confirmed_in_group[item.requirement.group]
        targets.append(QuestionTarget(
            item.requirement.canonical, item.requirement.level, item.evidence.evidence,
            confirmed=(
                item.evidence.evidence != "evidenced"
                and match_key(item.requirement.canonical) in confirmed_keys
            ),
        ))
    return targets


def plan_targets(
    gap_report: GapReport, n_questions: int, confirmed: Iterable[str] = ()
) -> list[QuestionTarget]:
    """Kỹ năng sẽ hỏi, theo thứ tự (xem docstring module). Không gọi mô hình.

    `confirmed`: tên kỹ năng người dùng đã xác nhận (đã chuẩn hóa); so theo match_key.
    """
    if n_questions < 1:
        raise ValueError("Số câu hỏi phải từ 1 trở lên")
    counted = _to_targets(gap_report, confirmed)
    ordered = (
        _interleave([t for t in counted if t.level == "required"])
        + _interleave([t for t in counted if t.level == "preferred"])
    )
    chosen = ordered[:n_questions]
    weak = [t for t in ordered if t.planning_evidence != "evidenced"]
    if weak and chosen and all(t.planning_evidence == "evidenced" for t in chosen):
        chosen[-1] = weak[0]
    return chosen


# ---------------------------------------------------------------- tiện ích hậu kiểm

def _strip_urls(text: str) -> tuple[str, int]:
    removed = 0
    for url in extract_urls(text):
        removed += text.count(url)
        text = text.replace(url, "")
    return (" ".join(text.split()) if removed else text.strip()), removed


def _remove_verdicts(text: str) -> tuple[str, int]:
    """Xóa các câu có dạng điểm số hoặc kết luận tuyển dụng; trả về (chữ còn lại, số câu bị xóa)."""
    kept: list[str] = []
    removed = 0
    for sentence in _SENTENCE_SPLIT_RE.split(text.strip()):
        if _VERDICT_RE.search(sentence.casefold()):
            removed += 1
        elif sentence:
            kept.append(sentence)
    return " ".join(kept), removed


def has_verdict(text: str) -> bool:
    """True nếu văn bản có dạng điểm số hay kết luận tuyển dụng (dùng cho test và đo)."""
    return bool(_VERDICT_RE.search(normalize_text(text).casefold()))


@dataclass
class _Cleaner:
    removed_verdicts: int = 0
    removed_urls: int = 0

    def __call__(self, text: str) -> str:
        text, urls = _strip_urls(normalize_text(text))
        text, verdicts = _remove_verdicts(text)
        self.removed_urls += urls
        self.removed_verdicts += verdicts
        return text


# ---------------------------------------------------------------- bước 1: câu hỏi

def build_questions_prompt(position: str, targets: Sequence[QuestionTarget]) -> str:
    """Prompt sinh câu hỏi; không chứa nội dung CV, chỉ tên kỹ năng, mức, nhãn minh chứng và
    việc người dùng đã tự xác nhận hay chưa."""
    lines = [
        f"{number}. {t.skill} — {LEVEL_DISPLAY[t.level]} — {EVIDENCE_DISPLAY[t.evidence]} — "
        f"{_KIND_INSTRUCTIONS[t.kind]}"
        for number, t in enumerate(targets, start=1)
    ]
    return (
        f"[{QUESTIONS_PROMPT_VERSION}]\n"
        f"Bạn là người phỏng vấn thử cho vị trí {position}, giúp ứng viên luyện tập.\n"
        "Viết đúng một câu hỏi cho mỗi kỹ năng trong danh sách, chép đúng tên kỹ năng.\n"
        "Quy tắc:\n"
        "- Câu hỏi bằng tiếng Việt, 1–2 câu, hỏi một ý, trả lời được bằng văn bản trong vài phút.\n"
        "- Làm theo hướng dẫn dạng câu hỏi ghi ở cuối mỗi dòng. Không khẳng định ứng viên đã "
        "làm gì ngoài điều được ghi.\n"
        "- Không thêm kỹ năng ngoài danh sách. Không viết link.\n\n"
        "Danh sách kỹ năng:\n" + "\n".join(lines)
    )


def _attach_sources(
    target: QuestionTarget, position: str, k: int, collection: Any
) -> tuple[tuple[dict[str, str], ...], str]:
    result = retriever.retrieve_context(
        f"Tài liệu học {target.skill}", use_rag=True, position=position,
        skills=[target.skill], k=k, collection=collection,
    )
    sources = tuple(doc.as_source() for doc in result.docs[:k])
    return sources, "" if sources else NO_RESOURCES_NOTE


def start_interview(
    gap_report: GapReport,
    position: str,
    n_questions: int | None = None,
    attach_resources: bool = True,
    docs_per_question: int | None = None,
    collection: Any = None,
    confirmed_skills: Iterable[str] = (),
    taxonomy: SkillTaxonomy | None = None,
) -> InterviewSession:
    """Tạo phiên phỏng vấn với bộ câu hỏi (xem docstring module).

    `position`: mã vị trí, dùng để lọc học liệu tham khảo. Kho chưa nạp thì
    store.KnowledgeBaseError được báo lên (như learning_path); không muốn truy xuất thì
    attach_resources=False. JD không có yêu cầu nào thì không gọi mô hình.
    `confirmed_skills`: kỹ năng người dùng tự xác nhận là có (xem docstring module); `taxonomy`
    dùng để chuẩn hóa tên các kỹ năng này.
    """
    if not position or not position.strip():
        raise ValueError("Thiếu mã vị trí")
    n = config.INTERVIEW_DEFAULT_QUESTIONS if n_questions is None else n_questions
    if not 1 <= n <= config.INTERVIEW_MAX_QUESTIONS:
        raise ValueError(f"Số câu hỏi phải từ 1 đến {config.INTERVIEW_MAX_QUESTIONS}")
    k = config.INTERVIEW_DOCS_PER_QUESTION if docs_per_question is None else docs_per_question
    metadata: dict[str, Any] = {
        "questions_prompt_version": QUESTIONS_PROMPT_VERSION,
        "feedback_prompt_version": FEEDBACK_PROMPT_VERSION,
        **llm.model_metadata(),
        "n_questions_requested": n,
        "attach_resources": attach_resources,
        "docs_per_question": k if attach_resources else 0,
    }
    confirmed = normalize_confirmed_skills(confirmed_skills, taxonomy)
    targets = plan_targets(gap_report, n, confirmed)
    metadata["n_confirmed_skills"] = len(confirmed)
    metadata["n_proof_questions"] = sum(t.kind == PROOF_KIND for t in targets)
    metadata["n_questions"] = len(targets)
    if not targets:
        return InterviewSession(position=position, message=NO_REQUIREMENTS_MESSAGE, metadata=metadata)

    draft = llm.invoke_structured(
        build_questions_prompt(position, targets), QuestionDraftList, QUESTIONS_CACHE_NAMESPACE
    )
    by_key: dict[str, str] = {}
    dropped: list[str] = []
    target_keys = {match_key(t.skill) for t in targets}
    for item in draft.questions:
        key = match_key(item.skill)
        text, _ = _strip_urls(normalize_text(item.question))
        if key not in target_keys:
            dropped.append(item.skill)
        elif text and key not in by_key:
            by_key[key] = text

    questions: list[InterviewQuestion] = []
    for index, target in enumerate(targets):
        text = by_key.get(match_key(target.skill))
        sources: tuple[dict[str, str], ...] = ()
        note = ""
        if attach_resources:
            sources, note = _attach_sources(target, position, k, collection)
        questions.append(InterviewQuestion(
            index=index, skill=target.skill, level=target.level, evidence=target.evidence,
            kind=target.kind,
            text=text or _FALLBACK_QUESTIONS[target.kind].format(skill=target.skill),
            from_model=text is not None, sources=sources, note=note,
            confirmed=target.confirmed,
        ))
    metadata["dropped_skills"] = dropped
    metadata["n_fallback_questions"] = sum(not q.from_model for q in questions)
    return InterviewSession(position=position, questions=tuple(questions), metadata=metadata)


# ---------------------------------------------------------------- bước 2: nhận xét

def build_feedback_prompt(position: str, question: InterviewQuestion, answer: str) -> str:
    """Prompt nhận xét; chỉ chứa câu hỏi, kỹ năng, nhãn minh chứng và câu trả lời."""
    return (
        f"[{FEEDBACK_PROMPT_VERSION}]\n"
        f"Bạn là người hướng dẫn luyện phỏng vấn cho vị trí {position}. Nhận xét câu trả lời "
        "dưới đây để người dùng tự cải thiện.\n"
        "Quy tắc:\n"
        "- Nhận xét định tính theo đúng ba tiêu chí: relevance (đúng trọng tâm câu hỏi), "
        "specificity (cụ thể, có chi tiết kỹ thuật hoặc kết quả), example (có ví dụ, tình huống "
        "thật). Mỗi tiêu chí 1–2 câu.\n"
        "- TUYỆT ĐỐI không cho điểm, không xếp loại, không kết luận đậu/trượt hay nên/không nên "
        "tuyển.\n"
        "- Chỉ dựa vào những gì người dùng viết. Không khẳng định người dùng có kinh nghiệm, dự "
        "án hay kết quả mà câu trả lời không nêu.\n"
        "- strengths: mỗi điểm mạnh kèm quote chép NGUYÊN VĂN một đoạn ngắn từ câu trả lời; "
        "không có gì tốt thì để trống.\n"
        "- improvements: 2–4 gợi ý cụ thể, làm được.\n"
        "- answer_outline: 3–5 ý khung trả lời; mọi chi tiết cá nhân (dự án, con số, kết quả) "
        "để chỗ trống trong ngoặc vuông như [tên dự án], [kết quả đo được]; không tự điền.\n"
        "- Không viết link.\n\n"
        f"Kỹ năng được hỏi: {question.skill} ({LEVEL_DISPLAY[question.level]}; CV: "
        f"{EVIDENCE_DISPLAY[question.evidence]}"
        f"{'; người dùng tự xác nhận có kỹ năng này' if question.confirmed else ''})\n"
        f"Câu hỏi: {question.text}\n\n"
        f"Câu trả lời của người dùng:\n{answer}"
    )


def _numbers(text: str) -> set[str]:
    return {re.sub(r"[.,]", "", n) for n in _NUMBER_RE.findall(text)}


def review_answer(
    session: InterviewSession, answer: str, question_index: int | None = None
) -> AnswerFeedback:
    """Nhận xét câu trả lời cho một câu hỏi (mặc định: câu đang hỏi). Không đổi phiên."""
    index = session.next_index if question_index is None else question_index
    if index is None:
        raise ValueError(FINISHED_MESSAGE)
    if not 0 <= index < len(session.questions):
        raise ValueError(f"Không có câu hỏi số {index}")
    question = session.questions[index]
    answer = normalize_text(answer).strip()
    metadata = {"feedback_prompt_version": FEEDBACK_PROMPT_VERSION, **llm.model_metadata()}
    if not answer:
        return AnswerFeedback(
            question_index=index, sources=question.sources, message=EMPTY_ANSWER_MESSAGE,
            metadata=metadata,
        )
    if len(answer) > config.INTERVIEW_MAX_ANSWER_CHARS:
        raise ValueError(
            f"Câu trả lời dài hơn {config.INTERVIEW_MAX_ANSWER_CHARS} ký tự; hãy rút gọn."
        )

    draft = llm.invoke_structured(
        build_feedback_prompt(session.position, question, answer),
        FeedbackDraft,
        FEEDBACK_CACHE_NAMESPACE,
        personal=True,  # prompt chứa câu trả lời của người dùng: app không ghi cache đĩa
    )
    clean = _Cleaner()

    comments: dict[str, str] = {}
    for item in draft.criteria:
        text = clean(item.comment)
        if text and item.criterion not in comments:
            comments[item.criterion] = text
    criteria = tuple(
        (code, CRITERIA_DISPLAY[code], comments.get(code, CRITERION_MISSING_NOTE))
        for code in CRITERIA
    )

    strengths: list[tuple[str, str]] = []
    dropped_strengths = 0
    for item in draft.strengths:
        quote = " ".join(normalize_text(item.quote).split())
        if not quote_in_text(quote, answer):
            dropped_strengths += 1
            continue
        comment = clean(item.comment)
        if comment:
            strengths.append((quote, comment))

    improvements = tuple(text for text in (clean(item) for item in draft.improvements) if text)

    outline = [text for text in (clean(item) for item in draft.answer_outline) if text]
    answer_numbers = _numbers(answer)
    outline_dropped = any(
        _numbers(_PLACEHOLDER_RE.sub(" ", item)) - answer_numbers for item in outline
    )
    if outline_dropped:
        outline = []

    return AnswerFeedback(
        question_index=index,
        criteria=criteria,
        strengths=tuple(strengths),
        improvements=improvements,
        answer_outline=tuple(outline),
        sources=question.sources,
        removed_verdicts=clean.removed_verdicts,
        removed_urls=clean.removed_urls,
        dropped_strengths=dropped_strengths,
        outline_dropped=outline_dropped,
        metadata=metadata,
    )


def submit_answer(
    session: InterviewSession, answer: str, question_index: int | None = None
) -> tuple[InterviewSession, AnswerFeedback]:
    """Nhận xét câu trả lời và trả về (phiên mới có thêm lượt này, nhận xét).

    Câu trả lời rỗng không được ghi thành một lượt (người dùng vẫn ở câu hỏi đó).
    """
    feedback = review_answer(session, answer, question_index)
    if not normalize_text(answer).strip():
        return session, feedback
    turn = InterviewTurn(feedback.question_index, normalize_text(answer).strip(), feedback)
    return replace(session, turns=session.turns + (turn,)), feedback
