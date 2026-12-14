"""Luật điều hướng của trang trò chuyện (thuần Python, không phụ thuộc Streamlit, test được).

Trang trò chuyện là một máy trạng thái do code điều khiển, không để mô hình tự quyết bước tiếp:

- STAGE_NEED_CV: chờ CV (đính kèm PDF hoặc dán văn bản).
- STAGE_NEED_JD: chờ JD (link tin tuyển dụng hoặc văn bản). Có JD thì phân tích ngay, vị trí
  tự nhận diện; người dùng đổi vị trí ở thẻ kết quả.
- STAGE_READY: đã phân tích; tin nhắn là lệnh (lập lộ trình, sửa CV, phỏng vấn, đổi JD/CV) hoặc
  câu hỏi thêm (generation/chat_answer.py).
- STAGE_INTERVIEW: đang phỏng vấn thử; tin nhắn là câu trả lời, trừ lệnh dừng phỏng vấn.

Nhận diện lệnh bằng từ khóa trên chữ đã bỏ dấu. Chỉ coi là lệnh khi tin nhắn ngắn và không phải
câu hỏi (không có dấu "?", không mở đầu bằng từ để hỏi); còn lại là câu hỏi thêm. Nhờ vậy "lộ
trình của tôi nên học gì trước?" là câu hỏi, còn "lập lộ trình học" là lệnh.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

STAGE_NEED_CV = "need_cv"
STAGE_NEED_JD = "need_jd"
STAGE_READY = "ready"
STAGE_INTERVIEW = "interview"

INTENT_LEARNING_PATH = "learning_path"
INTENT_CV_SUGGESTIONS = "cv_suggestions"
INTENT_INTERVIEW = "interview"
INTENT_STOP_INTERVIEW = "stop_interview"
INTENT_NEW_JD = "new_jd"
INTENT_NEW_CV = "new_cv"
INTENT_HELP = "help"
INTENT_QUESTION = "question"

#: Tin nhắn dài hơn số từ này thì không coi là lệnh.
MAX_COMMAND_WORDS = 10
#: Độ dài tối thiểu (ký tự) để coi văn bản dán vào là CV / JD.
MIN_CV_CHARS = 150
MIN_JD_CHARS = 80
#: Độ dài tối đa một tin nhắn (đủ cho CV hay JD dán vào).
MAX_MESSAGE_CHARS = 20000

# Thứ tự quan trọng: "đổi CV" phải bắt trước "sửa CV", "dừng phỏng vấn" trước "phỏng vấn".
_INTENT_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (INTENT_STOP_INTERVIEW, ("dung phong van", "ket thuc phong van", "thoat phong van",
                             "huy phong van", "ngung phong van")),
    (INTENT_NEW_CV, ("cv khac", "cv moi", "doi cv", "gui lai cv", "thay cv")),
    (INTENT_NEW_JD, ("jd khac", "jd moi", "doi jd", "cong viec khac", "tin khac",
                     "tin tuyen dung khac", "viec khac")),
    (INTENT_CV_SUGGESTIONS, ("sua cv", "goi y cv", "chinh cv", "chinh sua cv", "cai thien cv",
                             "viet lai cv", "goi y sua")),
    (INTENT_LEARNING_PATH, ("lo trinh", "roadmap", "ke hoach hoc", "lap lo trinh")),
    (INTENT_INTERVIEW, ("phong van", "interview")),
    (INTENT_HELP, ("huong dan", "giup toi", "lam duoc gi", "help", "tro giup")),
)
_QUESTION_STARTS = (
    "vi sao", "tai sao", "lam sao", "lam the nao", "nhu the nao", "the nao", "bao lau",
    "bao nhieu", "o dau", "co nen", "nen hoc", "khi nao", "cai gi", "la gi", "what", "why", "how",
)
_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)


def fold(text: str) -> str:
    """Chữ thường, bỏ dấu tiếng Việt, gộp khoảng trắng (chỉ dùng để so từ khóa)."""
    text = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return " ".join(text.casefold().split())


def is_url(text: str) -> bool:
    """Tin nhắn chỉ gồm đúng một link http(s)."""
    return bool(_URL_RE.match((text or "").strip()))


def looks_like_question(text: str) -> bool:
    folded = fold(text)
    return "?" in text or folded.startswith(_QUESTION_STARTS)


def detect_intent(text: str, stage: str = STAGE_READY) -> str:
    """Lệnh trong tin nhắn; không phải lệnh thì INTENT_QUESTION.

    Đang phỏng vấn thì chỉ nhận lệnh dừng; mọi tin nhắn khác là câu trả lời (người gọi xử lý).
    """
    folded = fold(text)
    if not folded:
        return INTENT_QUESTION
    padded = f" {folded} "
    words = len(folded.split())
    for intent, keywords in _INTENT_KEYWORDS:
        if stage == STAGE_INTERVIEW and intent != INTENT_STOP_INTERVIEW:
            continue
        if any(f" {keyword} " in padded for keyword in keywords):
            if intent == INTENT_STOP_INTERVIEW:
                return intent
            if words <= MAX_COMMAND_WORDS and not looks_like_question(text):
                return intent
            return INTENT_QUESTION
    return INTENT_QUESTION


@dataclass
class ChatMessage:
    """Một tin nhắn trong cuộc trò chuyện.

    `kind` cho biết cách vẽ (text, analysis, learning_path, cv_suggestions, interview_question,
    interview_feedback, error); `payload` giữ đối tượng kết quả để vẽ lại ở mỗi lần chạy trang.
    Chỉ nằm trong st.session_state của phiên, không ghi đĩa.
    """

    role: str
    kind: str = "text"
    text: str = ""
    payload: Any = None
    notes: tuple[str, ...] = ()
    sources: tuple[dict[str, str], ...] = field(default_factory=tuple)


WELCOME_MESSAGE = (
    "Chào bạn! Mình giúp bạn so CV với một tin tuyển dụng, chỉ ra kỹ năng còn thiếu, lập lộ "
    "trình học có dẫn nguồn, gợi ý sửa CV và phỏng vấn thử.\n\n"
    "**Bước 1:** gửi CV của bạn — bấm biểu tượng đính kèm để chọn file PDF (PDF có lớp chữ), "
    "hoặc dán nội dung CV vào ô bên dưới."
)
ASK_JD_MESSAGE = (
    "Đã nhận CV. **Bước 2:** dán link tin tuyển dụng (http:// hoặc https://) hoặc dán nội dung "
    "mô tả công việc (JD). Mình sẽ tự nhận diện vị trí; bạn đổi được ở kết quả."
)
NEED_CV_MESSAGE = (
    "Mình cần CV trước: đính kèm file PDF hoặc dán nội dung CV (ít nhất vài dòng gồm kỹ năng, "
    "dự án hay kinh nghiệm)."
)
NEED_JD_MESSAGE = (
    "Mình cần mô tả công việc: dán link tin tuyển dụng, hoặc dán nội dung JD (ít nhất vài dòng "
    "yêu cầu). Muốn đổi CV thì gõ \"đổi CV\"."
)
READY_MESSAGE = (
    "Bạn có thể bấm một gợi ý bên dưới hoặc gõ: **lập lộ trình học**, **gợi ý sửa CV**, "
    "**phỏng vấn thử**, **JD khác**, **đổi CV** — hoặc hỏi thêm về kết quả (ví dụ: \"vì sao "
    "tôi thiếu Docker?\", \"nên học SQL ở đâu?\")."
)
HELP_MESSAGE = (
    "Các bước: (1) gửi CV, (2) gửi link hoặc nội dung JD, (3) xem kết quả và tích kỹ năng bạn có "
    "mà CV chưa ghi, (4) chọn lập lộ trình học, gợi ý sửa CV hoặc phỏng vấn thử. Trong khi phỏng "
    "vấn, gõ câu trả lời của bạn; gõ \"dừng phỏng vấn\" để thoát."
)
ASK_NEW_JD_MESSAGE = (
    "Được, giữ CV hiện tại. Dán link hoặc nội dung JD mới nhé."
)
ASK_NEW_CV_MESSAGE = "Được, bắt đầu lại với CV mới. Đính kèm PDF hoặc dán nội dung CV nhé."
INTERVIEW_STOPPED_MESSAGE = "Đã dừng phỏng vấn thử. " + READY_MESSAGE
NOT_INTERVIEWING_MESSAGE = "Hiện không có phiên phỏng vấn nào đang chạy."
ONLY_ONE_PDF_MESSAGE = "Mình chỉ đọc một file PDF mỗi lần; đã dùng file đầu tiên."
