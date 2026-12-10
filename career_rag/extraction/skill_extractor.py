"""Trích xuất kỹ năng từ văn bản (CV hoặc JD) bằng LLM qua Structured Output.

Khác với cv_extractor.py (đọc PDF, không gọi LLM) và jd_parser.py (tách cấu trúc JD
thuần rule-based, không gọi LLM) — module này DÙNG LLM: khi chạy thật, extract_skills()
đi qua career_rag/llm.py nên CÓ gọi mạng (có cache theo hash đầu vào để đỡ tốn hạn mức).

Lý do thêm bước này: rule-based/regex (như jd_parser.py) trích kỹ năng có recall thấp
dù precision cao, trong khi LLM prompt-based (không huấn luyện lại mô hình) cho kết quả
tốt hơn và đây là cách làm chuẩn ngành hiện nay (Structured Output/Function Calling).

Phạm vi CHỈ LÀ: trích ra danh sách tên kỹ năng được nhắc tới trong một đoạn văn bản cho
trước. KHÔNG chuẩn hóa/alias (ví dụ "JS" vs "JavaScript") và KHÔNG so khớp kỹ năng giữa
CV và JD ở đây — hai việc đó thuộc career_rag/matching/, để dành cho giai đoạn sau.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from career_rag import llm
from career_rag.llm import extract_skills_structured


def extract_skills(text: str, personal: bool = True) -> list[str]:
    """Trích danh sách tên kỹ năng được nhắc tới trong `text` bằng LLM.

    Trả về danh sách tên kỹ năng dạng chuỗi thô (chưa chuẩn hóa), giữ nguyên thứ tự
    LLM trả về. Trả về danh sách rỗng nếu `text` rỗng/toàn khoảng trắng (không gọi LLM)
    hoặc nếu LLM không nhận diện được kỹ năng nào trong văn bản.

    Lưu ý: hàm này gọi mạng (qua career_rag/llm.py) khi chạy thật và cần khóa API hợp lệ
    trong .env (xem config.require_api_key()); kết quả được cache theo hash đầu vào.

    `personal` mặc định True vì hàm có thể nhận văn bản CV: khi config.LLM_DISK_CACHE_PERSONAL
    tắt (mặc định của app), kết quả chỉ cache trong bộ nhớ, không ghi đĩa. Truyền False khi
    chắc chắn văn bản không chứa dữ liệu cá nhân (ví dụ JD) để được cache đĩa.
    """
    if not text or not text.strip():
        return []

    result = extract_skills_structured(text, personal=personal)
    return list(result.skills)


# ------------------------------------------------------------------ trích kỹ năng JD theo dòng
# Bản dành cho JD (career_rag/extraction/jd_requirements.py): MỘT lần gọi cho cả JD, mô hình
# trả về mỗi kỹ năng kèm số dòng, mức (required/preferred) và loại (tool/other). extract_skills
# ở trên giữ nguyên để tương thích. Đổi nội dung prompt thì tăng phiên bản.
JD_PROMPT_VERSION = "jd-skills-v2"  # v1 là prompt không phiên bản của llm.extract_skills_structured
JD_CACHE_NAMESPACE = "jd_skills"

JD_SECTION_REQUIRED = "yêu cầu"
JD_SECTION_PREFERRED = "ưu tiên"
JD_SECTION_DESCRIPTION = "mô tả công việc"


@dataclass(frozen=True)
class JDLine:
    """Một dòng JD đưa cho mô hình: số dòng (từ 1), mục chứa dòng, nội dung."""

    number: int
    section: str
    text: str


class JDSkillItem(BaseModel):
    """Một kỹ năng mô hình trích được từ một dòng JD."""

    name: str = Field(description="Tên kỹ năng chép NGUYÊN VĂN như trong dòng JD")
    line: int = Field(description="Số dòng chứa kỹ năng")
    level: Literal["required", "preferred"] = Field(
        description="preferred nếu chính kỹ năng này đi kèm từ giảm nhẹ; ngược lại required"
    )
    kind: Literal["tool", "other"] = Field(
        description="tool: ngôn ngữ, framework, thư viện, công cụ, nền tảng, công nghệ cụ thể; "
        "other: kỹ thuật, phương pháp, kiến thức, kỹ năng mềm, ngoại ngữ"
    )


class JDSkillList(BaseModel):
    """Schema Structured Output cho trích kỹ năng JD theo dòng."""

    items: list[JDSkillItem]


def build_jd_prompt(lines: Sequence[JDLine]) -> str:
    """Prompt trích kỹ năng JD, bám data/gold/HUONG_DAN_GAN_NHAN.md mục 3 và 4.1."""
    body = "\n".join(f"{line.number}. [{line.section}] {line.text}" for line in lines)
    return (
        f"[{JD_PROMPT_VERSION}]\n"
        "Bạn đọc các dòng của một mô tả công việc (JD), mỗi dòng có số thứ tự và tên mục trong "
        "ngoặc vuông. Liệt kê kỹ năng được nêu trong từng dòng.\n"
        "Kỹ năng gồm: ngôn ngữ lập trình/truy vấn, framework, thư viện, công cụ, nền tảng, kỹ "
        "thuật/phương pháp, kiến thức chuyên môn, kỹ năng mềm nêu đích danh, ngoại ngữ.\n"
        "KHÔNG liệt kê: bằng cấp, chuyên ngành, số năm kinh nghiệm, tính cách/thái độ chung "
        "chung (nhiệt tình, chịu áp lực, ham học hỏi), phúc lợi, lĩnh vực của công ty.\n"
        "Quy tắc:\n"
        "- name: chép NGUYÊN VĂN cách viết trong dòng, không dịch, không đổi tên, không thêm "
        "kỹ năng mà dòng không viết ra. Nhiều kỹ năng viết liền ('Python/Django') thì tách "
        "thành từng mục.\n"
        "- line: số dòng chứa kỹ năng. Một kỹ năng ở nhiều dòng thì ghi mỗi dòng một mục.\n"
        "- level: preferred nếu CHÍNH kỹ năng đó đi kèm từ giảm nhẹ ('ưu tiên', 'là lợi thế', "
        "'là điểm cộng', 'nice to have', 'a plus', 'preferred', 'bonus'); kỹ năng khác cùng "
        "dòng không đi kèm từ giảm nhẹ vẫn là required. Ví dụ 'Thành thạo Python, biết Docker "
        "là lợi thế' → Python required, Docker preferred.\n"
        "- kind: tool cho ngôn ngữ, framework, thư viện, công cụ, nền tảng, công nghệ cụ thể "
        "có tên riêng; other cho mọi loại còn lại.\n"
        f"- Dòng thuộc mục [{JD_SECTION_DESCRIPTION}]: CHỈ liệt kê công cụ/công nghệ có tên "
        "riêng được nêu như việc phải làm ('xây dựng API bằng FastAPI'). Bỏ qua câu chung "
        "chung ('tham gia phát triển hệ thống'), kỹ năng mềm và hoạt động.\n\n"
        f"Các dòng JD:\n{body}"
    )


def extract_jd_skills(lines: Sequence[JDLine]) -> list[JDSkillItem]:
    """Trích kỹ năng từ các dòng JD bằng MỘT lần gọi mô hình (có cache đĩa: JD không phải dữ liệu cá nhân).

    Không có dòng nào thì không gọi mô hình. Kết quả là đề xuất của mô hình, CHƯA kiểm tra;
    jd_requirements.py kiểm tra tên có thật trong dòng, áp luật từ giảm nhẹ và lọc mục mô tả.
    """
    if not lines:
        return []
    result = llm.invoke_structured(build_jd_prompt(lines), JDSkillList, JD_CACHE_NAMESPACE)
    return list(result.items)
