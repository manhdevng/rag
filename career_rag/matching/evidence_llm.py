"""Phân loại minh chứng kỹ năng bằng mô hình ngôn ngữ (Structured Output), kiểm tra quote chống bịa.

Gọi mô hình qua career_rag/llm.py (invoke_structured, có cache theo hash đầu vào), không
gọi SDK nhà cung cấp. Một lần gọi cho cả một cặp CV–JD (mọi yêu cầu cùng lúc) để tiết
kiệm hạn mức; cùng CV và cùng danh sách yêu cầu thì trúng cache, không gọi lại.

Hậu kiểm, áp dụng cho từng yêu cầu (không tin mô hình mặc định):
- Nhãn `evidenced`/`partial` mà quote rỗng hoặc KHÔNG xuất hiện trong CV (xem
  cv_sections.quote_in_text) → hạ xuống `missing`, `quote_verified=False`, `note` ghi lý do.
  Hạ thẳng xuống `missing` (không phải xuống một bậc) vì khi quote không có thật thì hệ
  thống không còn căn cứ nào cho bất kỳ mức minh chứng nào.
- Nhãn `missing` mà mô hình vẫn gửi quote → bỏ quote.
- Mô hình bỏ sót một yêu cầu → `missing`, ghi rõ trong `note`.
- Kỹ năng mô hình trả về mà JD không yêu cầu → bỏ qua.
- Nhãn `partial` dựa trên kỹ năng gần (`related_skill` khác rỗng) mà cặp đó KHÔNG có trong
  bảng `related_skills` → xử lý như không có minh chứng gần: `missing`, `note` ghi lý do.
  Cặp có trong bảng thì nhãn luôn là `partial` (kỹ năng gần không bao giờ cho `evidenced`).

Kỹ năng gần: dùng cùng bảng với bản rule-based (related_skills.load_related_skills), đưa
vào prompt để hai backend so sánh công bằng. Bảng rỗng thì prompt nói rõ không xét kỹ năng
gần. Bảng nằm trong prompt nên cũng nằm trong khóa cache.

Dữ liệu cá nhân (quyết định 12/12/2026, evidence-v3): trước khi đưa vào prompt, CV được lược
thông tin liên hệ bằng career_rag/extraction/cv_redaction.redact_contact_lines (cùng hàm với
gợi ý sửa CV): khối đầu trước tiêu đề mục đầu tiên, khối "Thông tin cá nhân", dòng có email/số
điện thoại hoặc nhãn liên hệ. Quote được kiểm trên CHÍNH văn bản đã lược gửi cho mô hình, nên
quote trỏ vào dòng liên hệ (mô hình không thấy) bị hạ xuống `missing`. Hệ quả: kỹ năng chỉ được
nhắc ở khối đầu CV (ví dụ dòng chức danh dưới họ tên) không còn được mô hình nhìn thấy. Tắt
bằng LLMEvidenceClassifier(redact_contacts=False) (chỉ dùng khi đo đối chứng). Bộ luật
evidence_rules không gửi gì đi nên vẫn đọc CV đầy đủ, không lược.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, Field

from career_rag import llm
from career_rag.extraction.cv_redaction import redact_contact_lines
from career_rag.matching.cv_sections import normalize_text, quote_in_text
from career_rag.matching.schema import SkillEvidence, SkillRequirement

BACKEND_NAME = "llm"
# Đổi nội dung prompt thì tăng phiên bản: phiên bản nằm trong prompt nên cache cũ tự hết hiệu lực,
# và kết quả đo ở evaluation/results/ ghi kèm phiên bản này.
# v3 (12/12/2026): CV gửi đi đã lược thông tin liên hệ; mẫu prompt không đổi.
PROMPT_VERSION = "evidence-v3"
CACHE_NAMESPACE = "evidence"


class EvidenceJudgement(BaseModel):
    """Đánh giá của mô hình cho một kỹ năng."""

    canonical: str = Field(description="Tên kỹ năng, chép đúng như trong danh sách yêu cầu")
    evidence: Literal["evidenced", "partial", "missing"]
    quote: str = Field(
        default="",
        description="Đoạn chép NGUYÊN VĂN từ CV làm căn cứ; để trống nếu missing",
    )
    related_skill: str = Field(
        default="",
        description=(
            "Tên kỹ năng gần làm căn cứ cho partial, chép đúng như trong bảng kỹ năng gần; "
            "để trống nếu không dựa vào kỹ năng gần"
        ),
    )


class EvidenceJudgementList(BaseModel):
    """Schema Structured Output: một đánh giá cho mỗi kỹ năng yêu cầu."""

    items: list[EvidenceJudgement]


def _related_block(
    requirements: Sequence[SkillRequirement], related_skills: Mapping[str, Iterable[str]]
) -> str:
    """Phần prompt về kỹ năng gần; chỉ liệt kê cặp liên quan tới kỹ năng đang xét, thứ tự cố định."""
    lines: list[str] = []
    seen: set[str] = set()
    for requirement in requirements:
        canonical = requirement.canonical
        if canonical in seen:
            continue
        seen.add(canonical)
        others = sorted(related_skills.get(canonical, ()))
        if others:
            lines.append(f"- {canonical}: {', '.join(others)}")
    if not lines:
        return (
            "Bảng kỹ năng gần: trống. KHÔNG xét kỹ năng gần: chỉ dựa vào chính kỹ năng được "
            "hỏi, để related_skill trống cho mọi mục.\n"
        )
    return (
        "Bảng kỹ năng gần (chỉ những cặp dưới đây được coi là gần; mọi cặp khác KHÔNG gần, "
        "kể cả khi cùng loại):\n" + "\n".join(lines) + "\n"
        "Chỉ khi CV không nhắc kỹ năng được hỏi nhưng có minh chứng ĐÃ DÙNG kỹ năng gần trong "
        "bảng thì gán partial, ghi tên kỹ năng gần vào related_skill và quote đoạn chứa kỹ "
        "năng gần đó. Ngoài trường hợp này để related_skill trống.\n"
    )


def build_prompt(
    cv_text: str,
    requirements: Sequence[SkillRequirement],
    related_skills: Mapping[str, Iterable[str]] | None = None,
) -> str:
    """Prompt phân loại minh chứng, bám định nghĩa ở data/gold/HUONG_DAN_GAN_NHAN.md mục 6."""
    skill_lines = "\n".join(f"- {requirement.canonical}" for requirement in requirements)
    return (
        f"[{PROMPT_VERSION}]\n"
        "Bạn đọc một CV và xác định mức minh chứng cho từng kỹ năng trong danh sách.\n"
        "Nhãn:\n"
        "- evidenced: CV cho thấy ĐÃ DÙNG kỹ năng trong bối cảnh cụ thể (dự án, công việc, "
        "sản phẩm, kết quả), hoặc có chứng chỉ ghi rõ tên kỹ năng và tổ chức cấp.\n"
        "- partial: CV chỉ LIỆT KÊ tên kỹ năng (mục kỹ năng, môn học, khóa học) mà không có "
        "bối cảnh dùng; hoặc chỉ có minh chứng cho một kỹ năng GẦN có trong bảng kỹ năng gần "
        "bên dưới.\n"
        "- missing: CV không nhắc kỹ năng này và không có kỹ năng gần trong bảng.\n"
        "Kỹ năng mềm chỉ là evidenced khi gắn với một hoạt động cụ thể; chỉ ghi "
        "'giao tiếp tốt' thì là partial. Không chấm trình độ giỏi hay kém.\n"
        f"{_related_block(requirements, related_skills or {})}"
        "Quy tắc quote: chép NGUYÊN VĂN một đoạn ngắn (tối đa một câu) có thật trong CV làm "
        "căn cứ; không diễn đạt lại, không dịch, không thêm chữ. Nhãn missing thì quote để "
        "trống. Không suy đoán kỹ năng mà CV không viết ra.\n"
        "Trả về đúng một mục cho mỗi kỹ năng, giữ nguyên tên kỹ năng như trong danh sách.\n\n"
        f"Danh sách kỹ năng:\n{skill_lines}\n\n"
        f"CV:\n{cv_text}"
    )


def _skill_key(name: str) -> str:
    return " ".join(normalize_text(name).casefold().split())


class LLMEvidenceClassifier:
    """Bộ phân loại minh chứng dùng mô hình ngôn ngữ; cùng giao diện với RuleBasedEvidenceClassifier."""

    name = BACKEND_NAME

    def __init__(
        self,
        related_skills: Mapping[str, Iterable[str]] | None = None,
        redact_contacts: bool = True,
    ) -> None:
        """`related_skills`: bảng kỹ năng gần {canonical: {canonical gần}}, cùng bảng với bản rule-based.

        `redact_contacts`: lược thông tin liên hệ khỏi CV trước khi gửi mô hình (mặc định bật).
        """
        self.related_skills = {
            skill: tuple(sorted(others)) for skill, others in (related_skills or {}).items()
        }
        self.redact_contacts = redact_contacts

    def classify(
        self, cv_text: str, requirements: Sequence[SkillRequirement]
    ) -> list[SkillEvidence]:
        """Một SkillEvidence cho mỗi yêu cầu, giữ thứ tự `requirements`.

        CV rỗng (kể cả sau khi lược thông tin liên hệ) hoặc không có yêu cầu nào thì không gọi
        mô hình. Quote được kiểm trên đúng văn bản đã gửi mô hình (đã lược).
        """
        if not requirements:
            return []
        cv_text = normalize_text(cv_text)
        if self.redact_contacts and cv_text.strip():
            cv_text = redact_contact_lines(cv_text).text
        if not cv_text.strip():
            return [
                SkillEvidence(r.canonical, "missing", backend=self.name, note="CV không có nội dung văn bản.")
                for r in requirements
            ]

        response = llm.invoke_structured(
            build_prompt(cv_text, requirements, self.related_skills), EvidenceJudgementList, CACHE_NAMESPACE,
            personal=True,  # prompt chứa văn bản CV: app không ghi cache đĩa
        )
        judgements: dict[str, EvidenceJudgement] = {}
        for item in response.items:
            judgements.setdefault(_skill_key(item.canonical), item)

        return [
            self._verify(requirement.canonical, judgements.get(_skill_key(requirement.canonical)), cv_text)
            for requirement in requirements
        ]

    def _verify(
        self, canonical: str, judgement: EvidenceJudgement | None, cv_text: str
    ) -> SkillEvidence:
        if judgement is None:
            return SkillEvidence(
                canonical, "missing", backend=self.name,
                note="Mô hình không trả về đánh giá cho kỹ năng này; tạm coi là chưa thấy.",
            )
        if judgement.evidence == "missing":
            return SkillEvidence(
                canonical, "missing", backend=self.name, note="Không thấy kỹ năng này trong CV."
            )
        quote = judgement.quote.strip()
        if not quote_in_text(quote, cv_text):
            return SkillEvidence(
                canonical, "missing", quote_verified=False, backend=self.name,
                note=(
                    f"Mô hình đề xuất '{judgement.evidence}' nhưng đoạn trích dẫn không có trong CV; "
                    "đã hạ xuống 'missing' để không đưa ra minh chứng không kiểm chứng được."
                ),
            )
        if judgement.related_skill.strip():
            return self._verify_related(canonical, judgement, quote)
        note = (
            "Có bối cảnh sử dụng cụ thể trong CV."
            if judgement.evidence == "evidenced"
            else "Chỉ được liệt kê, chưa thấy bối cảnh sử dụng cụ thể."
        )
        return SkillEvidence(canonical, judgement.evidence, quote, backend=self.name, note=note)

    def _verify_related(
        self, canonical: str, judgement: EvidenceJudgement, quote: str
    ) -> SkillEvidence:
        """Nhãn dựa trên kỹ năng gần: chỉ nhận cặp có trong bảng, và chỉ cho `partial`."""
        proposed = judgement.related_skill.strip()
        allowed = {_skill_key(other): other for other in self.related_skills.get(canonical, ())}
        related = allowed.get(_skill_key(proposed))
        if related is None:
            return SkillEvidence(
                canonical, "missing", backend=self.name,
                note=(
                    f"Mô hình dựa vào kỹ năng gần '{proposed}' nhưng cặp ({canonical}, {proposed}) "
                    "không có trong bảng kỹ năng gần; coi như không có minh chứng gần."
                ),
            )
        return SkillEvidence(
            canonical, "partial", quote, related_skill=related, backend=self.name,
            note=f"Chưa thấy {canonical}, nhưng có minh chứng cho kỹ năng gần {related}.",
        )
