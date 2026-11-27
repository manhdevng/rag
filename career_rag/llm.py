"""Điểm gọi mô hình ngôn ngữ và embedding duy nhất của dự án.

Không gọi SDK nhà cung cấp ở bất cứ module nào khác ngoài file này.
Mọi kết quả gọi mô hình được cache theo hash đầu vào để tiết kiệm hạn mức miễn phí.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from career_rag import config

config.LLM_CACHE_DIR.mkdir(parents=True, exist_ok=True)


class SkillList(BaseModel):
    """Schema Structured Output: danh sách tên kỹ năng được nhắc tới trong một văn bản.

    Dùng với `with_structured_output()` của LangChain để ép model trả đúng JSON
    theo schema này, thay vì văn bản tự do rồi phải tự parse (dễ sai, dễ bịa thêm).
    """

    skills: list[str]


def _cache_path(namespace: str, key: str) -> Path:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return config.LLM_CACHE_DIR / f"{namespace}_{digest}.json"


def _read_cache(namespace: str, key: str) -> Any | None:
    path = _cache_path(namespace, key)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _write_cache(namespace: str, key: str, value: Any) -> None:
    path = _cache_path(namespace, key)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def get_chat_model():
    """Trả về chat model LangChain theo LLM_PROVIDER đã chốt trong .env."""
    api_key = config.require_api_key()
    if config.LLM_PROVIDER == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=config.GOOGLE_CHAT_MODEL, google_api_key=api_key)

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(model=config.OPENAI_CHAT_MODEL, api_key=api_key)


def get_embedding_model():
    """Trả về embedding model. Luôn dùng Google API — đã chốt, bất kể LLM_PROVIDER."""
    api_key = config.require_embedding_key()
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    return GoogleGenerativeAIEmbeddings(model=config.EMBEDDING_MODEL, google_api_key=api_key)


def chat(prompt: str) -> str:
    """Gọi chat model một lần, có cache theo hash của (provider, model, prompt)."""
    model_name = config.GOOGLE_CHAT_MODEL if config.LLM_PROVIDER == "google" else config.OPENAI_CHAT_MODEL
    cache_key = f"{config.LLM_PROVIDER}:{model_name}:{prompt}"
    cached = _read_cache("chat", cache_key)
    if cached is not None:
        return cached["text"]

    model = get_chat_model()
    result = model.invoke(prompt)
    text = result.content if hasattr(result, "content") else str(result)
    _write_cache("chat", cache_key, {"text": text})
    return text


def extract_skills_structured(text: str) -> SkillList:
    """Gọi chat model để trích kỹ năng từ `text`, ép trả JSON theo schema SkillList.

    Dùng `with_structured_output()` của LangChain (Structured Output/Function Calling)
    thay vì yêu cầu model trả văn bản tự do rồi tự parse — tránh JSON sai định dạng
    và giảm rủi ro model bịa thêm nội dung ngoài schema đã khai báo.

    Chỉ trích những kỹ năng thực sự được nhắc tới trong `text`, không chuẩn hóa/alias
    (việc đó thuộc career_rag/matching/, không phải ở đây).

    Cache theo hash của (provider, model, text) ở namespace riêng "skills" — tách khỏi
    cache "chat" hiện có — để không gọi lại model khi gặp đúng đầu vào đã xử lý.
    """
    model_name = config.GOOGLE_CHAT_MODEL if config.LLM_PROVIDER == "google" else config.OPENAI_CHAT_MODEL
    cache_key = f"{config.LLM_PROVIDER}:{model_name}:{text}"
    cached = _read_cache("skills", cache_key)
    if cached is not None:
        return SkillList(**cached)

    model = get_chat_model()
    structured_model = model.with_structured_output(SkillList)
    prompt = (
        "Liệt kê tất cả các kỹ năng (kỹ thuật và kỹ năng mềm) được nhắc tới trong "
        "văn bản dưới đây. Chỉ liệt kê kỹ năng thực sự xuất hiện hoặc được hàm ý rõ "
        "ràng trong văn bản, tuyệt đối không suy diễn hay bịa thêm kỹ năng không có.\n\n"
        f"Văn bản:\n{text}"
    )
    result = structured_model.invoke(prompt)

    if isinstance(result, SkillList):
        skill_list = result
    elif isinstance(result, dict):
        skill_list = SkillList(**result)
    elif isinstance(result, BaseModel):
        skill_list = SkillList(**result.model_dump())
    else:
        raise TypeError(
            f"with_structured_output(SkillList) trả về kiểu không mong đợi: {type(result)!r}"
        )

    _write_cache("skills", cache_key, skill_list.model_dump())
    return skill_list


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Nhúng một danh sách văn bản, có cache theo hash từng văn bản."""
    vectors: list[list[float] | None] = [None] * len(texts)
    to_embed: list[tuple[int, str]] = []

    for i, text in enumerate(texts):
        cache_key = f"{config.EMBEDDING_MODEL}:{text}"
        cached = _read_cache("embed", cache_key)
        if cached is not None:
            vectors[i] = cached["vector"]
        else:
            to_embed.append((i, text))

    if to_embed:
        model = get_embedding_model()
        fresh = model.embed_documents([text for _, text in to_embed])
        for (i, text), vector in zip(to_embed, fresh):
            vectors[i] = vector
            _write_cache("embed", f"{config.EMBEDDING_MODEL}:{text}", {"vector": vector})

    return vectors  # type: ignore[return-value]
