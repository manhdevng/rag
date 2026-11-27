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

from career_rag.llm import extract_skills_structured


def extract_skills(text: str) -> list[str]:
    """Trích danh sách tên kỹ năng được nhắc tới trong `text` bằng LLM.

    Trả về danh sách tên kỹ năng dạng chuỗi thô (chưa chuẩn hóa), giữ nguyên thứ tự
    LLM trả về. Trả về danh sách rỗng nếu `text` rỗng/toàn khoảng trắng (không gọi LLM)
    hoặc nếu LLM không nhận diện được kỹ năng nào trong văn bản.

    Lưu ý: hàm này gọi mạng (qua career_rag/llm.py) khi chạy thật và cần khóa API hợp lệ
    trong .env (xem config.require_api_key()); kết quả được cache theo hash đầu vào.
    """
    if not text or not text.strip():
        return []

    result = extract_skills_structured(text)
    return list(result.skills)
