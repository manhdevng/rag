"""Cổng mật khẩu chung cho app (quyết định 13/12/2026).

Mục đích duy nhất: khi deploy công khai, người không có mật khẩu không dùng được app nên không
tiêu hạn mức API. Đây KHÔNG phải tài khoản hay phân quyền (nằm ngoài phạm vi theo CLAUDE.md):
mọi người có mật khẩu dùng chung một quyền, app không biết ai là ai, không lưu gì theo người dùng.

- config.APP_PASSWORD rỗng → cổng tắt (chạy trên máy như trước).
- So sánh bằng hmac.compare_digest để không lộ thông tin qua thời gian so sánh.
- Nhập sai config.APP_PASSWORD_MAX_ATTEMPTS lần liên tiếp trong một phiên thì phải chờ
  config.APP_PASSWORD_LOCK_SECONDS giây. Giới hạn theo phiên nên chỉ làm chậm việc dò thử, không
  chặn được người mở phiên mới; đủ cho bản demo, không thay cho cơ chế xác thực thật.
- Trạng thái nằm trong một dict (st.session_state khi chạy app) nên test được không cần Streamlit.
"""
from __future__ import annotations

import hmac
import time
from collections.abc import Callable, MutableMapping
from dataclasses import dataclass
from typing import Any

from career_rag import config

AUTH_KEY = "_app_authenticated"
FAILED_KEY = "_app_failed_attempts"
LOCKED_UNTIL_KEY = "_app_locked_until"
#: Các khóa phải giữ lại khi người dùng bấm "Cuộc trò chuyện mới" (xóa dữ liệu phiên) (không bắt nhập lại mật khẩu).
PRESERVED_KEYS: tuple[str, ...] = (AUTH_KEY,)

WRONG_PASSWORD_MESSAGE = "Mật khẩu không đúng."
LOCKED_MESSAGE = "Bạn đã nhập sai nhiều lần. Vui lòng thử lại sau {seconds} giây."
EMPTY_PASSWORD_MESSAGE = "Vui lòng nhập mật khẩu."


@dataclass(frozen=True)
class AttemptResult:
    ok: bool
    message: str = ""


def password_required(expected: str | None = None) -> bool:
    """Cổng có bật không (mật khẩu cấu hình khác rỗng)."""
    expected = config.APP_PASSWORD if expected is None else expected
    return bool(expected)


def is_authenticated(state: MutableMapping[str, Any], expected: str | None = None) -> bool:
    """Đã được vào app chưa; cổng tắt thì luôn đúng."""
    return not password_required(expected) or bool(state.get(AUTH_KEY))


def password_matches(entered: str, expected: str) -> bool:
    return hmac.compare_digest(entered.encode("utf-8"), expected.encode("utf-8"))


def try_password(
    state: MutableMapping[str, Any],
    entered: str,
    expected: str | None = None,
    now: Callable[[], float] = time.monotonic,
) -> AttemptResult:
    """Xử lý một lần nhập mật khẩu; cập nhật `state` (đếm lần sai, khóa tạm, đã vào)."""
    expected = config.APP_PASSWORD if expected is None else expected
    if not expected:
        state[AUTH_KEY] = True
        return AttemptResult(True)
    current = now()
    locked_until = float(state.get(LOCKED_UNTIL_KEY) or 0)
    if current < locked_until:
        return AttemptResult(False, LOCKED_MESSAGE.format(seconds=int(locked_until - current) + 1))
    if not entered:
        return AttemptResult(False, EMPTY_PASSWORD_MESSAGE)
    if password_matches(entered, expected):
        state[AUTH_KEY] = True
        state.pop(FAILED_KEY, None)
        state.pop(LOCKED_UNTIL_KEY, None)
        return AttemptResult(True)
    failed = int(state.get(FAILED_KEY) or 0) + 1
    if failed >= config.APP_PASSWORD_MAX_ATTEMPTS:
        state[FAILED_KEY] = 0
        state[LOCKED_UNTIL_KEY] = current + config.APP_PASSWORD_LOCK_SECONDS
        return AttemptResult(
            False, LOCKED_MESSAGE.format(seconds=config.APP_PASSWORD_LOCK_SECONDS)
        )
    state[FAILED_KEY] = failed
    return AttemptResult(False, WRONG_PASSWORD_MESSAGE)
