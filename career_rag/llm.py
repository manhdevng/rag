"""Điểm gọi mô hình ngôn ngữ và embedding duy nhất của dự án.

Không gọi SDK nhà cung cấp ở bất cứ module nào khác ngoài file này.
Mọi kết quả gọi mô hình được cache theo hash đầu vào để tiết kiệm hạn mức miễn phí.

Hai tầng cache:
- Đĩa (.cache/llm/): mặc định cho mọi lần gọi.
- Bộ nhớ tiến trình: cho lần gọi có nội dung cá nhân (`personal=True`: văn bản CV, câu trả
  lời phỏng vấn) khi config.LLM_DISK_CACHE_PERSONAL tắt (mặc định, áp cho app). Khi đó KHÔNG
  ghi và KHÔNG đọc file cache đĩa cho lần gọi đó. Khóa là hash của toàn bộ đầu vào (provider,
  model, nhiệt độ, schema, prompt), nên hai người dùng chỉ dùng chung kết quả khi gửi đúng cùng
  nội dung, và khi đó kết quả cũng chính là kết quả cho nội dung của họ. Bộ nhớ có giới hạn
  config.LLM_MEMORY_CACHE_MAX_ITEMS mục, bỏ mục cũ nhất khi đầy, mất khi tiến trình khởi động lại.
"""
from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from career_rag import config

config.LLM_CACHE_DIR.mkdir(parents=True, exist_ok=True)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class SkillList(BaseModel):
    """Schema Structured Output: danh sách tên kỹ năng được nhắc tới trong một văn bản.

    Dùng với `with_structured_output()` của LangChain để ép model trả đúng JSON
    theo schema này, thay vì văn bản tự do rồi phải tự parse (dễ sai, dễ bịa thêm).
    """

    skills: list[str]


_MEMORY_CACHE: "OrderedDict[str, str]" = OrderedDict()


def _digest(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _cache_path(namespace: str, key: str) -> Path:
    return config.LLM_CACHE_DIR / f"{namespace}_{_digest(key)}.json"


def _use_disk(personal: bool) -> bool:
    """Lần gọi này có được dùng cache đĩa không (xem docstring module)."""
    return not personal or config.LLM_DISK_CACHE_PERSONAL


def _read_cache(namespace: str, key: str, personal: bool = False) -> Any | None:
    if not _use_disk(personal):
        memory_key = f"{namespace}_{_digest(key)}"
        raw = _MEMORY_CACHE.get(memory_key)
        if raw is None:
            return None
        _MEMORY_CACHE.move_to_end(memory_key)
        return json.loads(raw)
    path = _cache_path(namespace, key)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _write_cache(namespace: str, key: str, value: Any, personal: bool = False) -> None:
    payload = json.dumps(value, ensure_ascii=False)
    if not _use_disk(personal):
        memory_key = f"{namespace}_{_digest(key)}"
        _MEMORY_CACHE[memory_key] = payload
        _MEMORY_CACHE.move_to_end(memory_key)
        while len(_MEMORY_CACHE) > max(0, config.LLM_MEMORY_CACHE_MAX_ITEMS):
            _MEMORY_CACHE.popitem(last=False)
        return
    _cache_path(namespace, key).write_text(payload, encoding="utf-8")


def clear_memory_cache() -> None:
    """Xóa cache bộ nhớ (dùng trong test, hoặc khi người dùng muốn xóa dữ liệu phiên)."""
    _MEMORY_CACHE.clear()


def chat_model_name() -> str:
    """Tên chat model đang dùng theo LLM_PROVIDER."""
    return config.GOOGLE_CHAT_MODEL if config.LLM_PROVIDER == "google" else config.OPENAI_CHAT_MODEL


def model_metadata() -> dict[str, Any]:
    """Cấu hình mô hình cần ghi kèm mỗi kết quả đo (ADR 0001 mục 4): nhà cung cấp, model, nhiệt độ.

    Phiên bản prompt do từng module sinh nội dung tự thêm (ví dụ evidence_llm.PROMPT_VERSION).
    """
    return {
        "provider": config.LLM_PROVIDER,
        "model": chat_model_name(),
        "temperature": config.LLM_TEMPERATURE,
    }


def _model_signature() -> str:
    """Phần đầu khóa cache: đổi nhà cung cấp, model hay nhiệt độ thì không trúng cache cũ."""
    return f"{config.LLM_PROVIDER}:{chat_model_name()}:t={config.LLM_TEMPERATURE}"


def get_chat_model():
    """Trả về chat model LangChain theo LLM_PROVIDER, nhiệt độ lấy từ config.LLM_TEMPERATURE."""
    api_key = config.require_api_key()
    if config.LLM_PROVIDER == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=config.GOOGLE_CHAT_MODEL,
            google_api_key=api_key,
            temperature=config.LLM_TEMPERATURE,
        )

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=config.OPENAI_CHAT_MODEL, api_key=api_key, temperature=config.LLM_TEMPERATURE
    )


