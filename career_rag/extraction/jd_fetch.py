"""Lấy nội dung JD từ MỘT link tin tuyển dụng do người dùng dán.

Không phải crawler (ADR 0001: không crawl tự động trang tuyển dụng): mỗi lần gọi chỉ tải đúng
trang người dùng đưa, một lần, không đi theo link nào khác trên trang. Chuyển hướng HTTP
(301/302/...) của chính link đó được theo tối đa config.JD_FETCH_MAX_REDIRECTS lần.

An toàn khi chạy trên Streamlit Community Cloud (máy chủ dùng chung):
- Chỉ http/https, chỉ cổng mặc định (config.JD_FETCH_ALLOWED_PORTS), không nhận link có
  user:password@.
- Phân giải tên miền rồi kiểm tra MỌI địa chỉ IP: chặn loopback, private, link-local,
  multicast, reserved, không định tuyến công khai (kể cả IPv6 và IPv4 nhúng trong IPv6). Kiểm
  tra lại ở mỗi lần chuyển hướng, và sau khi kết nối thì kiểm tra cả IP thật của máy chủ (nếu
  tầng mạng cho biết) để giảm rủi ro DNS đổi địa chỉ giữa hai lần phân giải.
- Timeout config.JD_FETCH_TIMEOUT_SECONDS cho từng thao tác mạng và cho cả lần tải; đọc kiểu
  stream, khai báo Content-Length quá config.JD_FETCH_MAX_BYTES thì từ chối, còn không thì
  đọc tối đa ngần ấy byte rồi cắt (kèm ghi chú).
- Chỉ nhận nội dung HTML/văn bản. User-Agent là config.JD_FETCH_USER_AGENT (tên client trung
  thực), không giả trình duyệt; trang chặn (403/429) thì báo lỗi, không tìm cách vượt.

Trích nội dung:
1. Trang có JSON-LD schema.org JobPosting: lấy title, hiringOrganization.name, description
   (bỏ thẻ HTML) và các trường văn bản liên quan. Không gọi mô hình.
2. Không có: bỏ script/style/nav/header/footer/aside/form..., lấy văn bản chính (ưu tiên
   <main>/<article> nếu đủ dài), cắt tối đa config.JD_FETCH_MAX_PAGE_CHARS ký tự, đánh số
   từng dòng rồi nhờ mô hình (qua career_rag.llm, có cache) chỉ ra KHOẢNG DÒNG thuộc mô tả công
   việc, cùng tiêu đề và tên công ty. Code ghép lại đúng các dòng đó từ trang, nên mô hình chỉ
   chọn được nội dung có trên trang, không thêm được chữ nào. Tiêu đề, công ty mô hình trả phải
   xuất hiện nguyên văn trên trang, không thì bỏ.

Mọi lỗi là errors.JDFetchError (tiếng Việt), luôn kèm lời mời dán văn bản JD thay thế.
"""
from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from pydantic import BaseModel, Field

from career_rag import config, errors, llm
from career_rag.matching.cv_sections import normalize_text

PROMPT_VERSION = "jd-fetch-v1"
CACHE_NAMESPACE = "jd_fetch"

METHOD_JSON_LD = "json-ld"
METHOD_LLM = "llm"

ALLOWED_CONTENT_TYPES = ("text/html", "application/xhtml+xml", "text/plain")
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
BLOCKED_STATUSES = frozenset({401, 403, 429})
BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")

# Thẻ không chứa nội dung chính của tin tuyển dụng: bỏ toàn bộ chữ bên trong.
SKIP_TAGS = frozenset({
    "script", "style", "noscript", "template", "svg", "nav", "header", "footer", "aside",
    "form", "iframe", "button", "select", "head",
})
# Thẻ khối: xuống dòng trước và sau để giữ cấu trúc dòng của JD.
BLOCK_TAGS = frozenset({
    "p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "table",
    "section", "article", "main", "dd", "dt", "dl", "blockquote", "pre", "hr", "td", "th",
})
MAIN_TAGS = frozenset({"main", "article"})
# Trường văn bản của JobPosting nối thêm sau description (nếu có và chưa nằm trong description).
JOB_POSTING_TEXT_FIELDS: tuple[tuple[str, str], ...] = (
    ("responsibilities", "Trách nhiệm"),
    ("qualifications", "Yêu cầu"),
    ("skills", "Kỹ năng"),
    ("experienceRequirements", "Kinh nghiệm"),
    ("educationRequirements", "Học vấn"),
)

