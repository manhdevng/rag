"""Nhận diện vị trí của một JD: một mã vị trí trong danh mục kỹ năng, hoặc "vị trí khác".

Dùng khi người dùng chọn "Tự nhận diện từ JD". Danh sách vị trí đọc từ danh mục
(SkillTaxonomy.positions), không viết cứng tên vị trí nào (ADR 0001 mục 6).

Cách làm:
1. Mô hình (qua career_rag.llm, cache đĩa vì JD không chứa dữ liệu cá nhân) nhận đoạn đầu JD và
   danh sách mã vị trí, mỗi mã kèm vài kỹ năng tiêu biểu lấy từ danh mục. Mô hình trả mã vị trí
   (hoặc rỗng nếu không khớp rõ), cờ "khớp rõ" và tên vị trí chép từ JD.
2. Code kiểm tra: mã phải có trong danh mục VÀ mô hình phải nói khớp rõ; không thì là vị trí
   khác. Tên vị trí ưu tiên tiêu đề lấy từ link (nếu có); không có thì dùng tên mô hình trả,
   nhưng chỉ khi tên đó xuất hiện nguyên văn trong JD; không có nữa thì lấy dòng đầu JD nếu
   ngắn; cuối cùng là DEFAULT_CUSTOM_TITLE.
3. Không gọi được mô hình (thiếu khóa, hết hạn mức, lỗi mạng): đường lui bằng luật, đếm số kỹ
   năng của từng vị trí (tên chuẩn và alias) xuất hiện trong JD. Vị trí dẫn đầu phải có ít nhất
   config.POSITION_RULE_MIN_SKILLS kỹ năng; riêng kỹ năng chỉ gắn một vị trí thì phải có ít nhất
   config.POSITION_RULE_MIN_EXCLUSIVE và gấp config.POSITION_RULE_MIN_RATIO lần vị trí thứ hai
   (kỹ năng dùng chung như SQL, kỹ năng mềm không phân biệt được vị trí); không thì là vị trí khác. Kết quả ghi rõ là nhận diện bằng luật.

Kết quả chỉ là đề xuất: giao diện hiện vị trí đã nhận diện và cho người dùng đổi.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, Field

from career_rag import config, errors, llm
from career_rag.matching.cv_sections import normalize_text, term_pattern
from career_rag.matching.normalizer import SkillTaxonomy

PROMPT_VERSION = "position-detect-v1"
CACHE_NAMESPACE = "position_detect"

METHOD_LLM = "llm"
METHOD_RULES = "rules"
METHOD_USER = "user"

DEFAULT_CUSTOM_TITLE = "Vị trí trong JD"
MAX_TITLE_CHARS = 120

RULES_FALLBACK_NOTE = (
    "Không gọi được mô hình để nhận diện vị trí ({reason}); vị trí được đoán bằng cách đếm kỹ năng "
    "của danh mục xuất hiện trong JD. Hãy kiểm tra và đổi nếu chưa đúng."
)


class PositionDraft(BaseModel):
    """Schema Structured Output cho bước nhận diện vị trí."""

    position_code: str = Field(
        default="", description="Một mã trong danh sách nếu JD khớp rõ; không khớp rõ thì để trống"
    )
    is_clear_match: bool = Field(
        default=False, description="True chỉ khi JD rõ ràng thuộc vị trí có mã đã chọn"
    )
    job_title: str = Field(default="", description="Tên vị trí chép nguyên văn từ JD")


@dataclass(frozen=True)
class PositionDetection:
    """Vị trí đã xác định cho một JD.

    - `code`: mã vị trí trong danh mục; None khi là vị trí khác.
    - `title`: tên vị trí dạng văn bản (với vị trí khác, đây là tên dùng trong prompt sinh nội dung).
    - `method`: METHOD_LLM, METHOD_RULES (đường lui) hoặc METHOD_USER (người dùng tự chọn).
    - `note`: ghi chú cho người dùng (ví dụ đã dùng đường lui bằng luật).
    """

    code: str | None
    title: str
    method: str
    note: str = ""

    @property
    def is_catalog(self) -> bool:
        return self.code is not None

    @property
    def position(self) -> str:
        """Giá trị truyền cho pipeline: mã vị trí trong danh mục, hoặc tên vị trí khác."""
        return self.code if self.code is not None else self.title


def _clean_title(text: str) -> str:
    return " ".join((text or "").split())[:MAX_TITLE_CHARS].strip()


def title_from_jd(jd_text: str, suggested: str = "") -> str:
    """Tên vị trí cho vị trí khác: `suggested` nếu có nguyên văn trong JD, rồi dòng đầu JD nếu
    ngắn, cuối cùng là DEFAULT_CUSTOM_TITLE. Không bao giờ dùng tên không có trong JD."""
    text = normalize_text(jd_text or "")
    haystack = " ".join(text.split()).casefold()
    suggested = _clean_title(suggested)
    if suggested and suggested.casefold() in haystack:
        return suggested
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        line = _clean_title(raw.strip(" -•*#\t"))
        # Dòng đầu là tiêu đề mục ("Yêu cầu:") hoặc quá dài thì không phải tên vị trí.
        if line and len(line) <= 80 and not line.endswith(":"):
            return line
        break
    return DEFAULT_CUSTOM_TITLE


def sample_skills(taxonomy: SkillTaxonomy, position: str, limit: int) -> list[str]:
    """Vài kỹ năng tiêu biểu của vị trí (theo thứ tự chữ cái để prompt ổn định, trúng cache)."""
    skills = sorted(
        entry.canonical for entry in taxonomy.entries.values() if position in entry.positions
    )
    return skills[:limit]


def build_prompt(jd_text: str, taxonomy: SkillTaxonomy) -> str:
    """Prompt phân loại JD về một mã vị trí trong danh mục, hoặc không khớp."""
    blocks = []
    for code in sorted(taxonomy.positions):
        skills = sample_skills(taxonomy, code, config.POSITION_DETECT_SKILLS_PER_POSITION)
        blocks.append(f"- {code}: kỹ năng tiêu biểu: {', '.join(skills)}")
    excerpt = normalize_text(jd_text).strip()[: config.POSITION_DETECT_MAX_JD_CHARS]
    return (
        f"[{PROMPT_VERSION}]\n"
        "Phân loại mô tả công việc (JD) dưới đây về MỘT mã vị trí trong danh sách.\n"
        "- Chỉ chọn mã khi công việc chính của JD rõ ràng là vị trí đó (is_clear_match=true). "
        "JD thuộc nghề khác, hoặc lai nhiều nghề mà không rõ nghề chính, thì để position_code "
        "trống và is_clear_match=false. Trùng vài kỹ năng chưa đủ để coi là khớp.\n"
        "- job_title: tên vị trí chép nguyên văn từ JD (thường ở tiêu đề); không có thì để trống. "
        "Không tự đặt tên.\n\n"
        "Danh sách vị trí:\n" + "\n".join(blocks) + f"\n\nJD:\n{excerpt}"
    )


def detect_by_rules(jd_text: str, taxonomy: SkillTaxonomy) -> str | None:
    """Mã vị trí theo số kỹ năng của danh mục xuất hiện trong JD; None nếu không rõ (xem docstring)."""
    text = normalize_text(jd_text or "")
    counts: dict[str, int] = {code: 0 for code in taxonomy.positions}
    exclusive: dict[str, int] = {code: 0 for code in taxonomy.positions}  # kỹ năng chỉ gắn một vị trí
    for entry in taxonomy.entries.values():
        terms = [entry.canonical, *entry.aliases]
        if any(term.strip() and term_pattern(term).search(text) for term in terms):
            for code in entry.positions:
                counts[code] += 1
                if len(entry.positions) == 1:
                    exclusive[code] += 1
    ranked = sorted(exclusive.items(), key=lambda pair: (-pair[1], pair[0]))
    if not ranked:
        return None
    best_code, best = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0
    if (
        counts[best_code] >= config.POSITION_RULE_MIN_SKILLS
        and best >= config.POSITION_RULE_MIN_EXCLUSIVE
        and best >= config.POSITION_RULE_MIN_RATIO * second
    ):
        return best_code
    return None


def detect_position(
    jd_text: str,
    taxonomy: SkillTaxonomy,
    title_hint: str = "",
    classify: Callable[[str], PositionDraft] | None = None,
) -> PositionDetection:
    """Nhận diện vị trí của `jd_text` (xem docstring module).

    `title_hint`: tiêu đề lấy từ link tin tuyển dụng (nếu có), được ưu tiên làm tên vị trí khác.
    `classify`: hàm nhận prompt, trả PositionDraft; mặc định gọi mô hình qua llm.invoke_structured.
    Báo EmptyJDError nếu JD rỗng.
    """
    if not jd_text or not jd_text.strip():
        raise errors.EmptyJDError(errors.EMPTY_JD_MESSAGE)
    hint = _clean_title(title_hint)
    if classify is None:
        def classify(prompt: str) -> PositionDraft:
            errors.check_api_key()
            return llm.invoke_structured(prompt, PositionDraft, CACHE_NAMESPACE)

    try:
        draft = classify(build_prompt(jd_text, taxonomy))
    except Exception as exc:  # thiếu khóa, hết hạn mức, lỗi mạng, sai schema: lui về luật
        reason = "chưa cấu hình khóa API" if isinstance(exc, errors.MissingAPIKeyError) else (
            f"lỗi {type(exc).__name__}"
        )
        code = detect_by_rules(jd_text, taxonomy)
        title = hint or title_from_jd(jd_text)
        return PositionDetection(
            code=code, title=title, method=METHOD_RULES,
            note=RULES_FALLBACK_NOTE.format(reason=reason),
        )

    code = (draft.position_code or "").strip()
    accepted = code if draft.is_clear_match and code in taxonomy.positions else None
    title = hint or title_from_jd(jd_text, draft.job_title)
    return PositionDetection(code=accepted, title=title, method=METHOD_LLM)
