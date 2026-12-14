"""Trả lời câu hỏi thêm trong trang trò chuyện, chỉ dựa trên kết quả phân tích và kho học liệu.

Giao diện trò chuyện cho người dùng gõ câu hỏi tự do sau khi đã phân tích CV và JD (ví dụ "vì
sao tôi thiếu Docker?", "học SQL ở đâu?"). Câu hỏi tự do dễ khiến mô hình bịa, nên giữ nguyên
nguyên tắc của dự án: code dựng khung, mô hình chỉ viết chữ, code hậu kiểm.

1. Code dựng ngữ cảnh: vị trí, từng kỹ năng JD yêu cầu (mức yêu cầu, hiện trạng minh chứng trong
   CV, người dùng đã xác nhận hay chưa). Không đưa nguyên văn CV vào prompt.
2. Kỹ năng được nhắc trong câu hỏi (chuẩn hóa theo danh mục) dùng để truy xuất học liệu trong
   kho (nếu có kho). Mỗi học liệu mang mã TL1, TL2…, prompt không có link.
3. Mô hình trả JSON: câu hỏi có thuộc phạm vi không, câu trả lời, và mã học liệu đã dùng.
4. Code hậu kiểm: ngoài phạm vi thì trả câu từ chối cố định; xóa mọi URL mô hình tự viết; chỉ
   giữ mã TL có trong ngữ cảnh rồi gắn tên và link từ kho. Mã lạ bị bỏ.

Phạm vi: CV, JD, kỹ năng, khoảng cách kỹ năng, học tập, chuẩn bị ứng tuyển và phỏng vấn cho vị
trí đang xét. Câu hỏi khác (thời tiết, viết code hộ, chuyện riêng…) bị từ chối lịch sự.
Lời gọi mô hình có `personal=True` vì câu hỏi và hiện trạng kỹ năng gắn với CV của người dùng.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from career_rag import llm
from career_rag.matching.gap import GapReport
from career_rag.matching.normalizer import SkillTaxonomy, match_key
from career_rag.matching.schema import EVIDENCE_DISPLAY, LEVEL_DISPLAY
from career_rag.rag import retriever
from career_rag.rag.citations import extract_urls
from career_rag.rag.retriever import RetrievedDoc

PROMPT_VERSION = "chat-answer-v1"
CACHE_NAMESPACE = "chat_answer"
RESOURCE_ID_PREFIX = "TL"
#: Số học liệu tối đa đưa vào ngữ cảnh cho một câu hỏi.
MAX_RESOURCES = 4
#: Độ dài tối đa của câu hỏi (ký tự); dài hơn thì cắt.
MAX_QUESTION_CHARS = 1000
#: Số từ tối đa của một cụm khi dò tên kỹ năng trong câu hỏi.
MAX_SKILL_NGRAM = 3

OUT_OF_SCOPE_MESSAGE = (
    "Mình chỉ hỗ trợ các câu hỏi về CV, mô tả công việc, kỹ năng, lộ trình học và chuẩn bị "
    "phỏng vấn cho vị trí bạn đang xét. Bạn thử hỏi lại theo hướng đó nhé."
)
EMPTY_QUESTION_MESSAGE = "Bạn chưa nhập câu hỏi."
URLS_REMOVED_NOTE = "Đã gỡ {count} đường link do mô hình tự viết; chỉ giữ link từ kho học liệu."


_TOKEN_RE = re.compile(r"[\w.#+\-]+", re.UNICODE)


class ChatAnswerDraft(BaseModel):
    """Schema Structured Output cho một câu trả lời."""

    in_scope: bool = Field(
        description="true nếu câu hỏi thuộc phạm vi (CV, JD, kỹ năng, học tập, ứng tuyển, phỏng vấn)"
    )
    answer: str = Field(description="Câu trả lời tiếng Việt, ngắn gọn, không chứa đường link")
    resource_codes: list[str] = Field(
        default_factory=list, description="Mã học liệu (TL1, TL2…) đã dùng trong câu trả lời"
    )


@dataclass(frozen=True)
class ChatAnswer:
    question: str
    answer: str
    in_scope: bool = True
    sources: tuple[dict[str, str], ...] = ()
    skills: tuple[str, ...] = ()
    notes: tuple[str, ...] = field(default_factory=tuple)


def mentioned_skills(
    question: str, report: GapReport, taxonomy: SkillTaxonomy | None, position: str | None
) -> list[str]:
    """Kỹ năng (tên chuẩn) được nhắc trong câu hỏi, theo thứ tự xuất hiện, không trùng.

    Dò cụm 1–3 từ qua danh mục (bắt cả cách viết khác như "postgres"), rồi dò thêm tên chuẩn của
    các kỹ năng JD yêu cầu (bắt kỹ năng ngoài danh mục ở vị trí khác).
    """
    tokens = _TOKEN_RE.findall(question or "")
    found: list[str] = []
    seen: set[str] = set()

    def add(skill: str | None) -> None:
        if skill and skill not in seen:
            seen.add(skill)
            found.append(skill)

    if taxonomy is not None:
        for start in range(len(tokens)):
            for size in range(MAX_SKILL_NGRAM, 0, -1):
                if start + size > len(tokens):
                    continue
                phrase = " ".join(tokens[start:start + size])
                if position is not None and position in taxonomy.positions:
                    add(taxonomy.normalize(phrase, position))
                else:
                    add(taxonomy.normalize_any_position(phrase))
    question_key = f" {match_key(' '.join(tokens))} "
    for item in report.items:
        skill = item.requirement.canonical
        if f" {match_key(skill)} " in question_key:
            add(skill)
    return found


def analysis_context(
    report: GapReport, position: str, confirmed_skills: Sequence[str] = ()
) -> str:
    """Tóm tắt kết quả phân tích cho prompt: mỗi kỹ năng một dòng, không có nguyên văn CV."""
    confirmed = set(confirmed_skills)
    lines = [f"Vị trí: {position}"]
    seen: set[str] = set()
    for item in report.items:
        skill = item.requirement.canonical
        if skill in seen:
            continue
        seen.add(skill)
        status = "CV: " + EVIDENCE_DISPLAY.get(item.evidence.evidence, item.evidence.evidence).lower()
        if skill in confirmed and item.evidence.evidence != "evidenced":
            status += "; người dùng xác nhận là có kỹ năng này"
        level = LEVEL_DISPLAY.get(item.requirement.level, item.requirement.level).lower()
        lines.append(f"- {skill} ({level}): {status}")
    if len(lines) == 1:
        lines.append("- JD chưa có yêu cầu kỹ năng nào.")
    return "\n".join(lines)


def _resource_block(code: str, doc: RetrievedDoc) -> str:
    parts = [f"[{code}] {doc.title} — {doc.publisher}"]
    if doc.skills:
        parts.append(f"Dạy: {', '.join(doc.skills)}")
    level = doc.metadata.get("level")
    if level:
        parts.append(f"Mức độ: {level}")
    return "\n".join(parts)


def retrieve_resources(
    question: str,
    skills: Sequence[str],
    position: str | None,
    collection: Any,
    custom_position: bool = False,
) -> list[RetrievedDoc]:
    """Học liệu cho các kỹ năng được nhắc; không nhắc kỹ năng nào thì không truy xuất."""
    if collection is None or not skills:
        return []
    docs: list[RetrievedDoc] = []
    seen: set[str] = set()
    for skill in skills:
        found = retriever.retrieve(
            f"Tài liệu học {skill}", position=None if custom_position else position,
            skills=[skill], k=2, collection=collection,
        )
        for doc in found:
            if doc.url not in seen and (not custom_position or skill in doc.skills):
                seen.add(doc.url)
                docs.append(doc)
    return docs[:MAX_RESOURCES]


def build_prompt(question: str, context: str, resources: Sequence[tuple[str, RetrievedDoc]]) -> str:
    resource_text = (
        "\n\n".join(_resource_block(code, doc) for code, doc in resources)
        or "(Không có học liệu nào trong ngữ cảnh.)"
    )
    return f"""[{PROMPT_VERSION}]
