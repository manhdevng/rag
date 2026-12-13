"""Test lấy JD từ link (career_rag/extraction/jd_fetch.py).

Không mạng, không khóa API thật: tầng mạng là httpx.MockTransport, DNS là hàm giả, mô hình là
hàm giả thay llm.invoke_structured. Mọi trang là ví dụ hư cấu (Công ty Hư Cấu A, example.com).
"""
from __future__ import annotations

import json

import httpx
import pytest

from career_rag import config, errors, llm
from career_rag.extraction import jd_fetch
from career_rag.extraction.jd_fetch import JDPageDraft, LineRange, fetch_jd

URL = "https://jobs.example.com/tin/123"
PUBLIC_IP = "93.184.216.34"

JD_BODY_LINES = [
    "Mô tả công việc:",
    "Xây dựng và bảo trì dịch vụ nội bộ cho hệ thống bán hàng hư cấu.",
    "Phối hợp với nhóm sản phẩm để phân tích yêu cầu.",
    "Yêu cầu:",
    "Thành thạo Python và SQL, có kinh nghiệm làm việc với Docker.",
    "Biết Kubernetes là lợi thế.",
    "Quyền lợi:",
    "Lương thỏa thuận, làm việc tại văn phòng hư cấu.",
]


def resolver_public(host, port):
    return [PUBLIC_IP]


def make_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


def html_response(markup: str, status: int = 200, **headers) -> httpx.Response:
    return httpx.Response(
        status, headers={"content-type": "text/html; charset=utf-8", **headers},
        content=markup.encode("utf-8"),
    )


def page_with_json_ld(posting: dict) -> str:
    return (
        "<html><head><title>Tin tuyển dụng</title>"
        f"<script type=\"application/ld+json\">{json.dumps(posting, ensure_ascii=False)}</script>"
        "</head><body><nav>Trang chủ | Việc làm</nav><p>Nội dung trang</p></body></html>"
    )


def page_without_json_ld() -> str:
    body = "".join(f"<p>{line}</p>" for line in JD_BODY_LINES)
    return (
        "<html><head><title>Lập trình viên Python - Công ty Hư Cấu A</title>"
        "<script>var tracking = 'không được lấy';</script><style>p{color:red}</style></head>"
        "<body><header>Menu đầu trang</header><nav>Đăng nhập | Đăng ký</nav>"
        "<main><h1>Lập trình viên Python</h1><p>Công ty Hư Cấu A</p>" + body + "</main>"
        "<footer>Bản quyền trang hư cấu</footer></body></html>"
    )


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("test không được gọi mô hình thật")

    monkeypatch.setattr(llm, "get_chat_model", fail)
    monkeypatch.setattr(config, "LLM_PROVIDER", "google")
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "khoa-gia")


# ---------------------------------------------------------------- kiểm tra link

@pytest.mark.parametrize("url", ["", "jobs.example.com/tin", "ftp://example.com/a", "javascript:alert(1)"])
def test_invalid_url_rejected(url):
    with pytest.raises(errors.JDFetchError) as info:
        jd_fetch.validate_url(url, resolver_public)
    assert errors.PASTE_JD_HINT in str(info.value)


@pytest.mark.parametrize("url", [
    "http://localhost/tin", "http://127.0.0.1/tin", "http://10.0.0.5/tin", "http://192.168.1.2/",
    "http://169.254.169.254/latest/meta-data/", "http://[::1]/", "http://[::ffff:127.0.0.1]/",
    "http://0.0.0.0/", "http://may-noi-bo.internal/", "http://dich-vu.localhost/",
    "https://jobs.example.com:8443/tin", "https://user:pass@jobs.example.com/tin",
])
def test_internal_or_odd_urls_blocked(url):
    with pytest.raises(errors.JDFetchError) as info:
        jd_fetch.validate_url(url, resolver_public)
    assert errors.PASTE_JD_HINT in str(info.value)


def test_hostname_resolving_to_private_ip_blocked():
    with pytest.raises(errors.JDFetchError):
        jd_fetch.validate_url(URL, lambda host, port: [PUBLIC_IP, "10.1.2.3"])


def test_dns_failure_message():
    def broken(host, port):
        raise OSError("không phân giải được")

    with pytest.raises(errors.JDFetchError) as info:
        jd_fetch.validate_url(URL, broken)
    assert "tên miền" in str(info.value)


def test_redirect_to_internal_address_blocked():
    def handler(request):
        return httpx.Response(302, headers={"location": "http://169.254.169.254/meta"})

    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=make_client(handler), resolver=resolver_public)
    assert "nội bộ" in str(info.value)


def test_redirect_hostname_checked_again():
    def resolver(host, port):
        return ["10.0.0.9"] if host == "noi-bo.example.com" else [PUBLIC_IP]

    def handler(request):
        return httpx.Response(301, headers={"location": "https://noi-bo.example.com/x"})

    with pytest.raises(errors.JDFetchError):
        fetch_jd(URL, client=make_client(handler), resolver=resolver)