NOTE_JSON_LD = "Nội dung lấy từ dữ liệu tin tuyển dụng có cấu trúc (schema.org JobPosting) của trang."
NOTE_LLM = (
    "Trang không có dữ liệu tin tuyển dụng có cấu trúc; mô hình đã chọn các đoạn mô tả công việc "
    "từ văn bản của trang (không thêm nội dung). Hãy kiểm tra và sửa trước khi phân tích."
)
NOTE_BODY_TRUNCATED = "Trang lớn hơn {limit_mb:g} MB nên ứng dụng chỉ đọc phần đầu."
NOTE_PAGE_TRUNCATED = "Văn bản trang quá dài nên chỉ phần đầu (khoảng {chars} ký tự) được xem xét."
NOTE_REDIRECTED = "Link đã được chuyển hướng tới: {url}"

Resolver = Callable[[str, int], Iterable[str]]
# Gửi kèm mọi yêu cầu (kể cả khi test truyền client riêng): tên client trung thực, không giả trình duyệt.
REQUEST_HEADERS = {
    "User-Agent": config.JD_FETCH_USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9",
}


# ---------------------------------------------------------------- kết quả

@dataclass(frozen=True)
class FetchedJD:
    """JD lấy từ link: tiêu đề vị trí, công ty (có thể rỗng), văn bản JD, link nguồn, ghi chú.

    `url` là link người dùng dán; `final_url` là trang thực sự được tải (sau chuyển hướng).
    `method` cho biết cách trích: METHOD_JSON_LD hoặc METHOD_LLM.
    """

    title: str
    company: str
    text: str
    url: str
    final_url: str
    method: str
    notes: tuple[str, ...] = ()

    @property
    def source_line(self) -> str:
        """Dòng nguồn để hiển thị: "<tiêu đề> — <url>" (không có tiêu đề thì chỉ url)."""
        title = self.title or "Tin tuyển dụng"
        if self.company:
            title = f"{title} ({self.company})"
        return f"{title} — {self.url}"


class LineRange(BaseModel):
    """Một khoảng dòng (tính cả hai đầu) thuộc phần mô tả công việc."""

    start: int = Field(description="Số dòng bắt đầu")
    end: int = Field(description="Số dòng kết thúc (tính cả dòng này)")


class JDPageDraft(BaseModel):
    """Schema Structured Output: mô hình chỉ chọn dòng, không viết lại nội dung."""

    is_job_posting: bool = Field(description="Trang có phải một tin tuyển dụng không")
    title: str = Field(default="", description="Tên vị trí, chép nguyên văn từ trang")
    company: str = Field(default="", description="Tên công ty tuyển dụng, chép nguyên văn; không rõ thì để trống")
    ranges: list[LineRange] = Field(
        default_factory=list, description="Các khoảng dòng thuộc mô tả công việc, yêu cầu, quyền lợi"
    )


# ---------------------------------------------------------------- kiểm tra link

def _blocked(reason: str) -> errors.JDFetchError:
    return errors.JDFetchError(errors.JD_URL_BLOCKED_MESSAGE.format(reason=reason))


def _default_resolver(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [info[4][0] for info in infos]


def is_public_ip(address: str) -> bool:
    """True nếu địa chỉ là IP công khai định tuyến được trên Internet."""
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        mapped = ip.ipv4_mapped or ip.sixtofour
        if mapped is not None:
            ip = mapped
    return not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
        or ip.is_reserved or ip.is_unspecified or not ip.is_global
    )


