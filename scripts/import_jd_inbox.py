"""Nhập JD từ hộp nháp vào data/raw/jd/: sinh viên chọn tin, công cụ làm phần còn lại.

Cách làm kết hợp (ADR 0001 mục 3.1, sửa đổi 14/12/2026):
- Sinh viên TỰ chọn từng tin tuyển dụng trên trang (đúng tiêu chí Fresher/Junior, tối đa 2 tin mỗi
  công ty, trộn tiếng Việt và tiếng Anh) rồi ghi vào hộp nháp `data/jd_inbox/<vị trí>.txt`.
- Mỗi tin là một khối, các khối cách nhau bằng dòng `=====`. Đầu khối là các dòng `khóa: giá trị`
  (bắt buộc `url:`; tùy chọn `title:`, `company:`, `source:`, `language:`, `set: eval|dev`).
  Sau đó, nếu muốn, dán nội dung tin (Ctrl+A, Ctrl+C trên trang tin rồi dán).
- Khối KHÔNG có nội dung: tải đúng link đó MỘT lần bằng career_rag/extraction/jd_fetch.py (không đi
  theo link nào khác, không mở trang danh sách hay trang tìm kiếm). Trang chặn (403/429, cần đăng
  nhập) thì báo lỗi, không tìm cách vượt: sinh viên dán nội dung vào khối đó rồi chạy lại.
- Khối CÓ nội dung dán: mô hình chỉ CHỌN khoảng dòng thuộc JD (bỏ menu, quảng cáo, tin khác), code
  ghép lại đúng các dòng đó, nên không chữ nào của JD bị viết lại (jd_fetch.extract_with_llm).
  `--keep-paste` hoặc thiếu khóa API: giữ nguyên nội dung dán.
- Ghi file bằng scripts/new_jd.create_jd: tự đánh số (tập đánh giá 01–10 trước, đủ thì sang tập
  phát triển 11–20, trừ khi khối ghi `set:`), không ghi đè, từ chối công ty đã đủ 2 tin, rồi chạy
  bộ kiểm tra của scripts/check_raw_data.py cho file vừa ghi.
- Bỏ qua tin trùng url với file đã có; không ghi tin trùng nội dung với tin đã lưu hoặc đã loại; tiêu đề có Senior/Lead/Manager/Trưởng… thì không ghi; JD đòi
  từ 3 năm kinh nghiệm trở lên thì ghi nhưng cảnh báo để sinh viên tự xem.
- Sau khi chạy, hộp nháp chỉ còn các khối CHƯA nhập được, mỗi khối kèm dòng `# LỖI: ...`; khối đã
  nhập được chép sang `data/jd_inbox/da_nhap/<vị trí>.txt` để tra lại.

    python -m scripts.import_jd_inbox backend            # nhập hộp nháp của một vị trí
    python -m scripts.import_jd_inbox --all              # cả ba vị trí
    python -m scripts.import_jd_inbox backend --dry-run  # chỉ xem sẽ làm gì, không tải, không ghi

Không phải crawler: số trang được tải đúng bằng số link sinh viên đã chọn, mỗi link một lần, cách
nhau FETCH_DELAY_SECONDS giây.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections.abc import Callable
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from dataclasses import dataclass, field
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from career_rag import config, errors  # noqa: E402
from career_rag.extraction import jd_fetch  # noqa: E402
from career_rag.extraction.jd_fetch import FetchedJD  # noqa: E402
from evaluation.gold_schema import EVAL_JD_NUMBERS, POSITIONS, position_codes  # noqa: E402
from scripts.check_raw_data import (  # noqa: E402
    EMAIL_RE,
    PHONE_RE,
    Report,
    check_jd_file,
    find_duplicate,
    parse_jd_text,
)
from scripts.new_jd import (  # noqa: E402
    DEV_NUMBERS,
    EVAL_NUMBERS,
    NewJdError,
    create_jd,
    existing_jds,
    guess_language,
    guess_source,
)

INBOX_DIR = config.DATA_DIR / "jd_inbox"
DONE_DIRNAME = "da_nhap"
REJECTED_DIRNAME = "da_loai"  # tin sinh viên đã loại khỏi bộ JD, kèm LY_DO.txt
BLOCK_SEPARATOR = "====="
HEADER_KEYS = ("url", "title", "company", "source", "language", "set")
FETCH_DELAY_SECONDS = 2.0

_HEADER_RE = re.compile(r"^(?P<key>[a-z]+)\s*:\s*(?P<value>.*)$", re.IGNORECASE)
_SENIOR_TITLE_RE = re.compile(
    r"\b(senior|sr\.?|lead|leader|manager|head|principal|trưởng nhóm|trưởng phòng|quản lý)\b",
    re.IGNORECASE,
)
_YEARS_RE = re.compile(
    r"(?:(?:từ|tối thiểu|ít nhất|at least|minimum)\s*)?(\d+)\s*\+?\s*(?:-\s*\d+\s*)?"
    r"(?:năm|years?)\s*(?:kinh nghiệm|of experience|experience)",
    re.IGNORECASE,
)
SENIOR_YEARS = 3

# Tham số theo dõi quảng cáo, nguồn truy cập: bỏ khỏi link trước khi lưu (không đổi trang được tải).
TRACKING_PARAMS = frozenset({"gclid", "gbraid", "wbraid", "fbclid", "source", "lab_feature"})
TRACKING_PREFIXES = ("utm_", "gad_", "ta_", "u_sr_")  # ta_, u_sr_: TopCV
# Mạng xã hội: phải đăng nhập mới xem được, nên KHÔNG tải link, chỉ dùng nội dung sinh viên dán.
SOCIAL_HOSTS = ("facebook.com", "fb.com", "zalo.me")
SOCIAL_NEEDS_PASTE = ("bài trong nhóm/mạng xã hội không tải tự động: copy nội dung bài và dán vào "
                      "phần nội dung, link chỉ để ghi nguồn")
MASK = "[đã che]"
SUGGESTIONS_FILENAME = "goi_y.jsonl"
SKIPPED_FILENAME = "bo_qua.txt"

PASTE_HINT = (
    "Mở tin trên trình duyệt, Ctrl+A rồi Ctrl+C, dán xuống dưới dòng url: của khối này rồi chạy lại."
)

TEMPLATE = """# Hộp nháp JD cho vị trí {position}. Mỗi tin một khối, các khối cách nhau bằng dòng =====.
# Dòng bắt đầu bằng # bị bỏ qua. Bắt buộc có url:. Không dán nội dung thì công cụ tự tải link đó.
# Trang chặn hoặc cần đăng nhập: mở tin, Ctrl+A, Ctrl+C rồi dán xuống dưới dòng url: của khối.
# Tùy chọn: title:, company:, source:, language: vi|en, set: eval|dev
url: https://...
=====
url: https://...
"""


@dataclass
class InboxBlock:
    """Một tin trong hộp nháp: các khóa đầu khối và nội dung dán (có thể rỗng)."""

    fields: dict[str, str]
    body: str
    raw: str

    @property
    def url(self) -> str:
        return self.fields.get("url", "").strip()


@dataclass
class ImportResult:
    written: list[Path] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    failed: list[tuple[InboxBlock, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def parse_inbox(text: str) -> list[InboxBlock]:
    """Tách hộp nháp thành các khối; bỏ dòng chú thích '#' và khối không có gì."""
    blocks: list[InboxBlock] = []
    for chunk in re.split(rf"(?m)^\s*{BLOCK_SEPARATOR}+\s*$", text):
        lines = [line for line in chunk.splitlines() if not line.lstrip().startswith("#")]
        fields: dict[str, str] = {}
        index = 0
        while index < len(lines):
            line = lines[index]
            if not line.strip():
                index += 1
                continue
            match = _HEADER_RE.match(line.strip())
            if not match or match["key"].lower() not in HEADER_KEYS:
                break
            fields[match["key"].lower()] = match["value"].strip()
            index += 1
        body = "\n".join(lines[index:]).strip()
        if fields or body:
            blocks.append(InboxBlock(fields, body, "\n".join(lines).strip()))
    return blocks


def clean_url(url: str) -> str:
    """Bỏ tham số theo dõi (utm_*, gclid, source=...) và phần #; giữ các tham số còn lại."""
    parts = urlparse(url.strip())
    query = [
        (key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in TRACKING_PARAMS and not key.lower().startswith(TRACKING_PREFIXES)
    ]
    return urlunparse(parts._replace(query=urlencode(query), fragment=""))


def is_placeholder(url: str) -> bool:
    return not url or url.rstrip("/").endswith("...") or url in ("https://", "http://")


def senior_reason(title: str, body: str) -> tuple[str, str]:
    """(lý do không ghi, lý do cảnh báo) theo tiêu chí Fresher/Junior của ADR 0001 mục 3.1."""
    if _SENIOR_TITLE_RE.search(title or ""):
        return f"tiêu đề '{title}' không phải Fresher/Junior", ""
    years = [int(match.group(1)) for match in _YEARS_RE.finditer(body)]
    if years and min(years) >= SENIOR_YEARS:
        return "", f"JD đòi {min(years)} năm kinh nghiệm trở lên; xem lại có đúng Fresher/Junior không"
    return "", ""


def existing_urls(jd_dir: Path) -> set[str]:
    urls: set[str] = set()
    if not jd_dir.is_dir():
        return urls
    for path in jd_dir.glob("*.txt"):
        try:
            metadata, _, _ = parse_jd_text(path.read_bytes().decode("utf-8-sig"))
        except (OSError, UnicodeDecodeError):
            continue
        if metadata.get("url"):
            urls.add(_url_key(metadata["url"]))
    return urls


def _url_key(url: str) -> str:
    return url.strip().split("#", 1)[0].rstrip("/").casefold()


def trim_paste(body: str) -> tuple[str, str, str]:
    """(văn bản JD, tiêu đề, công ty) từ nội dung dán cả trang: mô hình chỉ chọn dòng."""
    lines = jd_fetch.clean_lines(body)
    kept, _ = jd_fetch.numbered_lines(lines, config.JD_FETCH_MAX_PAGE_CHARS)
    title, company, text = jd_fetch.extract_with_llm(kept, "")
    return text, title, company


@dataclass
class JDDraft:
    """Một JD đã tải hoặc tách xong, CHƯA ghi file: để xem trước rồi mới lưu."""

    url: str
    title: str
    company: str
    source: str
    language: str
    body: str
    jd_set: str = ""  # "eval", "dev" hoặc rỗng (tự chọn: tập đánh giá trước)
    warnings: list[str] = field(default_factory=list)


def prepare_block(
    block: InboxBlock,
    *,
    fetch: Callable[[str], FetchedJD],
    trim: Callable[[str], tuple[str, str, str]] | None,
    known_urls: set[str],
) -> tuple[JDDraft | None, str]:
    """Tải hoặc tách nội dung một khối, KHÔNG ghi gì; trả (bản nháp, lý do không dùng được)."""
    url = clean_url(block.url) if not is_placeholder(block.url) else block.url
    if is_placeholder(url):
        return None, "thiếu url: (dòng url: còn để trống hoặc là https://...)"
    if _url_key(url) in known_urls:
        return None, "BỎ QUA: link này đã có trong data/raw/jd/"

    warnings: list[str] = []
    title = block.fields.get("title", "")
    company = block.fields.get("company", "")
    if not block.body and is_social(url):
        return None, SOCIAL_NEEDS_PASTE
    # Che liên hệ TRƯỚC khi gửi nội dung dán cho mô hình tách JD.
    pasted, hidden = mask_contacts(block.body)
    if pasted:
        body = pasted
        if trim is not None:
            try:
                body, found_title, found_company = trim(pasted)
                title, company = title or found_title, company or found_company
            except errors.UserFacingError as exc:
                warnings.append(f"giữ nguyên nội dung dán vì không tách được JD ({exc})")
                body = pasted
    else:
        try:
            fetched = fetch(url)
        except errors.UserFacingError as exc:
            message = str(exc).split(" Bạn có thể", 1)[0]  # bỏ lời nhắc dành cho giao diện app
            return None, f"không tải được: {message} {PASTE_HINT}"
        body = fetched.text
        title, company = title or fetched.title, company or fetched.company

    body, hidden_after = mask_contacts(body)
    hidden += hidden_after
    if hidden:
        warnings.append(f"đã che {hidden} số điện thoại/email trong nội dung (dữ liệu gốc không giữ "
                        "thông tin liên hệ cá nhân)")
    draft = JDDraft(
        url=url, title=" ".join(title.split()), company=" ".join(company.split()),
        # Trang không có trong danh sách đã biết thì ghi tên miền làm nguồn.
        source=block.fields.get("source") or guess_source(url) or (urlparse(url).hostname or ""),
        language=block.fields.get("language") or guess_language(body),
        body=body.strip(), jd_set=block.fields.get("set", "").strip().lower(), warnings=warnings,
    )
    return draft, ""


@dataclass(frozen=True)
class Suggestion:
    """Một tin gợi ý lấy từ email Job Alert của sinh viên (data/jd_inbox/goi_y.jsonl)."""

    url: str
    title: str = ""
    company: str = ""
    source: str = ""
    received: str = ""


def load_suggestions(inbox_dir: Path | None = None, known_urls: set[str] | None = None) -> list[Suggestion]:
    """Đọc goi_y.jsonl (mỗi dòng một JSON: url, title, company, source, received). Bỏ dòng hỏng,
    link không phải trang của một tin, link đã lưu hoặc đã bỏ qua, link trùng và tiêu đề Senior."""
    inbox_dir = inbox_dir or INBOX_DIR
    path = inbox_dir / SUGGESTIONS_FILENAME
    if not path.is_file():
        return []
    skipped = set()
    skipped_path = inbox_dir / SKIPPED_FILENAME
    if skipped_path.is_file():
        skipped = {line.strip() for line in skipped_path.read_text(encoding="utf-8").splitlines() if line.strip()}
    seen = set(known_urls or ()) | skipped
    results: list[Suggestion] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict):
            continue
        url = clean_url(str(record.get("url", "")).strip())
        key = _url_key(url)
        title = " ".join(str(record.get("title", "")).split())
        if link_problem(url) or key in seen or _SENIOR_TITLE_RE.search(title):
            continue
        seen.add(key)
        results.append(Suggestion(
            url=url, title=title, company=" ".join(str(record.get("company", "")).split()),
            source=str(record.get("source", "")).strip() or guess_source(url) or "",
            received=str(record.get("received", "")).strip(),
        ))
    return results