def test_too_many_redirects():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": f"/buoc-{len(calls)}"})

    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=make_client(handler), resolver=resolver_public)
    assert "chuyển hướng" in str(info.value)
    assert len(calls) == config.JD_FETCH_MAX_REDIRECTS + 1


# ---------------------------------------------------------------- lỗi tải trang

@pytest.mark.parametrize("status", [403, 429])
def test_blocked_status(status):
    client = make_client(lambda request: html_response("<p>chặn</p>", status=status))
    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=client, resolver=resolver_public)
    assert str(status) in str(info.value) and errors.PASTE_JD_HINT in str(info.value)


def test_server_error_status():
    client = make_client(lambda request: html_response("lỗi", status=500))
    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=client, resolver=resolver_public)
    assert "500" in str(info.value)


def test_timeout():
    def handler(request):
        raise httpx.ConnectTimeout("chậm", request=request)

    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=make_client(handler), resolver=resolver_public)
    assert "chậm" in str(info.value) and errors.PASTE_JD_HINT in str(info.value)


def test_network_error():
    def handler(request):
        raise httpx.ConnectError("từ chối kết nối", request=request)

    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=make_client(handler), resolver=resolver_public)
    assert "ConnectError" in str(info.value)


def test_declared_too_large_rejected():
    client = make_client(lambda request: html_response(
        "<p>x</p>", **{"content-length": str(config.JD_FETCH_MAX_BYTES + 1)}
    ))
    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=client, resolver=resolver_public)
    assert "quá lớn" in str(info.value)


def test_streamed_body_cut_at_limit(monkeypatch):
    monkeypatch.setattr(config, "JD_FETCH_MAX_BYTES", 2000)
    posting = {"@type": "JobPosting", "title": "Kỹ sư dữ liệu", "description": "Yêu cầu SQL. " * 30}
    markup = page_with_json_ld(posting) + "<p>" + "đệm " * 2000 + "</p>"

    def handler(request):
        # Nội dung dạng iterator: không có Content-Length, buộc phải đọc stream rồi cắt.
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"},
                              content=iter([markup.encode("utf-8")]))

    result = fetch_jd(URL, client=make_client(handler), resolver=resolver_public)
    assert result.method == jd_fetch.METHOD_JSON_LD
    assert any("chỉ đọc phần đầu" in note for note in result.notes)


def test_non_html_rejected():
    client = make_client(lambda request: httpx.Response(
        200, headers={"content-type": "application/pdf"}, content=b"%PDF-1.4"
    ))
    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=client, resolver=resolver_public)
    assert "application/pdf" in str(info.value)


def test_javascript_only_page_has_no_content():
    markup = "<html><body><div id='app'></div><script>render()</script></body></html>"
    client = make_client(lambda request: html_response(markup))
    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=client, resolver=resolver_public)
    assert "JavaScript" in str(info.value)


def test_honest_user_agent_and_single_request():
    seen = []

    def handler(request):
        seen.append(request)
        posting = {"@type": "JobPosting", "title": "Kỹ sư", "description": "<p>" + "Yêu cầu Python. " * 20 + "</p>"}
        return html_response(page_with_json_ld(posting))

    fetch_jd(URL, client=make_client(handler), resolver=resolver_public)
    assert len(seen) == 1
    assert seen[0].headers["user-agent"] == config.JD_FETCH_USER_AGENT


# ---------------------------------------------------------------- trích nội dung

def test_json_ld_job_posting_preferred_without_model(monkeypatch):
    monkeypatch.setattr(llm, "invoke_structured", lambda *a, **k: pytest.fail("không được gọi mô hình"))
    posting = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "name": "Trang việc làm hư cấu"},
            {
                "@type": "JobPosting",
                "title": "Chuyên viên phân tích dữ liệu",
                "hiringOrganization": {"@type": "Organization", "name": "Công ty Hư Cấu A"},
                "description": "&lt;p&gt;Mô tả công việc:&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Làm báo cáo "
                               "bằng SQL và Power BI&lt;/li&gt;&lt;li&gt;Phân tích số liệu bán "
                               "hàng hằng tuần cho các phòng ban&lt;/li&gt;&lt;/ul&gt;"
                               "&lt;p&gt;Yêu cầu: thành thạo Excel, biết Python là lợi thế.&lt;/p&gt;",
                "qualifications": "Tốt nghiệp ngành liên quan.",
            },
        ],
    }
    client = make_client(lambda request: html_response(page_with_json_ld(posting)))
    result = fetch_jd(URL, client=client, resolver=resolver_public)
    assert result.method == jd_fetch.METHOD_JSON_LD
    assert result.title == "Chuyên viên phân tích dữ liệu"
    assert result.company == "Công ty Hư Cấu A"
    assert "<" not in result.text and "- Làm báo cáo bằng SQL và Power BI" in result.text
    assert "Tốt nghiệp ngành liên quan." in result.text
    assert "Trang chủ" not in result.text
    assert result.url == URL
    assert result.source_line == f"Chuyên viên phân tích dữ liệu (Công ty Hư Cấu A) — {URL}"


