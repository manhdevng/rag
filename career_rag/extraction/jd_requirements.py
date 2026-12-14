"""Biến văn bản JD thành danh sách yêu cầu kỹ năng chuẩn (SkillRequirement) để so khớp.

Bám data/gold/HUONG_DAN_GAN_NHAN.md mục 3 và 4.1. Các bước:

1. Tách mục bằng jd_parser.parse_job_description (rule-based, không gọi mô hình). Lấy ba loại
   dòng: mục yêu cầu, mục ưu tiên, mục mô tả công việc/trách nhiệm (nhận theo từ khóa tiêu
   đề, xem DESCRIPTION_KEYWORDS). Mục quyền lợi, giới thiệu công ty... luôn bỏ.
   - JD không có tiêu đề nào (mọi dòng nằm trong `untitled`): coi mọi dòng là mục yêu cầu,
     kèm cảnh báo.
   - JD có tiêu đề nhưng không có mục yêu cầu/ưu tiên: chỉ dùng mục mô tả (nếu có), kèm
     cảnh báo; không có cả mục mô tả thì trả rỗng, không gọi mô hình.
2. Trích kỹ năng bằng MỘT lần gọi mô hình cho cả JD (skill_extractor.extract_jd_skills, có
   cache đĩa). Mô hình trả mỗi kỹ năng kèm số dòng, mức và loại (tool/other). Test truyền
   `extractor` giả để không gọi mạng. Khi không gọi được mô hình, ui/service.py truyền bộ trích
   bằng luật (jd_rules.make_rule_extractor), cùng kiểu đầu ra, đi qua đúng các bước dưới đây.
3. Kiểm tra từng mục mô hình trả (không tin mặc định):
   - Tên phải xuất hiện trong dòng mô hình ghi (hoặc, nếu không, trong một dòng ứng viên
     khác; khi đó dùng dòng đó). Không thấy ở đâu → bỏ, ghi vào `dropped` (chống bịa).
   - Dòng thuộc mục mô tả: chỉ nhận `kind == "tool"` (HUONG_DAN 4.1: công cụ, công nghệ nêu
     đích danh như việc phải làm). Kỹ năng mềm, phương pháp, hoạt động chung chung bị bỏ.
4. Mức của từng kỹ năng (mô hình đề xuất, luật quyết định khi mâu thuẫn):
   - Dòng ở mục ưu tiên → `preferred`, bất kể mô hình nói gì (tiêu đề "Ưu tiên").
   - Chia dòng thành mệnh đề theo ';' và '.' (dấu chấm cuối câu, không phải dấu chấm trong
     'Node.js'). Mệnh đề KHÔNG có từ giảm nhẹ → `required`, bất kể mô hình nói gì (HUONG_DAN:
     preferred cần từ giảm nhẹ hoặc tiêu đề ưu tiên).
   - Mệnh đề CÓ từ giảm nhẹ: nếu mô hình đánh `preferred` cho ít nhất một kỹ năng trong mệnh
     đề đó thì theo mô hình cho từng kỹ năng (mô hình phân biệt được "Python, biết Docker là
     lợi thế"); nếu mô hình đánh `required` cho mọi kỹ năng trong mệnh đề (bỏ sót từ giảm
     nhẹ) thì luật thắng: mọi kỹ năng trong mệnh đề → `preferred`.
   Áp như nhau cho mục yêu cầu và mục mô tả (HUONG_DAN: từ giảm nhẹ ở bất kỳ phần nào).
5. Chuẩn hóa bằng danh mục (SkillTaxonomy.normalize, giới hạn trong vị trí). Tên không ánh
   xạ được mà có '/' thì thử tách, chỉ nhận khi mọi phần đều ánh xạ được.
6. Kỹ năng không chuẩn hóa được → `unmapped`, chỉ hiển thị, KHÔNG vào chấm điểm (không có
   tên chuẩn thì không có alias để tìm trong CV, không có học liệu gắn kỹ năng).
7. Khử trùng lặp theo tên chuẩn: `required` thắng `preferred`; cùng mức thì bản ở mục
   yêu cầu/ưu tiên thắng bản ở mục mô tả công việc; vẫn ngang thì bản đứng riêng thắng bản
   nằm trong nhóm "chọn một"; còn lại lấy lần xuất hiện đầu.
   (Thứ hai là quy tắc thêm sau lần chạy thử: mô tả "Làm việc với PostgreSQL" cộng yêu cầu
   "PostgreSQL hoặc MySQL" thì giữ nhóm chọn một, vì mục yêu cầu là chỗ JD nói ứng viên cần
   gì; trước đây bản đứng riêng ở mục mô tả làm vỡ nhóm.)

Nhóm "chọn một" (mục 3, 4.2), bảo thủ, chỉ trong CÙNG MỘT DÒNG: dạng "A, B, ... hoặc Z" —
giữa các kỹ năng chỉ có dấu phẩy, chỗ nối cuối là "hoặc"/"or". Có từ nào khác ("và", "(",
"/", "và/hoặc") thì không nhóm. Thành viên chưa có trong danh mục bị bỏ khỏi nhóm (kèm cảnh
báo); nhóm còn dưới hai thành viên thì giải.

Số lần gọi mô hình: tối đa 1 lần cho mỗi JD (0 lần nếu không có dòng nào để đọc).

Giới hạn đã biết:
- Từ khóa tiêu đề mục mô tả là danh sách cố định; tiêu đề lạ thì mục đó không được đọc.
- Phân biệt "việc phải làm" với câu chung chung ở mục mô tả do mô hình quyết định (qua
  `kind` và hướng dẫn trong prompt); luật chỉ chặn được loại `other`, không chặn được một
  công cụ bị nhắc chung chung ("tìm hiểu các công nghệ như Kafka").
- Mệnh đề chỉ tách theo ';' và '.': "Python, Docker là lợi thế" là MỘT mệnh đề, nên khi mô
  hình không phân biệt thì cả hai thành `preferred`.
- Nhóm "chọn một" chỉ nhận ra khi tên xuất hiện nguyên văn trong dòng; "một trong các ngôn
  ngữ Java, Go, Python" (không có "hoặc") không được nhận ra.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from career_rag.errors import (
    EMPTY_JD_MESSAGE,
    UNSUPPORTED_POSITION_MESSAGE,
    EmptyJDError,
    UnsupportedPositionError,
)
from career_rag.extraction.jd_parser import (  # noqa: F401  (tái xuất cho mã cũ)
    DESCRIPTION_KEYWORDS,
    NON_DESCRIPTION_KEYWORDS,
    JDSections,
    parse_job_description,
)
from career_rag.extraction.skill_extractor import (
    JD_SECTION_DESCRIPTION,
    JD_SECTION_PREFERRED,
    JD_SECTION_REQUIRED,
    JDLine,
    JDSkillItem,
)
from career_rag.matching.cv_sections import normalize_text, term_pattern
from career_rag.matching.normalizer import SkillTaxonomy, clean_skill_name, match_key
from career_rag.matching.schema import SkillRequirement

JDSkillExtractor = Callable[[Sequence[JDLine]], Sequence[JDSkillItem]]

# Từ giảm nhẹ (HUONG_DAN mục 4.1), không phân biệt hoa thường, theo ranh giới từ.
# Thêm dạng không dấu vì JD dán từ một số trang bị mất dấu.
SOFTENING_PHRASES: tuple[str, ...] = (
    "ưu tiên", "lợi thế", "điểm cộng", "uu tien", "loi the", "diem cong",
    "nice to have", "nice-to-have", "a plus", "is a plus", "preferred", "bonus",
)
_SOFTENING_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(p) for p in SOFTENING_PHRASES) + r")(?!\w)", re.IGNORECASE
)
# Ranh giới mệnh đề: ';' hoặc '.' đứng cuối câu (theo sau là khoảng trắng hoặc hết dòng).
_CLAUSE_BREAK_RE = re.compile(r";|\.(?=\s|$)")

_COMMA_GAP_RE = re.compile(r"^\s*,\s*$")
_OR_GAP_RE = re.compile(r"^\s*,?\s*(?:hoặc|hoac|or)\s*$", re.IGNORECASE)

NO_SECTIONS_WARNING = (
    "Không tìm thấy mục 'Yêu cầu' hay 'Ưu tiên' trong JD; hệ thống đọc toàn bộ nội dung JD "
    "và coi kỹ năng là bắt buộc, trừ chỗ có từ như 'ưu tiên', 'lợi thế'. Nên kiểm tra lại."
)
DESCRIPTION_ONLY_WARNING = (
    "JD không có mục 'Yêu cầu' hay 'Ưu tiên' nhận diện được; hệ thống chỉ lấy công cụ, công "
    "nghệ nêu đích danh trong phần mô tả công việc."
)
NO_REQUIREMENT_SECTION_WARNING = (
    "JD có tiêu đề mục nhưng không có mục 'Yêu cầu', 'Ưu tiên' hay 'Mô tả công việc' nào nhận "
    "diện được, nên chưa trích được yêu cầu kỹ năng. Hãy thêm tiêu đề như 'Yêu cầu:' trước "
    "danh sách yêu cầu."
)
UNMAPPED_WARNING = (
    "{count} kỹ năng chưa có trong danh mục của vị trí này nên chỉ hiển thị, không tính vào "
    "mức độ phù hợp: {names}."
)
DROPPED_WARNING = (
    "Đã bỏ {count} kỹ năng mô hình đề xuất nhưng không tìm thấy nguyên văn trong JD: {names}."
)
KEPT_RAW_WARNING = (
    "{count} kỹ năng chưa có trong danh mục nên được giữ nguyên tên như trong JD (vẫn so khớp "
    "với CV, nhưng chưa có học liệu gắn sẵn trong kho): {names}."
)
GROUP_UNMAPPED_WARNING = (
    "Dòng \"{line}\" cho chọn một trong nhiều kỹ năng, nhưng {names} chưa có trong danh mục; "
    "nếu bạn đáp ứng bằng kỹ năng đó, hệ thống chưa ghi nhận được."
)


@dataclass(frozen=True)
class UnmappedSkill:
    """Kỹ năng trích được từ JD nhưng không có tên chuẩn trong danh mục của vị trí."""

    raw: str
    level: str


@dataclass(frozen=True)
class JDRequirements:
    """Kết quả trích yêu cầu từ một JD.

    - `requirements`: yêu cầu đã chuẩn hóa, không trùng tên chuẩn, theo thứ tự xuất hiện;
      đầu vào cho bộ phân loại minh chứng và bảng khoảng cách.
    - `unmapped`: kỹ năng không chuẩn hóa được, chỉ để hiển thị.
    - `dropped`: tên mô hình đề xuất mà không có trong JD (đã bỏ).
    - `lines`: các dòng đã đưa cho mô hình; `warnings`: cảnh báo cho người dùng.
    - `custom_position`: True khi vị trí không có trong danh mục ("vị trí khác"); khi đó
      `position` là tên vị trí dạng văn bản và `requirements` có thể chứa tên kỹ năng giữ
      nguyên như JD viết (không phải tên chuẩn của danh mục), liệt kê ở `kept_raw`.
    """

    position: str
    requirements: tuple[SkillRequirement, ...]
    unmapped: tuple[UnmappedSkill, ...] = ()
    dropped: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    lines: tuple[JDLine, ...] = ()
    sections: JDSections = field(default_factory=JDSections)
    custom_position: bool = False
    kept_raw: tuple[str, ...] = ()

    def by_level(self, level: str) -> list[SkillRequirement]:
        return [requirement for requirement in self.requirements if requirement.level == level]


@dataclass
class _Item:
    """Một kỹ năng đã kiểm tra: tên gốc, dòng chứa nó, mức sau khi áp luật."""

    name: str
    line: JDLine
    level: str
    order: int
    span: tuple[int, int] | None = None


@dataclass(frozen=True)
class _Occurrence:
    canonical: str
    level: str
    raw: str
    group: str | None
    order: int
    section: str = JD_SECTION_REQUIRED


def has_softening(text: str) -> bool:
    """True nếu đoạn văn có từ giảm nhẹ (HUONG_DAN 4.1)."""
    return bool(_SOFTENING_RE.search(normalize_text(text)))


def is_description_heading(heading: str) -> bool:
    """True nếu tiêu đề mục là mô tả công việc/trách nhiệm (không phải quyền lợi, công ty...)."""
    key = normalize_text(heading).casefold()
    if any(word in key for word in NON_DESCRIPTION_KEYWORDS):
        return False
    return any(word in key for word in DESCRIPTION_KEYWORDS)


def select_lines(sections: JDSections) -> tuple[list[JDLine], list[str]]:
    """Các dòng JD đưa cho mô hình (đánh số từ 1, kèm mục) và cảnh báo (xem docstring module)."""
    pairs: list[tuple[str, str]] = []
    warnings: list[str] = []
    description = [
        line for heading, lines in sections.other_sections.items()
        if is_description_heading(heading) for line in lines
    ]
    if sections.required or sections.preferred:
        pairs += [(JD_SECTION_DESCRIPTION, line) for line in description]
        pairs += [(JD_SECTION_REQUIRED, line) for line in sections.required]
        pairs += [(JD_SECTION_PREFERRED, line) for line in sections.preferred]
    elif sections.untitled and not sections.other_sections:
        pairs += [(JD_SECTION_REQUIRED, line) for line in sections.untitled]
        warnings.append(NO_SECTIONS_WARNING)
    elif description:
        pairs += [(JD_SECTION_DESCRIPTION, line) for line in description]
        warnings.append(DESCRIPTION_ONLY_WARNING)
    else:
        warnings.append(NO_REQUIREMENT_SECTION_WARNING)
    lines = [JDLine(number, section, text) for number, (section, text) in enumerate(pairs, start=1)]
    return lines, warnings


def _find(name: str, text: str) -> tuple[int, int] | None:
    """Vị trí của `name` trong dòng: khớp trọn từ, hoặc (tên dài hơn 2 ký tự) không phân biệt hoa thường."""
    name = normalize_text(name).strip()
    if not name:
        return None
    match = term_pattern(name).search(text)
    if match:
        return match.start(), match.end()
    if len(name) > 2:
        index = text.casefold().find(name.casefold())
        if index >= 0:
            return index, index + len(name)
    return None


def _clause_bounds(text: str) -> list[tuple[int, int]]:
    bounds: list[tuple[int, int]] = []
    start = 0
    for match in _CLAUSE_BREAK_RE.finditer(text):
        bounds.append((start, match.end()))
        start = match.end()
    bounds.append((start, len(text)))
    return bounds


def _verify(
    raw_items: Sequence[JDSkillItem], lines: Sequence[JDLine]
) -> tuple[list[_Item], list[str]]:
    """Giữ mục có tên thật trong JD, bỏ mục không phải công cụ ở mục mô tả; trả (mục, tên bị bỏ)."""
    by_number = {line.number: line for line in lines}
    items: list[_Item] = []
    dropped: list[str] = []
    seen: set[tuple[str, int]] = set()
    for raw in raw_items:
        name = " ".join(str(raw.name).split())
        if not name:
            continue
        line = by_number.get(raw.line)
        span = _find(name, line.text) if line else None
        if span is None:
            line = next((other for other in lines if _find(name, other.text)), None)
            span = _find(name, line.text) if line else None
        if line is None or span is None:
            dropped.append(name)
            continue
        if line.section == JD_SECTION_DESCRIPTION and raw.kind != "tool":
            continue
        key = (match_key(name), line.number)
        if key in seen:
            continue
        seen.add(key)
        items.append(_Item(name, line, raw.level, len(items), span))
    return items, dropped


def _apply_levels(items: Sequence[_Item]) -> None:
    """Quyết định mức từng kỹ năng theo luật ở docstring module (bước 4), sửa tại chỗ."""
    by_clause: dict[tuple[int, int], list[_Item]] = {}
    for item in items:
        if item.line.section == JD_SECTION_PREFERRED:
            item.level = "preferred"
            continue
        bounds = _clause_bounds(item.line.text)
        index = next(
            (i for i, (start, end) in enumerate(bounds) if item.span and start <= item.span[0] < end),
            0,
        )
        by_clause.setdefault((item.line.number, index), []).append(item)
    for (number, index), members in by_clause.items():
        start, end = _clause_bounds(members[0].line.text)[index]
        if not has_softening(members[0].line.text[start:end]):
            for item in members:
                item.level = "required"
        elif not any(item.level == "preferred" for item in members):
            for item in members:
                item.level = "preferred"


def find_choice_groups(line: str, raws: Sequence[str]) -> list[list[str]]:
    """Các nhóm "chọn một" trong một dòng, mỗi nhóm là danh sách cách viết theo thứ tự.

    Dạng "A, B, ... hoặc Z": phần chữ giữa chỉ là dấu phẩy, riêng chỗ nối cuối là
    "hoặc"/"or"; "A hoặc B hoặc C" cũng là một nhóm.
    """
    text = normalize_text(line)
    found: list[tuple[int, int, str]] = []
    for raw in raws:
        if raw.strip():
            for match in term_pattern(raw).finditer(text):
                found.append((match.start(), match.end(), raw))
    found.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    mentions: list[tuple[int, int, str]] = []
    for start, end, raw in found:
        if not mentions or start >= mentions[-1][1]:
            mentions.append((start, end, raw))

    groups: list[list[str]] = []
    start = 0  # đầu chuỗi nối bằng dấu phẩy hiện tại
    open_group: list[str] | None = None  # nhóm vừa đóng bằng "hoặc", còn nối tiếp được
    for index in range(1, len(mentions)):
        gap = text[mentions[index - 1][1]:mentions[index][0]]
        raw = mentions[index][2]
        if _COMMA_GAP_RE.match(gap):
            if open_group is not None:  # "A hoặc B, C ...": C mở chuỗi mới
                open_group = None
                start = index
            continue
        if _OR_GAP_RE.match(gap):
            if open_group is not None:  # "A hoặc B hoặc C"
                open_group.append(raw)
            else:
                open_group = [item for _, _, item in mentions[start:index + 1]]
                groups.append(open_group)
            continue
        open_group = None
        start = index
    return [group for group in groups if len({match_key(raw) for raw in group}) >= 2]


def _normalize_raw(
    raw: str, position: str, taxonomy: SkillTaxonomy,
    custom: bool = False, raw_forms: dict[str, str] | None = None,
) -> list[tuple[str, str]]:
    """[(cách viết, tên chuẩn)] cho một cách viết; rỗng nếu không ánh xạ được.

    `custom` (vị trí khác): chuẩn hóa trên mọi vị trí của danh mục (normalize_any_position);
    không chuẩn hóa được thì giữ tên đã làm sạch. `raw_forms` gom các cách viết chỉ khác hoa
    thường về một dạng (dạng gặp trước).
    """
    if custom:
        lookup = taxonomy.normalize_any_position
    else:
        def lookup(text: str) -> str | None:
            return taxonomy.normalize(text, position)

    canonical = lookup(raw)
    if canonical is not None:
        return [(raw, canonical)]
    if "/" in raw:
        parts = [part.strip() for part in raw.split("/") if part.strip()]
        mapped = [(part, lookup(part)) for part in parts]
        if len(parts) >= 2 and all(canonical for _, canonical in mapped):
            return [(part, canonical) for part, canonical in mapped]  # type: ignore[misc]
    if custom:
        name = clean_skill_name(raw)
        key = match_key(name)
        if key:
            if raw_forms is not None:
                name = raw_forms.setdefault(key, name)
            return [(raw, name)]
    return []


def _occurrences(
    items: Sequence[_Item], position: str, taxonomy: SkillTaxonomy,
    unmapped: list[UnmappedSkill], warnings: list[str], custom: bool = False,
) -> list[_Occurrence]:
    """Chuẩn hóa từng mục và gán nhóm "chọn một" theo dòng."""
    raw_forms: dict[str, str] = {}
    mapped = {
        id(item): _normalize_raw(item.name, position, taxonomy, custom, raw_forms) for item in items
    }
    for item in items:
        if not mapped[id(item)]:
            unmapped.append(UnmappedSkill(item.name, item.level))

    by_line: dict[int, list[_Item]] = {}
    for item in items:
        by_line.setdefault(item.line.number, []).append(item)
    group_of: dict[int, str] = {}  # id(item) -> mã nhóm
    counter = 0
    for number, members in by_line.items():
        text = members[0].line.text
        by_name = {member.name: member for member in members}
        for names in find_choice_groups(text, list(by_name)):
            missing = [name for name in names if not mapped[id(by_name[name])]]
            if missing:
                warnings.append(GROUP_UNMAPPED_WARNING.format(
                    line=text, names=", ".join(f"'{name}'" for name in missing)
                ))
            present = [by_name[name] for name in names if mapped[id(by_name[name])]]
            if len({c for member in present for _, c in mapped[id(member)]}) >= 2:
                counter += 1
                for member in present:
                    group_of[id(member)] = f"g{counter}"

    occurrences: list[_Occurrence] = []
    for item in sorted(items, key=lambda it: (it.line.number, it.span or (0, 0))):
        for part, canonical in mapped[id(item)]:
            occurrences.append(_Occurrence(
                canonical, item.level, part, group_of.get(id(item)), len(occurrences),
                item.line.section,
            ))
    return occurrences


def _merge(occurrences: Sequence[_Occurrence]) -> list[SkillRequirement]:
    """Mỗi tên chuẩn một yêu cầu: required thắng preferred; cùng mức thì mục yêu cầu/ưu tiên
    thắng mục mô tả; rồi đứng riêng thắng trong nhóm (bước 7 docstring module)."""

    def rank(occ: _Occurrence) -> tuple[bool, bool, bool]:
        return (
            occ.level == "required", occ.section != JD_SECTION_DESCRIPTION, occ.group is None
        )

    best: dict[str, _Occurrence] = {}
    for occ in occurrences:
        current = best.get(occ.canonical)
        if current is None or rank(occ) > rank(current):
            best[occ.canonical] = occ
    chosen = sorted(best.values(), key=lambda occ: occ.order)
    sizes: dict[str, int] = {}
    for occ in chosen:
        if occ.group:
            sizes[occ.group] = sizes.get(occ.group, 0) + 1
    return [
        SkillRequirement(
            canonical=occ.canonical, level=occ.level, raw=occ.raw,
            group=occ.group if occ.group and sizes[occ.group] >= 2 else None,
        )
        for occ in chosen
    ]


def extract_requirements(
    jd_text: str,
    position: str,
    taxonomy: SkillTaxonomy,
    extractor: JDSkillExtractor | None = None,
    custom_position: bool = False,
) -> JDRequirements:
    """Trích yêu cầu kỹ năng chuẩn từ văn bản JD cho vị trí `position` (xem docstring module).

    `extractor` nhận danh sách JDLine, trả danh sách JDSkillItem; mặc định là
    skill_extractor.extract_jd_skills (một lần gọi mô hình). Test truyền hàm giả.
    Báo EmptyJDError nếu JD rỗng, UnsupportedPositionError nếu vị trí không có trong danh mục.

    `custom_position=True` (vị trí khác, chưa được đánh giá định lượng): `position` là tên vị
    trí dạng văn bản, không kiểm tra với danh mục. Kỹ năng chuẩn hóa được trên bất kỳ vị trí nào
    của danh mục (và không mơ hồ) thì dùng tên chuẩn; còn lại giữ tên đã làm sạch, liệt kê ở
    `kept_raw` kèm cảnh báo. Mặc định False: hành vi như trước, không đổi gì.
    """
    if not jd_text or not jd_text.strip():
        raise EmptyJDError(EMPTY_JD_MESSAGE)
    position = (position or "").strip()
    if custom_position and not position:
        raise ValueError("Thiếu tên vị trí")
    if not custom_position and position not in taxonomy.positions:
        known = ", ".join(sorted(taxonomy.positions)) or "(chưa có vị trí nào)"
        raise UnsupportedPositionError(
            UNSUPPORTED_POSITION_MESSAGE.format(position=position, known=known)
        )
    if extractor is None:
        from career_rag.extraction.skill_extractor import extract_jd_skills

        extractor = extract_jd_skills

    sections = parse_job_description(normalize_text(jd_text))
    lines, warnings = select_lines(sections)
    raw_items = list(extractor(lines) or []) if lines else []
    items, dropped = _verify(raw_items, lines)
    _apply_levels(items)

    unmapped: list[UnmappedSkill] = []
    requirements = _merge(
        _occurrences(items, position, taxonomy, unmapped, warnings, custom=custom_position)
    )
    kept_raw = tuple(
        requirement.canonical for requirement in requirements
        if custom_position and requirement.canonical not in taxonomy
    )
    if kept_raw:
        warnings.append(KEPT_RAW_WARNING.format(count=len(kept_raw), names=", ".join(kept_raw)))

    unique_unmapped: dict[str, UnmappedSkill] = {}
    for entry in unmapped:
        key = match_key(entry.raw)
        current = unique_unmapped.get(key)
        if current is None or (entry.level == "required" and current.level != "required"):
            unique_unmapped[key] = entry
    if unique_unmapped:
        warnings.append(UNMAPPED_WARNING.format(
            count=len(unique_unmapped),
            names=", ".join(entry.raw for entry in unique_unmapped.values()),
        ))
    unique_dropped = list(dict.fromkeys(dropped))
    if unique_dropped:
        warnings.append(DROPPED_WARNING.format(count=len(unique_dropped), names=", ".join(unique_dropped)))
    return JDRequirements(
        position=position,
        requirements=tuple(requirements),
        unmapped=tuple(unique_unmapped.values()),
        dropped=tuple(unique_dropped),
        warnings=tuple(warnings),
        lines=tuple(lines),
        sections=sections,
        custom_position=custom_position,
        kept_raw=kept_raw,
    )
