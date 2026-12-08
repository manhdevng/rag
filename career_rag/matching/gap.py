"""Bảng khoảng cách kỹ năng và mức độ phù hợp của CV với MỘT JD, dành cho chính người dùng.

Không xếp hạng ứng viên, không kết luận có nên tuyển hay không: điểm chỉ để người dùng biết
CV của mình đang thể hiện được bao nhiêu phần yêu cầu của JD đã chọn và nên bổ sung gì.

Công thức (mọi trọng số là hằng có tên bên dưới):

    mức độ phù hợp = Σ (trọng số mức × điểm minh chứng) / Σ trọng số mức

tính trên các "đơn vị yêu cầu": mỗi kỹ năng không thuộc nhóm là một đơn vị; mỗi nhóm
"chọn một trong nhiều" (cùng `group`) là MỘT đơn vị, lấy thành viên có minh chứng tốt nhất
(HUONG_DAN mục 6: bước so khớp tự xử lý "đáp ứng một trong nhóm"). Kết quả trong [0, 1].
Mỗi dòng của bảng ghi số điểm nó đóng góp, nên giải thích được từng kỹ năng góp bao nhiêu.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from career_rag.matching.schema import (
    EVIDENCE_DISPLAY,
    EVIDENCE_LABELS,
    LEVEL_DISPLAY,
    LEVEL_LABELS,
    SkillEvidence,
    SkillRequirement,
)

# Yêu cầu bắt buộc nặng gấp đôi yêu cầu ưu tiên: JD coi thiếu kỹ năng bắt buộc là thiếu
# điều kiện cơ bản, còn kỹ năng ưu tiên chỉ là điểm cộng. Tỉ lệ 2:1 là lựa chọn đơn giản
# nhất phản ánh thứ bậc đó; không hiệu chỉnh trên dữ liệu.
LEVEL_WEIGHTS: dict[str, float] = {"required": 2.0, "preferred": 1.0}

# Có minh chứng tính đủ; mới liệt kê (hoặc chỉ có kỹ năng gần) tính một nửa vì CV có nhắc
# nhưng chưa cho thấy đã dùng; chưa thấy tính 0.
EVIDENCE_CREDITS: dict[str, float] = {"evidenced": 1.0, "partial": 0.5, "missing": 0.0}

NO_REQUIREMENTS_MESSAGE = (
    "Chưa nhận diện được yêu cầu kỹ năng nào trong JD nên chưa tính mức độ phù hợp."
)


@dataclass(frozen=True)
class GapItem:
    """Một dòng của bảng khoảng cách.

    `counted` False nghĩa là kỹ năng thuộc nhóm "chọn một" và nhóm đã được tính theo
    thành viên khác; khi đó `points` = 0 và `note` nói rõ.
    """

    requirement: SkillRequirement
    evidence: SkillEvidence
    weight: float
    credit: float
    points: float
    max_points: float
    counted: bool
    note: str = ""

    @property
    def gap_points(self) -> float:
        """Phần điểm còn thiếu so với khi kỹ năng này có minh chứng đầy đủ."""
        return self.max_points - self.points


@dataclass(frozen=True)
class GapReport:
    """Bảng khoảng cách và mức độ phù hợp; `fit_score` None khi JD không có yêu cầu nào."""

    items: tuple[GapItem, ...]
    earned_points: float
    max_points: float
    message: str = ""

    @property
    def fit_score(self) -> float | None:
        if self.max_points <= 0:
            return None
        return self.earned_points / self.max_points

    def items_by(self, level: str | None = None, evidence: str | None = None) -> list[GapItem]:
        """Lọc dòng theo mức (required/preferred) và/hoặc nhãn minh chứng."""
        return [
            item for item in self.items
            if (level is None or item.requirement.level == level)
            and (evidence is None or item.evidence.evidence == evidence)
        ]

    def counts(self) -> dict[str, dict[str, int]]:
        """Số kỹ năng theo {mức: {nhãn minh chứng: số lượng}}."""
        return {
            level: {label: len(self.items_by(level, label)) for label in EVIDENCE_LABELS}
            for level in LEVEL_LABELS
        }

    def to_rows(self) -> list[dict[str, str]]:
        """Các dòng hiển thị (tiếng Việt), mỗi kỹ năng một dòng, giữ thứ tự yêu cầu của JD."""
        rows = []
        for item in self.items:
            rows.append({
                "Kỹ năng": item.requirement.canonical,
                "Mức yêu cầu": LEVEL_DISPLAY[item.requirement.level],
                "Minh chứng": EVIDENCE_DISPLAY[item.evidence.evidence],
                "Trích từ CV": item.evidence.quote,
                "Điểm đóng góp": f"{item.points:g}/{item.max_points:g}",
                "Ghi chú": " ".join(part for part in (item.evidence.note, item.note) if part),
            })
        return rows


def build_gap_report(
    requirements: Sequence[SkillRequirement], evidences: Sequence[SkillEvidence]
) -> GapReport:
    """Ghép yêu cầu của JD với kết quả phân loại minh chứng thành bảng khoảng cách.

    Báo ValueError nếu một kỹ năng yêu cầu xuất hiện hai lần hoặc chưa có kết quả phân loại,
    thay vì âm thầm coi là `missing`.
    """
    by_skill: dict[str, SkillEvidence] = {}
    for evidence in evidences:
        by_skill.setdefault(evidence.canonical, evidence)

    seen: set[str] = set()
    for requirement in requirements:
        if requirement.canonical in seen:
            raise ValueError(f"Kỹ năng '{requirement.canonical}' xuất hiện hai lần trong yêu cầu JD")
        seen.add(requirement.canonical)
        if requirement.canonical not in by_skill:
            raise ValueError(f"Chưa có kết quả phân loại minh chứng cho '{requirement.canonical}'")

    if not requirements:
        return GapReport(items=(), earned_points=0.0, max_points=0.0, message=NO_REQUIREMENTS_MESSAGE)

    # Gom đơn vị yêu cầu: kỹ năng lẻ là một đơn vị, mỗi group là một đơn vị.
    units: dict[str, list[SkillRequirement]] = {}
    for requirement in requirements:
        key = f"group:{requirement.group}" if requirement.group else f"skill:{requirement.canonical}"
        units.setdefault(key, []).append(requirement)

    items: dict[str, GapItem] = {}
    earned = 0.0
    total = 0.0
    for members in units.values():
        weight = max(LEVEL_WEIGHTS[member.level] for member in members)
        # Thành viên có minh chứng tốt nhất; bằng nhau thì lấy thành viên đứng trước trong JD.
        chosen = max(members, key=lambda m: EVIDENCE_CREDITS[by_skill[m.canonical].evidence])
        for member in members:
            evidence = by_skill[member.canonical]
            credit = EVIDENCE_CREDITS[evidence.evidence]
            counted = member is chosen
            note = ""
            if len(members) > 1:
                note = (
                    f"Thuộc nhóm chọn một ({member.group}); nhóm được tính theo {chosen.canonical}."
                )
            items[member.canonical] = GapItem(
                requirement=member,
                evidence=evidence,
                weight=weight,
                credit=credit,
                points=weight * credit if counted else 0.0,
                max_points=weight if counted else 0.0,
                counted=counted,
                note=note,
            )
        earned += weight * EVIDENCE_CREDITS[by_skill[chosen.canonical].evidence]
        total += weight

    ordered = tuple(items[requirement.canonical] for requirement in requirements)
    return GapReport(items=ordered, earned_points=earned, max_points=total)