def test_broken_json_ld_is_ignored_and_llm_used(monkeypatch):
    seen = {}

    def fake(prompt, schema, namespace):
        assert schema is JDPageDraft and namespace == jd_fetch.CACHE_NAMESPACE
        seen["prompt"] = prompt
        return JDPageDraft(is_job_posting=True, title="Lập trình viên Python",
                           company="Công ty Hư Cấu A", ranges=[LineRange(start=3, end=10)])

    monkeypatch.setattr(llm, "invoke_structured", fake)
    markup = page_without_json_ld().replace(
        "</head>", "<script type='application/ld+json'>{hỏng</script></head>"
    )
    result = fetch_jd(URL, client=make_client(lambda r: html_response(markup)), resolver=resolver_public)
    assert result.method == jd_fetch.METHOD_LLM
    assert "L1: Lập trình viên Python" in seen["prompt"]
    for removed in ("tracking", "Menu đầu trang", "Đăng nhập", "Bản quyền", "color:red"):
        assert removed not in seen["prompt"]
    assert result.text.splitlines() == JD_BODY_LINES
    assert result.title == "Lập trình viên Python" and result.company == "Công ty Hư Cấu A"


def test_llm_cannot_add_content_or_invent_title(monkeypatch):
    def fake(prompt, schema, namespace):
        return JDPageDraft(is_job_posting=True, title="Giám đốc bịa ra", company="Tập đoàn không có",
                           ranges=[LineRange(start=10, end=3), LineRange(start=999, end=1000)])

    monkeypatch.setattr(llm, "invoke_structured", fake)
    result = fetch_jd(URL, client=make_client(lambda r: html_response(page_without_json_ld())),
                      resolver=resolver_public)
    assert result.text.splitlines() == JD_BODY_LINES  # khoảng ngược được sửa, khoảng ngoài trang bị bỏ
    assert result.company == ""
    assert result.title == "Lập trình viên Python - Công ty Hư Cấu A"  # lấy từ <title> của trang


def test_llm_says_not_a_job_posting(monkeypatch):
    monkeypatch.setattr(llm, "invoke_structured",
                        lambda *a, **k: JDPageDraft(is_job_posting=False))
    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=make_client(lambda r: html_response(page_without_json_ld())),
                 resolver=resolver_public)
    assert "Không tìm thấy nội dung mô tả công việc" in str(info.value)


def test_llm_failure_invites_paste(monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("429 quota")

    monkeypatch.setattr(llm, "invoke_structured", broken)
    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=make_client(lambda r: html_response(page_without_json_ld())),
                 resolver=resolver_public)
    assert "RuntimeError" in str(info.value) and errors.PASTE_JD_HINT in str(info.value)


def test_missing_key_without_json_ld_invites_paste(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_API_KEY", "")
    with pytest.raises(errors.JDFetchError) as info:
        fetch_jd(URL, client=make_client(lambda r: html_response(page_without_json_ld())),
                 resolver=resolver_public)
    assert "khóa API" in str(info.value)


def test_long_page_truncated_before_model(monkeypatch):
    monkeypatch.setattr(config, "JD_FETCH_MAX_PAGE_CHARS", 300)
    seen = {}

    def fake(prompt, schema, namespace):
        seen["prompt"] = prompt
        return JDPageDraft(is_job_posting=True, ranges=[LineRange(start=1, end=50)])

    monkeypatch.setattr(llm, "invoke_structured", fake)
    monkeypatch.setattr(config, "JD_FETCH_MIN_TEXT_CHARS", 50)
    markup = "<body>" + "".join(f"<p>Dòng yêu cầu số {i} của tin hư cấu</p>" for i in range(100)) + "</body>"
    result = fetch_jd(URL, client=make_client(lambda r: html_response(markup)), resolver=resolver_public)
    assert "Dòng yêu cầu số 99" not in seen["prompt"]
    assert any("quá dài" in note for note in result.notes)


def test_redirect_followed_and_noted(monkeypatch):
    posting = {"@type": "JobPosting", "title": "Kỹ sư", "description": "Yêu cầu Python và SQL. " * 15}

    def handler(request):
        if request.url.path == "/tin/123":
            return httpx.Response(301, headers={"location": "/tin/123-moi"})
        return html_response(page_with_json_ld(posting))

    result = fetch_jd(URL, client=make_client(handler), resolver=resolver_public)
    assert result.final_url == "https://jobs.example.com/tin/123-moi"
    assert result.url == URL
    assert any("chuyển hướng" in note for note in result.notes)


def test_decode_uses_meta_charset():
    body = "<meta charset='windows-1252'><p>Café crème</p>".encode("cp1252")
    assert "Café" in jd_fetch.decode_body(body, None)