def validate_url(url: str, resolver: Resolver | None = None) -> str:
    """Kiểm tra link (xem docstring module); trả link đã làm sạch hoặc báo JDFetchError."""
    url = (url or "").strip()
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise errors.JDFetchError(errors.JD_URL_INVALID_MESSAGE) from exc
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").rstrip(".").lower()
    if scheme not in ("http", "https") or not host:
        raise errors.JDFetchError(errors.JD_URL_INVALID_MESSAGE)
    if parts.username is not None or parts.password is not None:
        raise _blocked("link chứa tên đăng nhập hoặc mật khẩu")
    port = port if port is not None else (443 if scheme == "https" else 80)
    if port not in config.JD_FETCH_ALLOWED_PORTS:
        raise _blocked(f"cổng {port} không được hỗ trợ")
    if host == "localhost" or host.endswith(BLOCKED_HOST_SUFFIXES):
        raise _blocked("địa chỉ nội bộ")
    try:
        ipaddress.ip_address(host.strip("[]"))
        literal = True
    except ValueError:
        literal = False
    if literal:
        addresses = [host.strip("[]")]
    else:
        try:
            addresses = list((resolver or _default_resolver)(host, port))
        except (OSError, UnicodeError) as exc:
            raise errors.JDFetchError(errors.JD_URL_DNS_MESSAGE) from exc
    if not addresses:
        raise errors.JDFetchError(errors.JD_URL_DNS_MESSAGE)
    if not all(is_public_ip(address) for address in addresses):
        raise _blocked("địa chỉ nội bộ hoặc không công khai")
    return url


def _check_peer(response: httpx.Response) -> None:
    """Kiểm tra IP thật của máy chủ đã kết nối, nếu tầng mạng cho biết (MockTransport thì không)."""
    stream = response.extensions.get("network_stream")
    if stream is None or not hasattr(stream, "get_extra_info"):
        return
    try:
        peer = stream.get_extra_info("server_addr")
    except Exception:  # tầng mạng không hỗ trợ: bỏ qua, đã kiểm tra lúc phân giải
        return
    if peer and isinstance(peer, (tuple, list)) and not is_public_ip(str(peer[0])):
        raise _blocked("địa chỉ nội bộ hoặc không công khai")


# ---------------------------------------------------------------- tải trang

@dataclass
class _Page:
    body: bytes
    content_type: str
    charset: str | None
    final_url: str
    notes: list[str] = field(default_factory=list)


def _content_type(response: httpx.Response) -> str:
    return (response.headers.get("content-type") or "").split(";", 1)[0].strip().lower()


def _download(url: str, client: httpx.Client, resolver: Resolver | None) -> _Page:
    deadline = time.monotonic() + config.JD_FETCH_TIMEOUT_SECONDS
    current = url
    notes: list[str] = []
    for hop in range(config.JD_FETCH_MAX_REDIRECTS + 1):
        validate_url(current, resolver)
        with client.stream("GET", current, headers=REQUEST_HEADERS) as response:
            _check_peer(response)
            if response.status_code in REDIRECT_STATUSES:
                location = response.headers.get("location")
                if not location:
                    raise errors.JDFetchError(
                        errors.JD_FETCH_HTTP_MESSAGE.format(status=response.status_code)
                    )
                current = urljoin(current, location.strip())
                continue
            if response.status_code in BLOCKED_STATUSES:
                raise errors.JDFetchError(
                    errors.JD_FETCH_FORBIDDEN_MESSAGE.format(status=response.status_code)
                )
            if response.status_code >= 400:
                raise errors.JDFetchError(
                    errors.JD_FETCH_HTTP_MESSAGE.format(status=response.status_code)
                )
            content_type = _content_type(response)
            if content_type and content_type not in ALLOWED_CONTENT_TYPES:
                raise errors.JDFetchError(
                    errors.JD_FETCH_NOT_HTML_MESSAGE.format(content_type=content_type)
                )
            limit = config.JD_FETCH_MAX_BYTES
            declared = response.headers.get("content-length", "").strip()
            if declared.isdigit() and int(declared) > limit:
                raise errors.JDFetchError(
                    errors.JD_FETCH_TOO_LARGE_MESSAGE.format(limit_mb=limit / 1024 / 1024)
                )
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                if time.monotonic() > deadline:
                    raise httpx.ReadTimeout("quá thời gian tải trang")
                chunks.append(chunk)
                size += len(chunk)
                if size >= limit:
                    notes.append(NOTE_BODY_TRUNCATED.format(limit_mb=limit / 1024 / 1024))
                    break
            body = b"".join(chunks)[:limit]
            if current != url:
                notes.append(NOTE_REDIRECTED.format(url=current))
            return _Page(body, content_type, response.charset_encoding, current, notes)
    raise errors.JDFetchError(errors.JD_FETCH_TOO_MANY_REDIRECTS_MESSAGE)


_META_CHARSET_RE = re.compile(rb"<meta[^>]+charset=[\"']?\s*([A-Za-z0-9_\-]+)", re.IGNORECASE)


