"""Mô hình dữ liệu dùng chung của nhóm matching: yêu cầu kỹ năng của JD và minh chứng trong CV.

Đây là nơi DUY NHẤT định nghĩa tập nhãn mức bắt buộc (LEVELS) và nhãn minh chứng (EVIDENCE)
theo data/gold/HUONG_DAN_GAN_NHAN.md mục 4.1 và mục 6. evaluation/gold_schema.py import lại
từ đây (giống taxonomy_io), để sản phẩm và công cụ đánh giá luôn dùng cùng một bộ nhãn.
Chiều phụ thuộc: evaluation/ -> career_rag/, không bao giờ ngược lại.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

# Thứ tự cố định (dùng cho bảng, ma trận nhầm lẫn); tập hợp dùng để kiểm tra thành viên.
LEVEL_LABELS: tuple[str, ...] = ("required", "preferred")
EVIDENCE_LABELS: tuple[str, ...] = ("evidenced", "partial", "missing")
LEVELS: frozenset[str] = frozenset(LEVEL_LABELS)
EVIDENCE: frozenset[str] = frozenset(EVIDENCE_LABELS)

# Chuỗi hiển thị cho người dùng.
LEVEL_DISPLAY: dict[str, str] = {"required": "Bắt buộc", "preferred": "Ưu tiên"}
EVIDENCE_DISPLAY: dict[str, str] = {
    "evidenced": "Có minh chứng",
    "partial": "Mới liệt kê hoặc chỉ có kỹ năng gần",
    "missing": "Chưa thấy trong CV",
}


@dataclass(frozen=True)
class SkillRequirement:
    """Một yêu cầu kỹ năng của JD, cùng dạng với một phần tử `skills` trong jd_skills.jsonl.

    `group` khác None khi JD cho chọn một trong nhiều kỹ năng (cùng mã nhóm).
    """

    canonical: str
    level: str
    raw: str = ""
    group: str | None = None

    def __post_init__(self) -> None:
        if not self.canonical.strip():
            raise ValueError("Yêu cầu kỹ năng thiếu canonical")
        if self.level not in LEVELS:
            raise ValueError(
                f"Mức '{self.level}' của '{self.canonical}' không hợp lệ; chỉ nhận {sorted(LEVELS)}"
            )

    @classmethod
    def from_dict(cls, record: Mapping[str, Any]) -> "SkillRequirement":
        """Dựng từ một phần tử `skills` của jd_skills.jsonl (khóa canonical, level, raw, group)."""
        return cls(
            canonical=str(record["canonical"]),
            level=str(record["level"]),
            raw=str(record.get("raw") or ""),
            group=record.get("group") or None,
        )


@dataclass(frozen=True)
class SkillEvidence:
    """Kết quả phân loại minh chứng cho MỘT yêu cầu kỹ năng trong một CV.

    - `quote`: đoạn chép nguyên văn từ CV làm căn cứ; rỗng khi `missing`.
    - `section`: mục CV chứa quote (chỉ bản rule-based điền), rỗng nếu không rõ.
    - `related_skill`: tên kỹ năng gần làm căn cứ cho nhãn `partial`, nếu có.
    - `quote_verified`: False khi backend đưa ra quote KHÔNG tìm thấy trong CV; khi đó nhãn
      đã bị hạ xuống `missing` và `note` ghi lý do. Không bao giờ giữ minh chứng bịa.
    - `backend`: tên bộ phân loại đã sinh ra kết quả ("rule" hoặc "llm").
    - `note`: giải thích ngắn bằng tiếng Việt, hiển thị được cho người dùng.
    """

    canonical: str
    evidence: str
    quote: str = ""
    section: str = ""
    related_skill: str | None = None
    quote_verified: bool = True
    backend: str = ""
    note: str = ""

    def __post_init__(self) -> None:
        if self.evidence not in EVIDENCE:
            raise ValueError(
                f"Nhãn minh chứng '{self.evidence}' không hợp lệ; chỉ nhận {sorted(EVIDENCE)}"
            )
        if self.evidence == "missing" and self.quote:
            raise ValueError(f"'{self.canonical}' là missing nên không được có quote")
        if self.evidence != "missing" and not self.quote.strip():
            raise ValueError(f"'{self.canonical}' là {self.evidence} nhưng thiếu quote làm căn cứ")


@runtime_checkable
class EvidenceClassifier(Protocol):
    """Giao diện chung của mọi bộ phân loại minh chứng (rule-based, LLM, ...).

    Cùng đầu vào, cùng đầu ra, để tuần 11 chạy hai backend trên cùng match_pairs rồi so.
    `classify` trả về đúng một SkillEvidence cho mỗi yêu cầu, giữ thứ tự `requirements`.
    """

    name: str

    def classify(
        self, cv_text: str, requirements: Sequence[SkillRequirement]
    ) -> list[SkillEvidence]:
        ...
