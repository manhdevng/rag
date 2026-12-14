"""Cấu hình chung cho test: mỗi test bắt đầu với cache bộ nhớ của llm rỗng.

Cache bộ nhớ (lần gọi có nội dung cá nhân) sống theo tiến trình; không xóa thì một test có
thể trúng kết quả giả của test trước khi hai test gửi cùng prompt.
"""
from __future__ import annotations

import pytest

from career_rag import config, llm


@pytest.fixture(autouse=True)
def _clear_llm_memory_cache():
    llm.clear_memory_cache()
    yield
    llm.clear_memory_cache()


@pytest.fixture(autouse=True)
def _web_search_off_and_isolated(monkeypatch, tmp_path):
    """Tìm kiếm web luôn tắt trong test (dù .env máy cá nhân có bật) và cache web ghi vào thư mục
    tạm, để test không bao giờ gọi mạng hay dùng khóa thật."""
    monkeypatch.setattr(config, "WEB_SEARCH_PROVIDER", "none")
    monkeypatch.setattr(config, "TAVILY_API_KEY", "")
    monkeypatch.setattr(config, "WEB_SEARCH_CACHE_DIR", tmp_path / "web_search_cache")


@pytest.fixture(autouse=True)
def _kb_gaps_isolated(monkeypatch, tmp_path):
    """Danh sách kỹ năng thiếu học liệu ghi vào thư mục tạm, không bao giờ vào data/kb/ thật."""
    monkeypatch.setattr(config, "KB_GAPS_PATH", tmp_path / "kb_gaps.csv")


@pytest.fixture(autouse=True)
def _app_password_off(monkeypatch):
    """Cổng mật khẩu tắt trong test (dù .env máy cá nhân có đặt APP_PASSWORD); test riêng bật lại."""
    monkeypatch.setattr(config, "APP_PASSWORD", "")


@pytest.fixture(autouse=True)
def _kb_backend_local(monkeypatch):
    """Test luôn dùng kho Chroma tạm (dù .env máy cá nhân đặt KB_BACKEND=supabase), không gọi mạng."""
    monkeypatch.setattr(config, "KB_BACKEND", "chroma")
    monkeypatch.setattr(config, "SUPABASE_URL", "")
    monkeypatch.setattr(config, "SUPABASE_KEY", "")
    monkeypatch.setattr(config, "SUPABASE_SECRET_KEY", "")