def decode_body(body: bytes, charset: str | None) -> str:
    """Giải mã nội dung: charset trong header → thẻ meta charset → utf-8 (thay ký tự lỗi)."""
    candidates = [charset] if charset else []
    match = _META_CHARSET_RE.search(body[:4096])
    if match:
        candidates.append(match.group(1).decode("ascii", "ignore"))
    candidates.append("utf-8")
    for name in candidates:
        try:
            return body.decode(name)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- phân tích HTML

class _PageParser(HTMLParser):
    """Gom JSON-LD, tiêu đề trang và văn bản hiển thị (bỏ thẻ ở SKIP_TAGS)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.json_ld: list[str] = []
        self.title_parts: list[str] = []
        self.og_title = ""
        self.text_parts: list[str] = []
        self.main_parts: list[str] = []
        self._skip_depth = 0
        self._main_depth = 0
        self._in_title = False
        self._json_ld_buffer: list[str] | None = None

    def _emit(self, text: str) -> None:
        self.text_parts.append(text)
        if self._main_depth:
            self.main_parts.append(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): (value or "") for name, value in attrs}
        if tag == "script" and attributes.get("type", "").strip().lower() == "application/ld+json":
            self._json_ld_buffer = []
        if tag == "meta" and attributes.get("property", "").lower() == "og:title":
            self.og_title = attributes.get("content", "").strip()
        if tag == "title":
            self._in_title = True
        if tag == "body":  # trang quên đóng </head>: phần thân vẫn được đọc
            self._skip_depth = 0
        if tag in SKIP_TAGS:
            self._skip_depth += 1
            return
        if tag in MAIN_TAGS and not self._skip_depth:
            self._main_depth += 1
        if not self._skip_depth and tag in BLOCK_TAGS:
            self._emit("\n- " if tag == "li" else "\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIP_TAGS:
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._json_ld_buffer is not None:
            self.json_ld.append("".join(self._json_ld_buffer))
            self._json_ld_buffer = None
        if tag == "title":
            self._in_title = False
        if tag in SKIP_TAGS:
            if self._skip_depth:
                self._skip_depth -= 1
            return
        if tag in MAIN_TAGS and self._main_depth and not self._skip_depth:
            self._main_depth -= 1
        if not self._skip_depth and tag in BLOCK_TAGS:
            self._emit("\n")

    def handle_data(self, data: str) -> None:
        if self._json_ld_buffer is not None:
            self._json_ld_buffer.append(data)
            return
        if self._in_title:
            self.title_parts.append(data)
        if not self._skip_depth:
            self._emit(data)

    @property
    def page_title(self) -> str:
        return self.og_title or " ".join("".join(self.title_parts).split())


def clean_lines(text: str) -> list[str]:
    """Tách văn bản thành dòng: gộp khoảng trắng, bỏ dòng rỗng, gạch đầu dòng trơ và dòng lặp liền nhau."""
    lines: list[str] = []
    for raw in normalize_text(text).splitlines():
        line = " ".join(raw.split())
        if not line or line in ("-", "•"):
            continue
        if lines and lines[-1] == line:
            continue
        lines.append(line)
    return lines


def html_to_text(markup: str) -> str:
    """Văn bản hiển thị của một đoạn HTML (dùng cho description của JobPosting)."""
    parser = _PageParser()
    parser.feed(markup)
    parser.close()
    return "\n".join(clean_lines("".join(parser.text_parts)))


def _char_count(text: str) -> int:
    return len("".join(text.split()))


# ---------------------------------------------------------------- JSON-LD JobPosting

def _iter_objects(data: Any) -> Iterable[dict[str, Any]]:
    if isinstance(data, list):
        for item in data:
            yield from _iter_objects(item)
    elif isinstance(data, dict):
        yield data
        graph = data.get("@graph")
        if graph is not None:
            yield from _iter_objects(graph)


def _is_job_posting(obj: dict[str, Any]) -> bool:
    kind = obj.get("@type")
    kinds = kind if isinstance(kind, list) else [kind]
    return any(str(k).rsplit("/", 1)[-1] == "JobPosting" for k in kinds if k)


def _as_text(value: Any) -> str:
    """Giá trị JSON-LD (chuỗi HTML, danh sách, đối tượng có name) → văn bản thuần."""
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(part for part in (_as_text(item) for item in value) if part)
    if isinstance(value, dict):
        return _as_text(value.get("name") or value.get("description") or "")
    text = html.unescape(str(value))
    return html_to_text(text) if "<" in text else "\n".join(clean_lines(text))


def find_job_posting(json_ld_blocks: Sequence[str]) -> dict[str, Any] | None:
    """Đối tượng JobPosting đầu tiên trong các khối JSON-LD; khối hỏng bị bỏ qua."""
    for block in json_ld_blocks:
        try:
            data = json.loads(block.strip())
        except (json.JSONDecodeError, ValueError):
            continue
        for obj in _iter_objects(data):
            if _is_job_posting(obj):
                return obj
    return None


def job_posting_fields(posting: dict[str, Any]) -> tuple[str, str, str]:
    """(tiêu đề, công ty, văn bản JD) từ một JobPosting."""
    title = " ".join(_as_text(posting.get("title")).split())
    organization = posting.get("hiringOrganization")
    company = " ".join(_as_text(organization).split())
    parts = [_as_text(posting.get("description"))]
    for key, heading in JOB_POSTING_TEXT_FIELDS:
        extra = _as_text(posting.get(key))
        if extra and extra not in parts[0]:
            parts.append(f"{heading}:\n{extra}")
    text = "\n\n".join(part for part in parts if part.strip())
    return title, company, text


# ---------------------------------------------------------------- tách JD bằng mô hình

def numbered_lines(lines: Sequence[str], max_chars: int) -> tuple[list[str], bool]:
    """Các dòng đầu tiên có tổng độ dài không quá `max_chars`; trả (dòng, có bị cắt không)."""
    kept: list[str] = []
    total = 0
    for line in lines:
        if total + len(line) > max_chars and kept:
            return kept, True
        kept.append(line[:max_chars])
        total += len(line)
    return kept, False


def build_prompt(lines: Sequence[str], page_title: str) -> str:
    """Prompt nhờ mô hình chọn khoảng dòng thuộc JD (không viết lại nội dung)."""
    numbered = "\n".join(f"L{number}: {line}" for number, line in enumerate(lines, start=1))
    return (
        f"[{PROMPT_VERSION}]\n"
        "Dưới đây là văn bản của một trang web, mỗi dòng có số thứ tự dạng L<số>. Hãy xác định "
        "trang có phải một tin tuyển dụng không. Nếu có:\n"
        "- ranges: các khoảng dòng (start, end, tính cả hai đầu) chứa mô tả công việc, trách "
        "nhiệm, yêu cầu, ưu tiên, quyền lợi của CHÍNH tin tuyển dụng này. Bỏ menu, quảng cáo, "
        "tin tuyển dụng khác, phần giới thiệu trang web, chân trang.\n"
        "- title: tên vị trí, chép nguyên văn như trên trang. company: tên công ty tuyển dụng, "
        "chép nguyên văn; không có thì để trống.\n"
        "- Chỉ chọn dòng, không viết lại, không tóm tắt, không thêm nội dung nào không có trên trang.\n"
        "Nếu không phải tin tuyển dụng: is_job_posting=false và ranges rỗng.\n\n"
        f"Tiêu đề trang: {page_title or '(không có)'}\n\n"
        f"Văn bản trang:\n{numbered}"
    )


def _appears_in(value: str, haystack: str) -> bool:
    value = " ".join(value.split()).casefold()
    return bool(value) and value in haystack


def select_ranges(lines: Sequence[str], ranges: Sequence[LineRange]) -> list[str]:
    """Ghép các dòng trong những khoảng mô hình chọn (sai số dòng thì bỏ), giữ thứ tự trang."""
    chosen: set[int] = set()
    for item in ranges:
        start, end = sorted((item.start, item.end))
        start, end = max(start, 1), min(end, len(lines))
        chosen.update(range(start, end + 1))
    return [lines[number - 1] for number in sorted(chosen)]


def extract_with_llm(lines: Sequence[str], page_title: str) -> tuple[str, str, str]:
    """(tiêu đề, công ty, văn bản JD) do mô hình chọn từ `lines`; báo JDFetchError nếu không có JD."""
    try:
        errors.check_api_key()
    except errors.MissingAPIKeyError as exc:
        raise errors.JDFetchError(
            errors.JD_FETCH_NEEDS_MODEL_MESSAGE.format(reason="chưa cấu hình khóa API")
        ) from exc
    try:
        draft = llm.invoke_structured(build_prompt(lines, page_title), JDPageDraft, CACHE_NAMESPACE)
    except errors.UserFacingError:
        raise
    except Exception as exc:  # hết hạn mức, lỗi mạng, đầu ra sai schema...
        raise errors.JDFetchError(errors.JD_FETCH_NEEDS_MODEL_MESSAGE.format(
            reason=f"lần gọi mô hình gặp lỗi ({type(exc).__name__})"
        )) from exc
    if not draft.is_job_posting or not draft.ranges:
        raise errors.JDFetchError(errors.JD_FETCH_NO_CONTENT_MESSAGE)
    text = "\n".join(select_ranges(lines, draft.ranges))
    haystack = " ".join(" ".join(lines).split()).casefold()
    title = " ".join(draft.title.split()) if _appears_in(draft.title, haystack) else ""
    company = " ".join(draft.company.split()) if _appears_in(draft.company, haystack) else ""
    return title, company, text


# ---------------------------------------------------------------- hàm chính

def _make_client() -> httpx.Client:
    return httpx.Client(
        follow_redirects=False,
        timeout=httpx.Timeout(config.JD_FETCH_TIMEOUT_SECONDS),
        headers=REQUEST_HEADERS,
        trust_env=False,
    )


def fetch_jd(
    url: str,
    client: httpx.Client | None = None,
    resolver: Resolver | None = None,
) -> FetchedJD:
    """Tải trang `url` một lần và trích JD (xem docstring module).

    `client`, `resolver` để test thay tầng mạng và DNS; mặc định dùng httpx và socket.
    Báo errors.JDFetchError (tiếng Việt, kèm lời mời dán văn bản JD) khi không lấy được.
    """
    url = validate_url(url, resolver)
    own_client = client is None
    client = client or _make_client()
    try:
        page = _download(url, client, resolver)
    except errors.UserFacingError:
        raise
    except httpx.TimeoutException as exc:
        raise errors.JDFetchError(
            errors.JD_FETCH_TIMEOUT_MESSAGE.format(seconds=config.JD_FETCH_TIMEOUT_SECONDS)
        ) from exc
    except httpx.TooManyRedirects as exc:
        raise errors.JDFetchError(errors.JD_FETCH_TOO_MANY_REDIRECTS_MESSAGE) from exc
    except httpx.HTTPError as exc:
        raise errors.JDFetchError(
            errors.JD_FETCH_NETWORK_MESSAGE.format(kind=type(exc).__name__)
        ) from exc
    finally:
        if own_client:
            client.close()

    markup = decode_body(page.body, page.charset)
    notes = list(page.notes)
    parser = _PageParser()
    if page.content_type == "text/plain":
        lines = clean_lines(markup)
    else:
        parser.feed(markup)
        parser.close()
        main_text = "".join(parser.main_parts)
        body_text = main_text if _char_count(main_text) >= config.JD_FETCH_MIN_TEXT_CHARS else (
            "".join(parser.text_parts)
        )
        lines = clean_lines(body_text)

        posting = find_job_posting(parser.json_ld)
        if posting is not None:
            title, company, text = job_posting_fields(posting)
            if _char_count(text) >= config.JD_FETCH_MIN_TEXT_CHARS:
                return FetchedJD(
                    title=title or parser.page_title, company=company, text=text, url=url,
                    final_url=page.final_url, method=METHOD_JSON_LD,
                    notes=tuple([NOTE_JSON_LD, *notes]),
                )

    if _char_count("\n".join(lines)) < config.JD_FETCH_MIN_TEXT_CHARS:
        raise errors.JDFetchError(errors.JD_FETCH_NO_CONTENT_MESSAGE)
    kept, truncated = numbered_lines(lines, config.JD_FETCH_MAX_PAGE_CHARS)
    if truncated:
        notes.append(NOTE_PAGE_TRUNCATED.format(chars=config.JD_FETCH_MAX_PAGE_CHARS))
    title, company, text = extract_with_llm(kept, parser.page_title)
    if _char_count(text) < config.JD_FETCH_MIN_TEXT_CHARS:
        raise errors.JDFetchError(errors.JD_FETCH_NO_CONTENT_MESSAGE)
    return FetchedJD(
        title=title or parser.page_title, company=company, text=text, url=url,
        final_url=page.final_url, method=METHOD_LLM, notes=tuple([NOTE_LLM, *notes]),
    )
