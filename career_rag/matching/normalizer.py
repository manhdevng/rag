"""Chuẩn hóa kỹ năng: ánh xạ các cách viết (alias) về tên chuẩn (canonical) trong danh mục.

Đầu vào là data/processed/skill_taxonomy.csv (ADR 0001 mục 3.3). Module này được đo bằng
chỉ số 2 của ADR 0001 mục 4: tỉ lệ ánh xạ đúng về nhãn chuẩn.

Chỉ tra bảng, tất định: không gọi mô hình ngôn ngữ, không dùng embedding. Cách viết nào
chưa có trong danh mục thì trả về None để người dùng/sinh viên bổ sung alias, chứ không
đoán gần đúng.

Khóa so khớp (xem match_key):

1. Chuẩn hóa Unicode NFKC: ký tự toàn chiều rộng (Ｃ＃, ＋) và ký tự tương thích về dạng
   thường. Riêng dấu thăng nhạc '♯' (U+266F) NFKC không đổi, nên đổi tay thành '#'.
2. Không phân biệt hoa thường (casefold).
3. Gộp mọi chuỗi khoảng trắng thành một dấu cách, bỏ khoảng trắng hai đầu.
4. Bỏ dấu câu bao ngoài do trích xuất để lại: nháy, phẩy, chấm phẩy, hai chấm ở hai đầu,
   và một cặp ngoặc bao trọn cả chuỗi, ví dụ '"SQL",' hoặc '(SQL)'.

Ký tự đặc biệt: GIỮ NGUYÊN mọi ký tự '#', '+', '.', '-', '/', '_' và chữ số, kể cả dấu chấm
ở đầu và cuối. Lý do: với tên công nghệ, các ký tự này mang nghĩa. Bỏ chúng đi thì 'C#',
'C++' và 'C' cùng thành 'c'; '.NET' thành 'net'; 'Node.js' gần 'Node'. Vì vậy 'C#' không
bao giờ khớp 'C', 'C++' không khớp 'C'. Đổi lại, các biến thể như 'Node.js' / 'NodeJS' /
'Node JS' hay 'C Sharp' KHÔNG được tự suy ra; chúng phải được khai báo làm alias trong
danh mục. Đây là lựa chọn có chủ ý: sai sót thiếu alias thì thấy ngay (trả về None, nằm
trong danh sách chưa ánh xạ) và sửa được bằng dữ liệu; còn quy tắc bỏ ký tự tự động sẽ ánh
xạ SAI một cách im lặng, làm hỏng chỉ số 2 mà khó phát hiện.

Ràng buộc khi nạp (lỗi thì báo TaxonomyError, không chọn đại):

- Mỗi khóa (của canonical hoặc alias) chỉ thuộc về MỘT canonical. Hai canonical tranh
  cùng một alias, alias trùng canonical khác, hay hai canonical chỉ khác hoa thường/khoảng
  trắng đều là lỗi.
- Mỗi dòng phải có canonical và ít nhất một position.
"""
from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from career_rag import config
from career_rag.matching.taxonomy_io import read_taxonomy_rows, split_multi

REQUIRED_COLUMNS = ("canonical", "aliases", "position")

# Ký tự NFKC không đưa về dạng ASCII nhưng thực tế dùng thay cho ký tự ASCII.
_EXTRA_FOLDS = str.maketrans({"♯": "#"})  # '♯' -> '#', như trong 'C♯'
# Dấu câu thường dính ở hai đầu khi tách từ văn bản; KHÔNG gồm '.', '#', '+'.
_EDGE_PUNCTUATION = "\"'`“”‘’«»,;:"
_BRACKET_PAIRS = {"(": ")", "[": "]", "{": "}"}


class TaxonomyError(ValueError):
    """Danh mục kỹ năng không hợp lệ (alias tranh chấp, thiếu cột, thiếu position, ...)."""


class MappedSkill(NamedTuple):
    """Một cách viết đã ánh xạ được: chuỗi gốc và tên chuẩn tương ứng."""

    raw: str
    canonical: str


@dataclass(frozen=True)
class SkillEntry:
    """Một kỹ năng chuẩn trong danh mục."""

    canonical: str
    aliases: tuple[str, ...]
    positions: frozenset[str]
    category: str
    prerequisites: tuple[str, ...]
    source_urls: tuple[str, ...]