Bạn là trợ lý hỗ trợ ứng tuyển và phát triển nghề nghiệp. Trả lời câu hỏi của người dùng bằng
tiếng Việt, ngắn gọn (tối đa khoảng 150 từ), CHỈ dựa trên KẾT QUẢ PHÂN TÍCH và HỌC LIỆU dưới đây.

Quy tắc:
- in_scope=false nếu câu hỏi không liên quan tới CV, mô tả công việc, kỹ năng, khoảng cách kỹ
  năng, học tập, ứng tuyển hay phỏng vấn cho vị trí này; khi đó để answer rỗng.
- Không bịa kinh nghiệm, kỹ năng, con số hay thành tích của người dùng. Chỉ nói người dùng có một
  kỹ năng khi kết quả phân tích ghi CV có minh chứng hoặc người dùng đã xác nhận.
- Muốn gợi ý học liệu thì chỉ dùng học liệu trong danh sách, nhắc bằng tên, và ghi mã của nó vào
  resource_codes. Không viết đường link. Không có học liệu phù hợp thì nói rõ là kho chưa có.
- Không đánh giá người dùng có được tuyển hay không; mức phù hợp chỉ để tự tham khảo.
- Nếu ngữ cảnh không đủ để trả lời thì nói thẳng là chưa đủ thông tin.

