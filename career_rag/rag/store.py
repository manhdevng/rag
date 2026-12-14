"""Kho vector học liệu trên ChromaDB tại config.CHROMA_DIR.

Embedding: LUÔN tính qua career_rag.llm.embed_texts (có cache) rồi đưa vector vào Chroma.
Collection được mở với embedding_function=None nên Chroma không bao giờ dùng hàm nhúng
mặc định của nó (model ONNX all-MiniLM-L6-v2: tải từ mạng khi gọi lần đầu và tốn thêm
RAM cho onnxruntime). Đã kiểm tra với chromadb 1.5.9: import chromadb và mở collection
như dưới đây không nạp onnxruntime. Telemetry ẩn danh của Chroma cũng được tắt để không
gọi mạng.

Mã hóa skills trong metadata (Chroma chỉ nhận giá trị str/int/float/bool, không nhận list):
- `skills`: chuỗi ngăn bằng taxonomy_io.SEP, để hiển thị và đọc lại thành danh sách;
- mỗi kỹ năng thêm một khóa boolean `skill:<canonical>` = True, để lọc NGAY TRONG Chroma
  bằng where {"skill:Python": True}, nhiều kỹ năng thì ghép $or. Lọc trong Chroma (trước
  khi lấy top-k) đúng hơn lọc phía Python sau khi lấy top-k, vì lọc sau có thể làm rơi
  hết kết quả dù kho vẫn có tài liệu khớp.

Id tài liệu: "<position>:<16 ký tự đầu sha1(url)>" — ổn định theo url, nên nạp lại là
upsert (ghi đè), không nhân đôi. Có position trong id vì một url có thể xuất hiện ở file
của hai vị trí với siêu dữ liệu khác nhau; truy xuất không lọc vị trí sẽ bỏ trùng url.
"""
from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from career_rag import config, llm
from career_rag.matching.taxonomy_io import join_multi
from career_rag.rag.learning_io import LEVEL_DISPLAY, LearningResource

SKILL_KEY_PREFIX = "skill:"
# Khoảng cách cosine: điểm truy xuất = 1 - khoảng cách = độ tương đồng cosine.
DISTANCE_SPACE = "cosine"


class KnowledgeBaseError(RuntimeError):
    """Kho chưa được nạp, hoặc được nạp bằng embedding model khác cấu hình hiện tại."""


@dataclass
class IngestReport:
    """Tóm tắt một lần nạp kho."""

    upserted: int = 0
    removed: list[str] = field(default_factory=list)
    positions: list[str] = field(default_factory=list)


def skill_key(canonical: str) -> str:
    """Tên khóa metadata boolean đánh dấu tài liệu dạy kỹ năng `canonical`."""
    return f"{SKILL_KEY_PREFIX}{canonical}"


def resource_id(resource: LearningResource) -> str:
    """Id ổn định của học liệu trong kho, sinh từ vị trí và url."""
    digest = hashlib.sha1(resource.url.encode("utf-8")).hexdigest()[:16]
    return f"{resource.position}:{digest}"


def resource_metadata(resource: LearningResource) -> dict[str, Any]:
    """Siêu dữ liệu lưu kèm tài liệu, dạng Chroma chấp nhận (không có list, không có None)."""
    metadata: dict[str, Any] = {
        "position": resource.position,
        "title": resource.title,
        "publisher": resource.publisher,
        "url": resource.url,
        "skills": join_multi(resource.skills),
        "level": resource.level,
        "language": resource.language,
        "accessed": resource.accessed,
    }
    if resource.duration_hours is not None:
        metadata["duration_hours"] = float(resource.duration_hours)
    if resource.unmapped_skills:
        metadata["unmapped_skills"] = join_multi(resource.unmapped_skills)
    for canonical in resource.skills:
        metadata[skill_key(canonical)] = True
    return metadata


def resource_document(resource: LearningResource) -> str:
    """Văn bản đem nhúng và trả về làm ngữ cảnh: tiêu đề, nguồn, kỹ năng, mức độ, tóm tắt."""
    skills = ", ".join((*resource.skills, *resource.unmapped_skills))
    lines = [
        resource.title,
        f"Nhà phát hành: {resource.publisher}",
        f"Kỹ năng: {skills}",
        f"Mức độ: {LEVEL_DISPLAY.get(resource.level, resource.level)}",
    ]
    if resource.summary:
        lines.append(f"Tóm tắt: {resource.summary}")
    return "\n".join(lines)