def match_key(text: str) -> str:
    """Khóa so khớp của một cách viết kỹ năng; chuỗi rỗng nếu không còn gì sau khi làm sạch.

    Xem docstring của module về lý do giữ nguyên '#', '+', '.'.
    """
    key = unicodedata.normalize("NFKC", text or "").translate(_EXTRA_FOLDS).casefold()
    key = " ".join(key.split())
    while True:
        stripped = key.strip(_EDGE_PUNCTUATION).strip()
        if len(stripped) >= 2 and _BRACKET_PAIRS.get(stripped[0]) == stripped[-1]:
            stripped = stripped[1:-1].strip()
        if stripped == key:
            return key
        key = stripped


class SkillTaxonomy:
    """Bảng tra cứu kỹ năng chuẩn, dựng bằng load_taxonomy() hoặc from_rows()."""

    def __init__(self, entries: dict[str, SkillEntry], index: dict[str, str]) -> None:
        self.entries = entries
        self._index = index
        self.positions: frozenset[str] = frozenset(
            position for entry in entries.values() for position in entry.positions
        )

    @classmethod
    def from_rows(cls, rows: Iterable[dict[str, str]]) -> "SkillTaxonomy":
        """Dựng bảng tra từ các dòng danh mục; gom mọi lỗi rồi báo một lần."""
        errors: list[str] = []
        entries: dict[str, SkillEntry] = {}
        index: dict[str, str] = {}
        # Dòng 1 là tiêu đề CSV nên dòng dữ liệu đầu tiên là dòng 2.
        parsed: list[tuple[int, SkillEntry]] = []
        for number, row in enumerate(rows, start=2):
            canonical = " ".join((row.get("canonical") or "").split())
            positions = frozenset(split_multi(row.get("position")))
            if not canonical or not match_key(canonical):
                errors.append(f"dòng {number}: thiếu canonical")
                continue
            if not positions:
                errors.append(f"dòng {number}: '{canonical}' thiếu position")
            parsed.append((number, SkillEntry(
                canonical=canonical,
                aliases=tuple(split_multi(row.get("aliases"))),
                positions=positions,
                category=(row.get("category") or "").strip(),
                prerequisites=tuple(split_multi(row.get("prerequisites"))),
                source_urls=tuple(split_multi(row.get("source_url"))),
            )))

        # Đăng ký canonical trước, để alias trùng canonical khác luôn bị phát hiện
        # bất kể thứ tự dòng trong file.
        for number, entry in parsed:
            key = match_key(entry.canonical)
            if key in index:
                errors.append(
                    f"dòng {number}: canonical '{entry.canonical}' trùng khóa với "
                    f"canonical '{index[key]}' (chỉ khác hoa thường hoặc khoảng trắng)"
                )
                continue
            index[key] = entry.canonical
            entries[entry.canonical] = entry

        for number, entry in parsed:
            if entries.get(entry.canonical) is not entry:
                continue  # canonical trùng, đã báo lỗi ở trên
            for alias in entry.aliases:
                key = match_key(alias)
                if not key:
                    continue
                owner = index.get(key)
                if owner is None:
                    index[key] = entry.canonical
                elif owner != entry.canonical:
                    errors.append(
                        f"dòng {number}: alias '{alias}' của '{entry.canonical}' đã thuộc về "
                        f"'{owner}'; mỗi cách viết chỉ được ánh xạ về một kỹ năng chuẩn"
                    )

        if errors:
            raise TaxonomyError("Danh mục kỹ năng không hợp lệ:\n- " + "\n- ".join(errors))
        return cls(entries, index)

    def _check_position(self, position: str | None) -> None:
        if position is not None and position not in self.positions:
            known = ", ".join(sorted(self.positions)) or "(trống)"
            raise ValueError(f"Vị trí '{position}' không có trong danh mục; các vị trí có: {known}")

    def normalize(self, raw: str, position: str | None = None) -> str | None:
        """Trả về tên chuẩn của `raw`, hoặc None nếu không ánh xạ được.

        Khớp chính xác theo match_key với canonical hoặc alias; không so khớp gần đúng.

        Hành vi của `position`:
        - None: tra trên toàn bộ danh mục.
        - Có giá trị: GIỚI HẠN trong kỹ năng có gắn vị trí đó ở cột position. Kỹ năng có
          trong danh mục nhưng thuộc vị trí khác thì trả về None. Không có bước "ưu tiên"
          vì khi nạp đã bảo đảm mỗi cách viết chỉ thuộc một canonical, nên không bao giờ
          có hai ứng viên để chọn.
        - Vị trí không có trong danh mục (gõ sai mã): báo ValueError, tránh trả None hàng
          loạt mà không ai biết.
        """
        self._check_position(position)
        canonical = self._index.get(match_key(raw))
        if canonical is None:
            return None
        if position is not None and position not in self.entries[canonical].positions:
            return None
        return canonical

    def normalize_any_position(self, raw: str) -> str | None:
        """Tên chuẩn của `raw` khi vị trí không có trong danh mục (chế độ "vị trí khác").

        Thử chuẩn hóa trên từng vị trí của danh mục; chỉ nhận khi mọi kết quả tìm được trùng về
        MỘT tên chuẩn. Một cách viết trỏ về nhiều tên chuẩn khác nhau thì coi như không chuẩn hóa
        được (trả None), không chọn đại. (Ràng buộc khi nạp đã bảo đảm mỗi cách viết thuộc một
        tên chuẩn, nên trường hợp này chỉ là lớp phòng vệ.)
        """
        found = {
            canonical for position in sorted(self.positions)
            if (canonical := self.normalize(raw, position)) is not None
        }
        return found.pop() if len(found) == 1 else None

    def normalize_many(
        self, raws: Iterable[str], position: str | None = None
    ) -> tuple[list[MappedSkill], list[str]]:
        """Chuẩn hóa nhiều cách viết, giữ thứ tự đầu vào.

        Trả về (đã ánh xạ, chưa ánh xạ): danh sách MappedSkill(raw, canonical) và danh sách
        chuỗi gốc không ánh xạ được. Không bỏ trùng, để người gọi biết đầy đủ đầu vào.
        `position` có cùng hành vi như ở normalize().
        """
        self._check_position(position)
        mapped: list[MappedSkill] = []
        unmapped: list[str] = []
        for raw in raws:
            canonical = self.normalize(raw, position)
            if canonical is None:
                unmapped.append(raw)
            else:
                mapped.append(MappedSkill(raw, canonical))
        return mapped, unmapped

    def __contains__(self, canonical: object) -> bool:
        return canonical in self.entries

    def __len__(self) -> int:
        return len(self.entries)