KẾT QUẢ PHÂN TÍCH:
{context}

HỌC LIỆU:
{resource_text}

CÂU HỎI CỦA NGƯỜI DÙNG:
{question}
"""


def _strip_urls(text: str) -> tuple[str, int]:
    removed = 0
    urls = extract_urls(text)
    while urls:
        for url in urls:
            removed += text.count(url)
            text = text.replace(url, "")
        urls = extract_urls(text)
    return text.strip(), removed


def answer_question(
    question: str,
    gap_report: GapReport,
    position: str,
    confirmed_skills: Sequence[str] = (),
    taxonomy: SkillTaxonomy | None = None,
    collection: Any = None,
    custom_position: bool = False,
) -> ChatAnswer:
    """Trả lời một câu hỏi thêm; `collection=None` thì không dùng học liệu (không có nguồn)."""
    question = " ".join((question or "").split())[:MAX_QUESTION_CHARS]
    if not question:
        return ChatAnswer(question="", answer=EMPTY_QUESTION_MESSAGE, in_scope=False)
    skills = mentioned_skills(
        question, gap_report, taxonomy, None if custom_position else position
    )
    docs = retrieve_resources(question, skills, position, collection, custom_position)
    resources = [(f"{RESOURCE_ID_PREFIX}{index}", doc) for index, doc in enumerate(docs, start=1)]
    prompt = build_prompt(question, analysis_context(gap_report, position, confirmed_skills), resources)
    draft = llm.invoke_structured(prompt, ChatAnswerDraft, CACHE_NAMESPACE, personal=True)

    if not draft.in_scope:
        return ChatAnswer(question=question, answer=OUT_OF_SCOPE_MESSAGE, in_scope=False,
                          skills=tuple(skills))
    text, removed = _strip_urls(draft.answer)
    by_code = dict(resources)
    sources: list[dict[str, str]] = []
    seen: set[str] = set()
    for code in draft.resource_codes:
        doc = by_code.get(code.strip().upper())
        if doc is not None and doc.url not in seen:
            seen.add(doc.url)
            sources.append(doc.as_source())
    notes = (URLS_REMOVED_NOTE.format(count=removed),) if removed else ()
    return ChatAnswer(
        question=question, answer=text or OUT_OF_SCOPE_MESSAGE, in_scope=bool(text),
        sources=tuple(sources), skills=tuple(skills), notes=notes,
    )