def skip_suggestion(url: str, inbox_dir: Path | None = None) -> None:
    """Ghi link vào bo_qua.txt để không gợi ý lại."""
    inbox_dir = inbox_dir or INBOX_DIR
    inbox_dir.mkdir(parents=True, exist_ok=True)
    with (inbox_dir / SKIPPED_FILENAME).open("a", encoding="utf-8") as handle:
        handle.write(_url_key(clean_url(url)) + "\n")


def is_social(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == domain or host.endswith("." + domain) for domain in SOCIAL_HOSTS)


def mask_contacts(text: str) -> tuple[str, int]:
    """Thay email và số điện thoại bằng "[đã che]"; trả (văn bản, số chỗ đã che)."""
    text, emails = EMAIL_RE.subn(MASK, text)
    text, phones = PHONE_RE.subn(MASK, text)
    return text, emails + phones


def check_draft(draft: JDDraft) -> tuple[str, list[str]]:
    """(lý do không ghi, cảnh báo) cho một bản nháp theo tiêu chí ADR 0001 mục 3.1."""
    if not draft.company:
        return "không tìm thấy tên công ty; thêm dòng company: vào khối", []
    if not draft.title:
        return "không tìm thấy tên vị trí; thêm dòng title: vào khối", []
    reject, caution = senior_reason(draft.title, draft.body)
    if reject:
        return f"không ghi: {reject} (xóa khối nếu đúng là tin không phù hợp)", []
    return "", [caution] if caution else []