def clean_skill_name(raw: str) -> str:
    """Tên kỹ năng đã làm sạch nhưng giữ hoa thường: dùng khi kỹ năng không có trong danh mục.

    Cùng quy tắc với match_key (NFKC, gộp khoảng trắng, bỏ dấu câu và cặp ngoặc bao ngoài) trừ
    bước casefold, để hiển thị đúng cách JD viết.
    """
    text = unicodedata.normalize("NFKC", raw or "").translate(_EXTRA_FOLDS)
    text = " ".join(text.split())
    while True:
        stripped = text.strip(_EDGE_PUNCTUATION).strip()
        if len(stripped) >= 2 and _BRACKET_PAIRS.get(stripped[0]) == stripped[-1]:
            stripped = stripped[1:-1].strip()
        if stripped == text:
            return text
        text = stripped


def load_taxonomy(path: Path | None = None) -> SkillTaxonomy:
    """Nạp danh mục kỹ năng từ CSV; mặc định là config.SKILL_TAXONOMY_PATH.

    Báo FileNotFoundError nếu chưa có file (sinh bằng scripts/build_skill_taxonomy.py),
    TaxonomyError nếu thiếu cột hoặc dữ liệu vi phạm ràng buộc ở docstring module.
    """
    path = Path(path) if path is not None else config.SKILL_TAXONOMY_PATH
    if not path.exists():
        raise FileNotFoundError(
            f"Chưa có danh mục kỹ năng {path}; chạy python scripts/build_skill_taxonomy.py để sinh."
        )
    try:
        rows = read_taxonomy_rows(path, REQUIRED_COLUMNS)
    except ValueError as exc:
        raise TaxonomyError(str(exc)) from exc
    return SkillTaxonomy.from_rows(rows)


def normalize_confirmed_skills(
    confirmed: Iterable[str], taxonomy: SkillTaxonomy | None = None
) -> tuple[str, ...]:
    """Tên chuẩn của các kỹ năng người dùng tự xác nhận, bỏ trùng theo match_key, giữ thứ tự.

    Tên nào danh mục không ánh xạ được thì giữ nguyên chữ (đã gộp khoảng trắng). Dùng chung cho
    gợi ý sửa CV, lộ trình học và phỏng vấn mô phỏng để ba nơi hiểu "đã xác nhận" giống nhau.
    """
    result: list[str] = []
    seen: set[str] = set()
    for raw in confirmed:
        raw = " ".join((raw or "").split())
        if not raw:
            continue
        canonical = (taxonomy.normalize(raw) if taxonomy is not None else None) or raw
        key = match_key(canonical)
        if key and key not in seen:
            seen.add(key)
            result.append(canonical)
    return tuple(result)
