"""Thử gọi Google Chat API (Gemini) qua career_rag/llm.py.

Script này cần .env có GOOGLE_API_KEY thật và LLM_PROVIDER=google. Chưa có khóa thì sẽ
báo lỗi rõ ("Thiếu GOOGLE_API_KEY...") thay vì treo máy hay báo lỗi khó hiểu.
"""
from career_rag import llm

reply = llm.chat("Chao, ban co hoat dong khong?")
print("Phan hoi tu model chat:", reply)
print("Google Chat API: OK")