def duplicate_problem(draft: JDDraft, jd_dir: Path, inbox_dir: Path | None = None) -> str:
    """Lý do không ghi vì trùng nội dung với tin đã lưu, hoặc với tin đã loại nếu có inbox_dir."""
    name = find_duplicate(draft.body, jd_dir)
    if name:
        return f"trùng nội dung với {name} đã lưu (cùng một tin đăng ở trang hoặc công ty khác)"
    name = find_duplicate(draft.body, inbox_dir / REJECTED_DIRNAME) if inbox_dir else ""
    return f"trùng nội dung với {name} đã loại trước đó (xem da_loai/LY_DO.txt)" if name else ""


def link_problem(url: str) -> str:
    """Lý do link chưa dùng được (rỗng nếu ổn): phải là http/https và là trang của MỘT tin."""
    url = (url or "").strip()
    if not url:
        return "Cần dán link tin tuyển dụng."
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "Link phải bắt đầu bằng http:// hoặc https://."
    if len(parts.path.strip("/")) < 5:
        return ("Đây có vẻ là trang chủ hoặc trang danh sách, không phải trang của một tin. "
                "Bấm vào một tin để mở trang chi tiết rồi copy link trên thanh địa chỉ.")
    return ""


def planned_filename(draft: JDDraft, position: str, jd_dir: Path) -> str:
    """Tên file sẽ ghi nếu lưu bây giờ (cùng thứ tự với save_draft); rỗng nếu đã hết số."""
    taken = set(existing_jds(jd_dir, position))
    order = [draft.jd_set] if draft.jd_set in ("eval", "dev") else ["eval", "dev"]
    for jd_set in order:
        for number in EVAL_NUMBERS if jd_set == "eval" else DEV_NUMBERS:
            if number not in taken:
                return f"{position}_{number:02d}.txt"
    return ""


