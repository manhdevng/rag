"""Trích kỹ năng JD bằng luật: đường lui khi không gọi được mô hình (thiếu khóa, hết hạn mức, lỗi mạng).

Bộ trích này thay đúng chỗ của skill_extractor.extract_jd_skills: nhận các JDLine do
jd_requirements.select_lines chọn, trả danh sách JDSkillItem. Mọi bước sau (kiểm tra tên có thật
trong dòng, luật từ giảm nhẹ, nhóm "chọn một", chuẩn hóa, khử trùng lặp) giữ nguyên trong
jd_requirements.extract_requirements, nên kết quả của hai bộ trích đi qua cùng một khâu kiểm tra.

Cách làm, không gọi mạng:
- Tập cách viết cần dò: tên chuẩn và alias của các kỹ năng thuộc vị trí `position` trong danh mục
  (vị trí khác: mọi kỹ năng của danh mục).
- Mỗi dòng: tìm mọi cách viết như một từ trọn vẹn (cv_sections.term_pattern, cùng luật với khi
  tìm kỹ năng trong CV: 'Java' không khớp 'JavaScript', tên từ 2 ký tự trở xuống phân biệt hoa
  thường). Các lần khớp chồng nhau thì giữ lần dài hơn ('Spring Boot' thắng 'Spring').
- `name` là đoạn chữ nguyên văn trong dòng; `level` là preferred nếu dòng ở mục ưu tiên, còn lại
  required (jd_requirements áp luật từ giảm nhẹ theo mệnh đề sau đó); `kind` là tool khi nhóm của
  kỹ năng trong danh mục là công cụ, framework hoặc ngôn ngữ lập trình, còn lại other (dòng ở mục
  mô tả công việc chỉ nhận tool, như với mô hình).

Giới hạn đã biết (ghi lên giao diện qua ui/display.py):
- Chỉ tìm được kỹ năng ĐÃ CÓ trong danh mục; kỹ năng JD nhắc tới mà danh mục chưa có bị bỏ sót,
  nên không bao giờ có mục "chưa chuẩn hóa được" như khi dùng mô hình.
- Không phân biệt được một kỹ năng thật sự được yêu cầu với kỹ năng chỉ được nhắc chung chung
  trong câu ("làm việc trong môi trường Agile" vẫn nhận Agile nếu dòng thuộc mục yêu cầu).
- Một mệnh đề có từ giảm nhẹ thì mọi kỹ năng trong mệnh đề đều thành preferred, vì luật không biết
  từ giảm nhẹ đi với kỹ năng nào ("Python, biết Docker là lợi thế" → cả hai preferred).
"""
from __future__ import annotations

from collections.abc import Callable, Sequence

from career_rag.extraction.skill_extractor import JD_SECTION_PREFERRED, JDLine, JDSkillItem
from career_rag.matching.cv_sections import term_pattern
from career_rag.matching.normalizer import SkillEntry, SkillTaxonomy

METHOD_LLM = "llm"
METHOD_RULES = "rules"

# Nhóm trong cột category của danh mục được coi là "tool" (công cụ, công nghệ có tên riêng).
TOOL_CATEGORIES: frozenset[str] = frozenset({"cong_cu", "framework", "ngon_ngu_lap_trinh"})


def _terms(entries: Sequence[SkillEntry]) -> list[tuple[str, SkillEntry]]:
    """(cách viết, kỹ năng) cho mọi tên chuẩn và alias, bỏ trùng cách viết."""
    seen: set[str] = set()
    terms: list[tuple[str, SkillEntry]] = []
    for entry in entries:
        for term in (entry.canonical, *entry.aliases):
            term = " ".join(term.split())
            if term and term.casefold() not in seen:
                seen.add(term.casefold())
                terms.append((term, entry))
    return terms


def find_skill_mentions(
    text: str, terms: Sequence[tuple[str, SkillEntry]]
) -> list[tuple[int, int, SkillEntry]]:
    """Các lần nhắc kỹ năng trong `text`, không chồng nhau, theo thứ tự xuất hiện."""
    found: list[tuple[int, int, SkillEntry]] = []
    for term, entry in terms:
        for match in term_pattern(term).finditer(text):
            found.append((match.start(), match.end(), entry))
    found.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    kept: list[tuple[int, int, SkillEntry]] = []
    for start, end, entry in found:
        if not kept or start >= kept[-1][1]:
            kept.append((start, end, entry))
    return kept


def make_rule_extractor(
    taxonomy: SkillTaxonomy, position: str, custom_position: bool = False
) -> Callable[[Sequence[JDLine]], list[JDSkillItem]]:
    """Hàm trích kỹ năng JD bằng luật, cùng chữ ký với skill_extractor.extract_jd_skills."""
    entries = [
        entry for entry in taxonomy.entries.values()
        if custom_position or position in entry.positions
    ]
    terms = _terms(entries)

    def extract(lines: Sequence[JDLine]) -> list[JDSkillItem]:
        items: list[JDSkillItem] = []
        for line in lines:
            level = "preferred" if line.section == JD_SECTION_PREFERRED else "required"
            for start, end, entry in find_skill_mentions(line.text, terms):
                items.append(JDSkillItem(
                    name=line.text[start:end], line=line.number, level=level,
                    kind="tool" if entry.category in TOOL_CATEGORIES else "other",
                ))
        return items

    return extract