def get_embedding_model():
    """Trả về embedding model. Luôn dùng Google API — đã chốt, bất kể LLM_PROVIDER."""
    api_key = config.require_embedding_key()
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    return GoogleGenerativeAIEmbeddings(model=config.EMBEDDING_MODEL, google_api_key=api_key)


def chat(prompt: str, personal: bool = False) -> str:
    """Gọi chat model một lần, có cache theo hash của (provider, model, nhiệt độ, prompt).

    `personal=True` khi prompt có nội dung cá nhân (CV, câu trả lời): xem docstring module.
    """
    cache_key = f"{_model_signature()}:{prompt}"
    cached = _read_cache("chat", cache_key, personal)
    if cached is not None:
        return cached["text"]

    model = get_chat_model()
    result = model.invoke(prompt)
    text = result.content if hasattr(result, "content") else str(result)
    _write_cache("chat", cache_key, {"text": text}, personal)
    return text


def extract_skills_structured(text: str, personal: bool = False) -> SkillList:
    """Gọi chat model để trích kỹ năng từ `text`, ép trả JSON theo schema SkillList.

    Dùng `with_structured_output()` của LangChain (Structured Output/Function Calling)
    thay vì yêu cầu model trả văn bản tự do rồi tự parse — tránh JSON sai định dạng
    và giảm rủi ro model bịa thêm nội dung ngoài schema đã khai báo.

    Chỉ trích những kỹ năng thực sự được nhắc tới trong `text`, không chuẩn hóa/alias
    (việc đó thuộc career_rag/matching/, không phải ở đây).

    Cache theo hash của (provider, model, nhiệt độ, text) ở namespace riêng "skills" — tách khỏi
    cache "chat" hiện có — để không gọi lại model khi gặp đúng đầu vào đã xử lý.
    """
    cache_key = f"{_model_signature()}:{text}"
    cached = _read_cache("skills", cache_key, personal)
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

    _write_cache("skills", cache_key, skill_list.model_dump(), personal)
    return skill_list


def invoke_structured(
    prompt: str, schema: type[SchemaT], namespace: str, personal: bool = False
) -> SchemaT:
    """Gọi chat model một lần, ép trả JSON theo `schema` (Pydantic), có cache.

    Dùng chung cho mọi tác vụ cần Structured Output ngoài trích kỹ năng (ví dụ phân loại
    minh chứng ở career_rag/matching/evidence_llm.py), để không module nào phải tự gọi
    get_chat_model(). Khóa cache gồm (provider, model, nhiệt độ, tên schema, prompt) và lưu ở
    namespace riêng; prompt nên chứa phiên bản prompt để đổi prompt thì không trúng cache cũ.

    `personal=True` khi prompt có nội dung cá nhân (văn bản CV, câu trả lời người dùng): khi
    config.LLM_DISK_CACHE_PERSONAL tắt thì chỉ cache trong bộ nhớ (xem docstring module).
    """
    cache_key = f"{_model_signature()}:{schema.__name__}:{prompt}"
    cached = _read_cache(namespace, cache_key, personal)
    if cached is not None:
        return schema.model_validate(cached)

    model = get_chat_model()
    result = model.with_structured_output(schema).invoke(prompt)
    if isinstance(result, schema):
        parsed = result
    elif isinstance(result, dict):
        parsed = schema.model_validate(result)
    elif isinstance(result, BaseModel):
        parsed = schema.model_validate(result.model_dump())
    else:
        raise TypeError(
            f"with_structured_output({schema.__name__}) trả về kiểu không mong đợi: {type(result)!r}"
        )

    _write_cache(namespace, cache_key, parsed.model_dump(), personal)
    return parsed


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


def embed_query(text: str) -> list[float]:
    """Nhúng một câu truy vấn, có cache theo hash của (tên embedding model, text).

    Dùng `embed_query` của LangChain (khác `embed_documents` ở embed_texts: Gemini nhúng
    truy vấn và tài liệu theo hai task type khác nhau), nên lưu ở namespace riêng
    "embed_query" để vector truy vấn không lẫn với vector tài liệu trong cache.
    """
    cache_key = f"{config.EMBEDDING_MODEL}:{text}"
    cached = _read_cache("embed_query", cache_key)
    if cached is not None:
        return cached["vector"]

    vector = list(get_embedding_model().embed_query(text))
    _write_cache("embed_query", cache_key, {"vector": vector})
    return vector