def save_draft(draft: JDDraft, position: str, jd_dir: Path) -> Path:
    """Ghi bản nháp vào data/raw/jd/ (tập đánh giá trước, đủ thì sang tập phát triển).

    Báo NewJdError khi không ghi được (công ty đã đủ 2 tin, hết số thứ tự, thiếu khóa...).
    """
    reject, _ = check_draft(draft)
    reject = reject or duplicate_problem(draft, jd_dir)
    if reject:
        raise NewJdError(reject)
    fields = {
        "url": draft.url, "title": draft.title, "company": draft.company,
        "source": draft.source, "language": draft.language,
    }
    order = [draft.jd_set] if draft.jd_set in ("eval", "dev") else ["eval", "dev"]
    last_error = ""
    for jd_set in order:
        try:
            return create_jd(position, draft.body, fields, jd_set=jd_set, jd_dir=jd_dir)
        except NewJdError as exc:
            last_error = str(exc)
            if "đã đủ 10 JD" not in last_error:
                raise
    raise NewJdError(last_error or "không còn số thứ tự trống")


def import_block(
    block: InboxBlock,
    position: str,
    jd_dir: Path,
    *,
    fetch: Callable[[str], FetchedJD],
    trim: Callable[[str], tuple[str, str, str]] | None,
    known_urls: set[str],
) -> tuple[Path | None, str, list[str]]:
    """Nhập một khối; trả (file đã ghi hoặc None, lý do không ghi, cảnh báo)."""
    draft, reason = prepare_block(block, fetch=fetch, trim=trim, known_urls=known_urls)
    if draft is None:
        return None, reason, []
    reject, cautions = check_draft(draft)
    warnings = draft.warnings + cautions
    if reject:
        return None, reject, warnings
    try:
        path = save_draft(draft, position, jd_dir)
    except NewJdError as exc:
        return None, str(exc), warnings
    known_urls.add(_url_key(draft.url))
    return path, "", warnings


