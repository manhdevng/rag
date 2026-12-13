"""Test phân loại lỗi gọi API mô hình (errors.classify_provider_error, errors.to_user_message).

Lỗi giả dựng lại hình dạng lỗi của SDK (mã HTTP trong thuộc tính, lỗi gốc bọc trong __cause__),
không import thư viện của nhà cung cấp, không gọi mạng.
"""
from __future__ import annotations

import pytest

from career_rag import errors


class FakeSDKError(Exception):
    """Giống google.genai.errors.ClientError / ServerError: có thuộc tính `code`."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(f"{code} {message}")
        self.code = code


class FakeResponse:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code


class FakeHTTPError(Exception):
    """Giống lỗi của SDK OpenAI/httpx: mã HTTP nằm ở `response.status_code`."""

    def __init__(self, status_code: int) -> None:
        super().__init__("lỗi HTTP")
        self.response = FakeResponse(status_code)


class APITimeoutError(Exception):
    pass


class RateLimitError(Exception):
    pass


def wrapped(inner: BaseException) -> Exception:
    """Bọc lỗi như LangChain: lỗi ngoài là GoogleGenerativeAIError, lỗi gốc ở __cause__."""
    try:
        raise inner
    except BaseException as exc:  # noqa: BLE001
        outer = RuntimeError("Error embedding content")
        outer.__cause__ = exc
        return outer


@pytest.mark.parametrize(
    ("exc", "kind"),
    [
        (FakeSDKError(429, "RESOURCE_EXHAUSTED"), errors.PROVIDER_RATE_LIMIT),
        (FakeSDKError(503, "UNAVAILABLE"), errors.PROVIDER_UNAVAILABLE),
        (FakeSDKError(504, "DEADLINE_EXCEEDED"), errors.PROVIDER_TIMEOUT),
        (FakeSDKError(400, "API key not valid. API_KEY_INVALID"), errors.PROVIDER_AUTH),
        (FakeHTTPError(429), errors.PROVIDER_RATE_LIMIT),
        (FakeHTTPError(401), errors.PROVIDER_AUTH),
        (TimeoutError(), errors.PROVIDER_TIMEOUT),
        (APITimeoutError("hết giờ"), errors.PROVIDER_TIMEOUT),
        (RateLimitError("chậm lại"), errors.PROVIDER_RATE_LIMIT),
        (RuntimeError("The model is overloaded. Please try again later."), errors.PROVIDER_UNAVAILABLE),
        (wrapped(FakeSDKError(429, "RESOURCE_EXHAUSTED")), errors.PROVIDER_RATE_LIMIT),
        (wrapped(FakeSDKError(503, "UNAVAILABLE")), errors.PROVIDER_UNAVAILABLE),
    ],
)
def test_classify_provider_error(exc, kind):
    assert errors.classify_provider_error(exc) == kind


@pytest.mark.parametrize("exc", [ValueError("sai định dạng"), KeyError("x"), RuntimeError("lạ")])
def test_unrelated_errors_not_classified(exc):
    assert errors.classify_provider_error(exc) is None
    assert errors.to_user_message(exc) == errors.GENERIC_MESSAGE.format(kind=type(exc).__name__)


def test_user_message_is_friendly_and_hides_details():
    secret = "AIzaFAKEKEY-khong-duoc-hien"
    exc = wrapped(FakeSDKError(429, f"RESOURCE_EXHAUSTED key={secret}"))
    message = errors.to_user_message(exc)
    assert message == errors.PROVIDER_ERROR_MESSAGES[errors.PROVIDER_RATE_LIMIT]
    assert "1 phút" in message
    assert secret not in message


def test_cyclic_cause_chain_terminates():
    a, b = RuntimeError("a"), RuntimeError("b")
    a.__cause__, b.__cause__ = b, a
    assert errors.classify_provider_error(a) is None


def test_user_facing_errors_keep_their_message():
    exc = errors.MissingAPIKeyError("Thiếu khóa")
    assert errors.to_user_message(exc) == "Thiếu khóa"
