"""Phân loại minh chứng kỹ năng bằng luật, không cần mạng — mốc so sánh cho bản LLM (chỉ số 3).

Theo định nghĩa ở data/gold/HUONG_DAN_GAN_NHAN.md mục 6, xét từng chỗ CV nhắc kỹ năng:

- Ở mục dự án hoặc kinh nghiệm, trên dòng có động từ hành động, có kết quả định lượng,
  hoặc là dòng liệt kê công nghệ của dự án ("Công nghệ: Python, FastAPI") → `evidenced`.
- Ở mục chứng chỉ → `evidenced` (hướng dẫn: chứng chỉ ghi rõ tên kỹ năng và tổ chức cấp;
  luật KHÔNG kiểm tra được tên tổ chức cấp, xem câu hỏi mở trong báo cáo).
- Mọi chỗ nhắc khác (mục kỹ năng, môn học, khóa học, học vấn, mục tiêu, phần đầu CV, hoặc
  dòng ở mục dự án mà không có tín hiệu trên) → `partial`.
- Không thấy kỹ năng, nhưng có MINH CHỨNG (`evidenced`) cho một kỹ năng gần → `partial`.
- Còn lại → `missing`.

Nhiều chỗ nhắc thì lấy mức cao nhất; quote là dòng đầu tiên đạt mức đó.

Kỹ năng mềm không có luật riêng: "Kỹ năng giao tiếp tốt" ở mục kỹ năng tự thành `partial`,
còn "Trưởng nhóm 4 người" chỉ thành `evidenced` nếu danh mục khai báo alias phù hợp.

Kỹ năng gần: danh mục hiện chỉ có cột `category`, chưa có cột biểu diễn quan hệ "thay thế
được cho nhau". Module KHÔNG tự suy ra từ category (cùng category chưa chắc thay thế được,
ví dụ Python và SQL). Thay vào đó nhận bảng quan hệ tùy chọn `related_skills`, dựng bằng
build_related_skills()
(đọc từ data/gold/skills/related_skills.csv bằng related_skills.load_related_skills());
không truyền thì không xét kỹ năng gần.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence

from career_rag.matching.cv_sections import (
    SECTION_CERTIFICATIONS,
    WORK_SECTIONS,
    CVLine,
    find_mentions,
    quote_from_line,
    split_sections,
)
from career_rag.matching.normalizer import SkillTaxonomy
from career_rag.matching.schema import SkillEvidence, SkillRequirement

BACKEND_NAME = "rule"

# Động từ hành động (đã casefold), tiếng Việt và tiếng Anh.
ACTION_VERBS: tuple[str, ...] = (
    "xây dựng", "phát triển", "thiết kế", "triển khai", "lập trình", "viết", "tối ưu",
    "sử dụng", "dùng", "áp dụng", "tích hợp", "phân tích", "làm sạch", "trực quan hóa",
    "trực quan hoá", "tự động hóa", "tự động hoá", "quản lý", "vận hành", "thực hiện",
    "tạo", "dựng", "cài đặt", "cấu hình", "kiểm thử", "lập", "chạy", "đo lường", "nghiên cứu",
    "chuyển đổi", "di chuyển", "bảo trì", "sửa lỗi", "tăng", "giảm", "đạt", "dẫn dắt",
    "trưởng nhóm", "điều phối", "đào tạo", "hướng dẫn", "báo cáo", "lên kế hoạch",
    "built", "build", "developed", "develop", "designed", "design", "implemented",
    "implement", "deployed", "deploy", "wrote", "written", "used", "using", "created",
    "optimized", "analyzed", "analysed", "automated", "managed", "led", "integrated",
    "migrated", "maintained", "improved", "reduced", "increased", "achieved", "launched",
    "configured", "tested", "ran",
)
_ACTION_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(verb) for verb in ACTION_VERBS) + r")(?!\w)"
)
# Kết quả định lượng: "30%", "2.000 người dùng", "500 users", "x3".
_RESULT_RE = re.compile(
    r"\d[\d.,]*\s*(?:%|người|users?|khách|lượt|đơn|giờ|ms|requests?|records?|dòng|bản ghi)"
    r"|(?<!\w)x\d+(?!\w)"
)
# Dòng liệt kê công nghệ của một dự án: nêu đích danh công cụ đã dùng trong dự án cụ thể.
_TECH_STACK_RE = re.compile(
    r"^[\-\*•–‣▪►·]*\s*(?:công nghệ|công cụ|tech stack|technologies|technology|stack|"
    r"môi trường|tools?)\s*(?:sử dụng|used)?\s*:"
)


def has_usage_signal(line: str) -> bool:
    """True nếu dòng cho thấy kỹ năng đã được dùng: động từ hành động, kết quả, hoặc dòng công nghệ."""
    key = line.casefold()
    return bool(_ACTION_RE.search(key) or _RESULT_RE.search(key) or _TECH_STACK_RE.search(key))


def build_related_skills(
    pairs: Iterable[tuple[str, str]], taxonomy: SkillTaxonomy | None = None
) -> dict[str, frozenset[str]]:
    """Dựng bảng kỹ năng gần (đối xứng) từ các cặp do sinh viên quyết định.

    Ví dụ [("PostgreSQL", "MySQL")] → PostgreSQL gần MySQL và ngược lại. Nếu truyền
    `taxonomy`, kiểm tra cả hai kỹ năng có trong danh mục và cùng `category` khác rỗng
    (HUONG_DAN mục 6: khác category thì không tính là gần); sai thì báo ValueError.
    """
    related: dict[str, set[str]] = {}
    errors: list[str] = []
    for left, right in pairs:
        if left == right:
            errors.append(f"cặp ({left}, {right}) trùng nhau")
            continue
        if taxonomy is not None:
            missing = [name for name in (left, right) if name not in taxonomy]
            if missing:
                errors.append(f"cặp ({left}, {right}): không có trong danh mục: {', '.join(missing)}")
                continue
            left_cat = taxonomy.entries[left].category
            right_cat = taxonomy.entries[right].category
            if not left_cat or left_cat != right_cat:
                errors.append(
                    f"cặp ({left}, {right}) khác category ('{left_cat}' và '{right_cat}')"
                )
                continue
        related.setdefault(left, set()).add(right)
        related.setdefault(right, set()).add(left)
    if errors:
        raise ValueError("Bảng kỹ năng gần không hợp lệ:\n- " + "\n- ".join(errors))
    return {skill: frozenset(others) for skill, others in related.items()}


class RuleBasedEvidenceClassifier:
    """Bộ phân loại minh chứng theo vị trí kỹ năng xuất hiện trong CV; xem docstring module.

    - `taxonomy`: nếu có, tìm cả alias của kỹ năng chuẩn; không có thì chỉ tìm tên chuẩn.
    - `related_skills`: bảng kỹ năng gần {canonical: {canonical gần, ...}}, tùy chọn.
    """

    name = BACKEND_NAME

    def __init__(
        self,
        taxonomy: SkillTaxonomy | None = None,
        related_skills: Mapping[str, Iterable[str]] | None = None,
    ) -> None:
        self.taxonomy = taxonomy
        self.related_skills = {
            skill: tuple(sorted(others)) for skill, others in (related_skills or {}).items()
        }

    def _terms(self, canonical: str) -> list[str]:
        terms = [canonical]
        if self.taxonomy is not None and canonical in self.taxonomy:
            terms.extend(self.taxonomy.entries[canonical].aliases)
        return terms

    def _direct(self, canonical: str, lines: Sequence[CVLine]) -> SkillEvidence | None:
        """Minh chứng trực tiếp cho `canonical`, None nếu CV không nhắc."""
        best: SkillEvidence | None = None
        for line, match in find_mentions(lines, self._terms(canonical)):
            quote = quote_from_line(line.text, match)
            if line.section in WORK_SECTIONS and has_usage_signal(line.text):
                return SkillEvidence(
                    canonical, "evidenced", quote, section=line.section, backend=self.name,
                    note="Được nhắc trong mô tả dự án/kinh nghiệm kèm việc đã làm hoặc kết quả.",
                )
            if line.section == SECTION_CERTIFICATIONS:
                return SkillEvidence(
                    canonical, "evidenced", quote, section=line.section, backend=self.name,
                    note="Được nhắc trong mục chứng chỉ.",
                )
            if best is None:
                best = SkillEvidence(
                    canonical, "partial", quote, section=line.section, backend=self.name,
                    note="Chỉ được liệt kê, chưa thấy bối cảnh sử dụng cụ thể.",
                )
        return best

    def classify_one(self, cv_text: str, requirement: SkillRequirement) -> SkillEvidence:
        """Phân loại một yêu cầu; tiện cho thử nhanh, còn chạy hàng loạt thì dùng classify()."""
        return self.classify(cv_text, [requirement])[0]

    def classify(
        self, cv_text: str, requirements: Sequence[SkillRequirement]
    ) -> list[SkillEvidence]:
        """Một SkillEvidence cho mỗi yêu cầu, giữ thứ tự `requirements`."""
        lines = split_sections(cv_text)
        results: list[SkillEvidence] = []
        for requirement in requirements:
            canonical = requirement.canonical
            direct = self._direct(canonical, lines)
            if direct is not None:
                results.append(direct)
                continue
            results.append(self._via_related(canonical, lines))
        return results

    def _via_related(self, canonical: str, lines: Sequence[CVLine]) -> SkillEvidence:
        for related in self.related_skills.get(canonical, ()):
            found = self._direct(related, lines)
            if found is not None and found.evidence == "evidenced":
                return SkillEvidence(
                    canonical, "partial", found.quote, section=found.section,
                    related_skill=related, backend=self.name,
                    note=f"Chưa thấy {canonical}, nhưng có minh chứng cho kỹ năng gần {related}.",
                )
        return SkillEvidence(
            canonical, "missing", backend=self.name, note="Không thấy kỹ năng này trong CV."
        )
