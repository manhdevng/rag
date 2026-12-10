"""Cấu hình chung cho test: mỗi test bắt đầu với cache bộ nhớ của llm rỗng.

Cache bộ nhớ (lần gọi có nội dung cá nhân) sống theo tiến trình; không xóa thì một test có
thể trúng kết quả giả của test trước khi hai test gửi cùng prompt.
"""
from __future__ import annotations

import pytest

from career_rag import llm


@pytest.fixture(autouse=True)
def _clear_llm_memory_cache():
    llm.clear_memory_cache()
    yield
    llm.clear_memory_cache()