@dataclass(frozen=True)
class PositionProgress:
    """Tiến độ thu thập JD của một vị trí."""

    position: str
    eval_count: int
    dev_count: int
    languages: dict[str, int]
    companies: dict[str, int]
    files: tuple[tuple[str, dict[str, str]], ...]


def collection_progress(jd_dir: Path = config.RAW_JD_DIR) -> list[PositionProgress]:
    """Số JD tập đánh giá/phát triển, tỉ lệ ngôn ngữ, số tin mỗi công ty, theo từng vị trí."""
    results: list[PositionProgress] = []
    for position in position_codes():
        eval_count = dev_count = 0
        languages: dict[str, int] = {}
        companies: dict[str, int] = {}
        files: list[tuple[str, dict[str, str]]] = []
        paths = sorted(jd_dir.glob(f"{position}_[0-9][0-9].txt")) if jd_dir.is_dir() else []
        for path in paths:
            try:
                metadata, _, _ = parse_jd_text(path.read_bytes().decode("utf-8-sig"))
            except (OSError, UnicodeDecodeError):
                metadata = {}
            number = int(path.stem.rsplit("_", 1)[1])
            if number in EVAL_JD_NUMBERS:
                eval_count += 1
            else:
                dev_count += 1
            language = metadata.get("language", "?")
            languages[language] = languages.get(language, 0) + 1
            company = " ".join(metadata.get("company", "").split())
            if company:
                companies[company] = companies.get(company, 0) + 1
            files.append((path.name, metadata))
        results.append(PositionProgress(
            position, eval_count, dev_count, languages, companies, tuple(files),
        ))
    return results


