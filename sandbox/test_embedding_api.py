"""Thử gọi Google Embedding API qua career_rag/llm.py.

Script này cần .env có GOOGLE_API_KEY thật. Chưa có khóa thì sẽ báo lỗi rõ
("Thiếu GOOGLE_API_KEY...") thay vì treo máy hay báo lỗi khó hiểu.
"""
from career_rag import llm

vectors = llm.embed_texts(["Ky nang Python va RAG"])
print("So chieu vector:", len(vectors[0]))
print("Google Embedding API: OK")