def open_client(path: Path | None = None):
    """Mở Chroma lưu trên đĩa (mặc định config.CHROMA_DIR), tắt telemetry."""
    import chromadb
    from chromadb.config import Settings

    path = Path(path) if path is not None else config.CHROMA_DIR
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=str(path), settings=Settings(anonymized_telemetry=False)
    )


def open_collection(client=None, create: bool = False, name: str | None = None):
    """Mở collection học liệu, không gắn embedding function nào của Chroma.

    create=False (dùng khi truy xuất): chưa có collection thì báo KnowledgeBaseError thay
    vì tạo kho rỗng rồi trả "không có kết quả" khiến người dùng tưởng kho không có tài liệu.
    Collection được nạp bằng embedding model khác cấu hình hiện tại cũng báo lỗi, vì vector
    hai model không so được với nhau.
    """
    if client is None and config.KB_BACKEND == "supabase":
        return _open_supabase(create)
    if config.KB_BACKEND not in config.KB_BACKENDS:
        raise KnowledgeBaseError(
            f"KB_BACKEND không hợp lệ: '{config.KB_BACKEND}'; chỉ nhận {list(config.KB_BACKENDS)}."
        )
    client = client if client is not None else open_client()
    name = name or config.CHROMA_COLLECTION
    if create:
        collection = client.get_or_create_collection(
            name,
            embedding_function=None,
            configuration={"hnsw": {"space": DISTANCE_SPACE}},
            metadata={"embedding_model": config.EMBEDDING_MODEL},
        )
    else:
        try:
            collection = client.get_collection(name, embedding_function=None)
        except Exception as exc:  # chromadb báo NotFoundError/ValueError tùy phiên bản
            raise KnowledgeBaseError(
                f"Chưa có kho học liệu '{name}'; chạy python scripts/ingest_learning.py để nạp."
            ) from exc
    stored_model = (collection.metadata or {}).get("embedding_model")
    if stored_model and stored_model != config.EMBEDDING_MODEL:
        raise KnowledgeBaseError(
            f"Kho '{name}' được nạp bằng {stored_model}, khác cấu hình hiện tại "
            f"{config.EMBEDDING_MODEL}; xóa {config.CHROMA_DIR} rồi nạp lại."
        )
    return collection


def _open_supabase(write: bool):
    """Kho trên Supabase (ADR 0005); lỗi cấu hình, mạng hay khác embedding model → KnowledgeBaseError."""
    from career_rag.rag.supabase_store import SupabaseKBError, open_supabase_collection

    try:
        collection = open_supabase_collection(write=write)
        others = collection.other_models(config.EMBEDDING_MODEL)
    except SupabaseKBError as exc:
        raise KnowledgeBaseError(str(exc)) from exc
    if others:
        raise KnowledgeBaseError(
            f"Kho Supabase có tài liệu nhúng bằng {others}, khác cấu hình hiện tại "
            f"{config.EMBEDDING_MODEL}; xóa các dòng đó rồi nạp lại."
        )
    return collection


def ingest_resources(
    resources: Sequence[LearningResource], collection=None, prune: bool = True
) -> IngestReport:
    """Nạp (upsert) học liệu vào kho; chạy lại với cùng dữ liệu không nhân đôi tài liệu.

    prune=True: với mỗi vị trí có trong `resources`, xóa tài liệu cũ của vị trí đó không
    còn trong danh sách mới (học liệu đã bị bỏ khỏi CSV). Vị trí không có trong `resources`
    thì không đụng tới.
    """
    collection = collection if collection is not None else open_collection(create=True)
    ids = [resource_id(resource) for resource in resources]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        raise ValueError(f"Học liệu trùng (cùng vị trí và url): {duplicates}")

    report = IngestReport(positions=sorted({resource.position for resource in resources}))
    if resources:
        documents = [resource_document(resource) for resource in resources]
        embeddings = llm.embed_texts(documents)
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=[resource_metadata(resource) for resource in resources],
        )
        report.upserted = len(ids)

    if prune:
        keep = set(ids)
        for position in report.positions:
            existing = collection.get(where={"position": position}, include=[])["ids"]
            stale = [item for item in existing if item not in keep]
            if stale:
                collection.delete(ids=stale)
                report.removed.extend(stale)
    return report