def run_inbox(
    position: str,
    inbox_dir: Path = INBOX_DIR,
    jd_dir: Path = config.RAW_JD_DIR,
    *,
    fetch: Callable[[str], FetchedJD] = jd_fetch.fetch_jd,
    trim: Callable[[str], tuple[str, str, str]] | None = trim_paste,
    delay: float = FETCH_DELAY_SECONDS,
    dry_run: bool = False,
    log: Callable[[str], None] = print,
) -> ImportResult:
    """Xử lý hộp nháp của một vị trí (xem docstring module)."""
    inbox = inbox_dir / f"{position}.txt"
    result = ImportResult()
    if not inbox.exists():
        inbox_dir.mkdir(parents=True, exist_ok=True)
        inbox.write_text(TEMPLATE.format(position=position), encoding="utf-8")
        log(f"Đã tạo hộp nháp mẫu {inbox}; điền link rồi chạy lại.")
        return result

    blocks = parse_inbox(inbox.read_text(encoding="utf-8-sig"))
    known = existing_urls(jd_dir)
    done_text: list[str] = []
    fetched_once = False
    for number, block in enumerate(blocks, start=1):
        label = f"[{position} #{number}] {block.url or '(chưa có url)'}"
        if dry_run:
            action = "dùng nội dung dán" if block.body else "tải link"
            log(f"{label}: sẽ {action}")
            continue
        if not block.body and not is_placeholder(block.url) and _url_key(block.url) not in known:
            if fetched_once and delay > 0:
                time.sleep(delay)
            fetched_once = True
        path, reason, warnings = import_block(
            block, position, jd_dir, fetch=fetch, trim=trim, known_urls=known,
        )
        for warning in warnings:
            result.warnings.append(f"{label}: {warning}")
            log(f"{label}: CẢNH BÁO: {warning}")
        if path is not None:
            result.written.append(path)
            report = Report()
            check_jd_file(path, position, report)
            for line in report.errors + report.warnings:
                result.warnings.append(f"{path.name}: {line}")
            log(f"{label}: đã ghi {path.name}")
            done_text.append(f"# -> {path.name}\n{block.raw}")
        elif reason.startswith("BỎ QUA"):
            result.skipped.append(f"{label}: {reason}")
            log(f"{label}: {reason}")
        else:
            result.failed.append((block, reason))
            log(f"{label}: LỖI: {reason}")

    if dry_run:
        return result
    if done_text:
        done_dir = inbox_dir / DONE_DIRNAME
        done_dir.mkdir(parents=True, exist_ok=True)
        with (done_dir / f"{position}.txt").open("a", encoding="utf-8") as handle:
            handle.write(f"\n{BLOCK_SEPARATOR}\n".join(done_text) + f"\n{BLOCK_SEPARATOR}\n")
    remaining = [f"# LỖI: {reason}\n{block.raw}" for block, reason in result.failed]
    header = TEMPLATE.format(position=position).split("\nurl:", 1)[0].rstrip()
    inbox.write_text(
        header + "\n" + (f"\n{BLOCK_SEPARATOR}\n".join(remaining) if remaining else "url: https://...")
        + "\n", encoding="utf-8",
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Nhập JD từ hộp nháp data/jd_inbox/ vào data/raw/jd/.")
    parser.add_argument("position", nargs="?", choices=POSITIONS)
    parser.add_argument("--all", action="store_true", help="xử lý cả ba vị trí")
    parser.add_argument("--dry-run", action="store_true", help="chỉ liệt kê, không tải, không ghi")
    parser.add_argument("--keep-paste", action="store_true",
                        help="giữ nguyên nội dung dán, không nhờ mô hình chọn dòng JD")
    parser.add_argument("--inbox-dir", type=Path, default=INBOX_DIR)
    parser.add_argument("--jd-dir", type=Path, default=config.RAW_JD_DIR)
    args = parser.parse_args(argv)
    positions = list(POSITIONS) if args.all else ([args.position] if args.position else [])
    if not positions:
        parser.error("cần tên vị trí hoặc --all")

    trim = None if args.keep_paste else trim_paste
    total = ImportResult()
    for position in positions:
        result = run_inbox(position, args.inbox_dir, args.jd_dir, trim=trim, dry_run=args.dry_run)
        total.written += result.written
        total.skipped += result.skipped
        total.failed += result.failed
        total.warnings += result.warnings
    if not args.dry_run:
        print(f"\nĐã ghi {len(total.written)} JD, bỏ qua {len(total.skipped)}, "
              f"còn {len(total.failed)} khối trong hộp nháp cần xử lý, {len(total.warnings)} cảnh báo.")
        print("Kiểm tra toàn bộ: python -m scripts.check_raw_data")
    return 1 if total.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
