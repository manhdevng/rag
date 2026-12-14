"""Test cổng mật khẩu chung (career_rag/ui/access.py) và cách app.py dùng nó (AppTest)."""
from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from career_rag import config
from career_rag.ui import access, display
from tests.test_app_smoke import offline_app  # noqa: F401 — fixture autouse: app chạy không mạng

SHELL_PATH = str(Path(__file__).resolve().parent.parent / "app.py")  # khung chung có cổng mật khẩu

SECRET = "mat-khau-thu-hu-cau"


class Clock:
    def __init__(self) -> None:
        self.value = 1000.0

    def __call__(self) -> float:
        return self.value


def test_gate_off_when_no_password():
    state: dict = {}
    assert not access.password_required("")
    assert access.is_authenticated(state, "")


def test_correct_password_authenticates():
    state: dict = {}
    assert not access.is_authenticated(state, SECRET)
    result = access.try_password(state, SECRET, SECRET)
    assert result.ok and access.is_authenticated(state, SECRET)


def test_wrong_and_empty_password():
    state: dict = {}
    assert access.try_password(state, "sai", SECRET).message == access.WRONG_PASSWORD_MESSAGE
    assert access.try_password(state, "", SECRET).message == access.EMPTY_PASSWORD_MESSAGE
    assert not access.is_authenticated(state, SECRET)


def test_lockout_after_max_attempts_then_unlocks(monkeypatch):
    monkeypatch.setattr(config, "APP_PASSWORD_MAX_ATTEMPTS", 3)
    monkeypatch.setattr(config, "APP_PASSWORD_LOCK_SECONDS", 30)
    state: dict = {}
    clock = Clock()
    for _ in range(2):
        assert access.try_password(state, "sai", SECRET, now=clock).message == access.WRONG_PASSWORD_MESSAGE
    locked = access.try_password(state, "sai", SECRET, now=clock)
    assert "30 giây" in locked.message
    # Đang khóa: kể cả mật khẩu đúng cũng chưa được nhận.
    assert not access.try_password(state, SECRET, SECRET, now=clock).ok
    clock.value += 31
    assert access.try_password(state, SECRET, SECRET, now=clock).ok


def test_success_resets_failed_counter():
    state: dict = {}
    access.try_password(state, "sai", SECRET)
    access.try_password(state, SECRET, SECRET)
    assert access.FAILED_KEY not in state


# ---------------------------------------------------------------- app.py (AppTest)

def test_app_shows_gate_and_hides_content(monkeypatch):
    monkeypatch.setattr(config, "APP_PASSWORD", SECRET)
    at = AppTest.from_file(SHELL_PATH, default_timeout=30)
    at.run()
    assert not at.exception
    assert not any(display.PRIVACY_NOTICE == info.value for info in at.info)
    assert not at.chat_input  # trang trò chuyện chưa hiện

    at.text_input[0].input("sai")
    at.button[0].click().run()
    assert any(access.WRONG_PASSWORD_MESSAGE == e.value for e in at.error)

    at.text_input[0].input(SECRET)
    at.button[0].click().run()
    assert not at.exception
    assert any(display.PRIVACY_NOTICE == info.value for info in at.info)
    assert at.chat_input  # vào thẳng trang trò chuyện


def test_app_without_password_opens_directly():
    at = AppTest.from_file(SHELL_PATH, default_timeout=30)
    at.run()
    assert any(display.PRIVACY_NOTICE == info.value for info in at.info)
