"""Kho học liệu trên Supabase (Postgres + pgvector), thay cho Chroma khi KB_BACKEND=supabase.

Lý do và đánh đổi: docs/adr/0005-kho-hoc-lieu-supabase.md. Bảng `learning_resources` và hàm
`match_learning_resources` tạo bằng supabase/migrations/. Kho chỉ chứa học liệu công khai,
không bao giờ chứa CV, JD hay câu trả lời của người dùng.

SupabaseCollection bắt chước đúng phần giao diện collection Chroma mà store.py, retriever.py
và errors.py đang gọi (count, query, upsert, get, delete, metadata), nên phần còn lại của
career_rag không cần biết kho nằm ở đâu. Bộ lọc `where` dạng Chroma (do retriever.build_where
dựng) được dịch sang tham số của hàm SQL; dạng nào không dịch được thì báo lỗi thay vì bỏ lọc.

Gọi PostgREST bằng httpx (đã có trong requirements), không thêm thư viện supabase-py.
App đọc bằng khóa publishable (SUPABASE_KEY); RLS chỉ cho đọc. Ghi chỉ bằng khóa secret
(SUPABASE_SECRET_KEY) khi chạy scripts/ingest_learning.py trên máy sinh viên.
"""
from __future__ import annotations

import json
import time
from collections.abc import Sequence
from typing import Any

import httpx

from career_rag import config
from career_rag.rag.store import KnowledgeBaseError

SKILL_KEY_PREFIX = "skill:"
# Mỗi lần upsert gửi tối đa ngần này dòng: một vector 3072 chiều ~60KB JSON; lô lớn hơn bị
# WriteTimeout khi đường truyền tới máy chủ (Mumbai) chậm.
UPSERT_BATCH = 5
REQUEST_TIMEOUT = 60.0
FILTER_FIELDS = ("position", "level", "language")
# count() được retriever gọi trước MỖI lần tìm; kho chỉ đổi khi chạy script nạp, nên nhớ số đếm
# trong ngần này giây để mỗi lần truy xuất bớt một lượt gọi mạng.
COUNT_TTL_SECONDS = 300.0


def compact_vector(vector: Sequence[float]) -> list[float]:
    """Vector làm tròn về 9 chữ số có nghĩa: đủ để float32 (kiểu pgvector lưu) khôi phục đúng
    từng bit, nên kết quả tìm không đổi, mà JSON gửi đi ngắn hơn khoảng 1/3."""
    return [float(f"{value:.9g}") for value in vector]


class SupabaseKBError(KnowledgeBaseError):
    """Lỗi gọi kho Supabase (thiếu cấu hình, sai khóa, mạng, bảng chưa tạo).

    Là KnowledgeBaseError, nên app hiện thông báo chung "kho chưa sẵn sàng", không lộ URL hay khóa.
    """


def _quote(value: str) -> str:
    """Giá trị trong bộ lọc in.(...) của PostgREST; id có ':' nên luôn đặt trong ngoặc kép."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _values(clause: Any) -> list[str]:
    if isinstance(clause, dict) and set(clause) == {"$in"}:
        return [str(item) for item in clause["$in"]]
    if isinstance(clause, (str, int, float)):
        return [str(clause)]
    raise SupabaseKBError(f"Bộ lọc không hỗ trợ: {clause!r}")


def where_to_filters(where: dict[str, Any] | None) -> dict[str, list[str] | None]:
    """Dịch `where` dạng Chroma sang tham số filter_* của match_learning_resources.

    Chỉ nhận đúng các dạng retriever.build_where và store.ingest_resources sinh ra:
    trường position/level/language (giá trị hoặc $in), khóa skill:<canonical>=True,
    $or của các khóa skill, và $and ghép các mệnh đề trên.
    """
    filters: dict[str, list[str] | None] = {f"filter_{name}s": None for name in FILTER_FIELDS}
    filters["filter_skills"] = None
    if not where:
        return filters

    clauses = where["$and"] if set(where) == {"$and"} else [where]
    for clause in clauses:
        if set(clause) == {"$or"}:
            skills = [_skill_of(item) for item in clause["$or"]]
            filters["filter_skills"] = (filters["filter_skills"] or []) + skills
            continue
        if len(clause) != 1:
            raise SupabaseKBError(f"Bộ lọc không hỗ trợ: {clause!r}")
        (key, value), = clause.items()
        if key.startswith(SKILL_KEY_PREFIX):
            filters["filter_skills"] = (filters["filter_skills"] or []) + [_skill_of(clause)]
        elif key in FILTER_FIELDS:
            filters[f"filter_{key}s"] = _values(value)
        else:
            raise SupabaseKBError(f"Bộ lọc không hỗ trợ trường '{key}'")
    return filters


def _skill_of(clause: dict[str, Any]) -> str:
    if len(clause) == 1:
        (key, value), = clause.items()
        if key.startswith(SKILL_KEY_PREFIX) and value is True:
            return key[len(SKILL_KEY_PREFIX):]
    raise SupabaseKBError(f"Bộ lọc kỹ năng không hỗ trợ: {clause!r}")


class SupabaseCollection:
    """Phần giao diện collection Chroma mà career_rag dùng, chạy trên bảng Supabase."""

    def __init__(self, url: str, key: str, table: str | None = None,
                 http: httpx.Client | None = None) -> None:
        if not url or not key:
            raise SupabaseKBError("Thiếu SUPABASE_URL hoặc khóa Supabase trong cấu hình.")
        self.table = table or config.SUPABASE_TABLE
        self._http = http or httpx.Client(timeout=REQUEST_TIMEOUT)
        self._base = url.rstrip("/") + "/rest/v1"
        self._headers = {"apikey": key, "Content-Type": "application/json"}
        # Khóa publishable/secret dạng mới không phải JWT: chỉ gửi apikey. Khóa legacy (JWT)
        # cần thêm Authorization.
        if key.count(".") == 2:
            self._headers["Authorization"] = f"Bearer {key}"
        self._count_cache: tuple[float, int] | None = None

    # --- gọi HTTP ---------------------------------------------------------------------------
    def _request(self, method: str, path: str, *, params: Any = None, body: Any = None,
                 headers: dict[str, str] | None = None) -> httpx.Response:
        try:
            response = self._http.request(
                method, f"{self._base}/{path}", params=params,
                content=None if body is None else json.dumps(body),
                headers={**self._headers, **(headers or {})},
            )
        except httpx.HTTPError as exc:
            raise SupabaseKBError(f"Không kết nối được kho Supabase ({type(exc).__name__}).") from exc
        if response.status_code >= 400:
            raise SupabaseKBError(_describe_error(response))
        return response

    # --- đọc ---------------------------------------------------------------------------------
    @property
    def metadata(self) -> dict[str, str]:
        """Embedding model của kho (lấy từ một dòng bất kỳ); kho rỗng thì {}."""
        rows = self._request("GET", self.table,
                             params={"select": "embedding_model", "limit": "1"}).json()
        return {"embedding_model": rows[0]["embedding_model"]} if rows else {}

    def other_models(self, model: str) -> list[str]:
        """Các embedding model khác `model` đang có trong kho (để báo kho nạp lẫn model)."""
        rows = self._request("GET", self.table, params={
            "select": "embedding_model", "embedding_model": f"neq.{model}", "limit": "1",
        }).json()
        return sorted({row["embedding_model"] for row in rows})

    def count(self) -> int:
        """Số tài liệu trong kho; nhớ COUNT_TTL_SECONDS giây, ghi/xóa qua collection này thì tính lại."""
        now = time.monotonic()
        if self._count_cache is not None and now - self._count_cache[0] < COUNT_TTL_SECONDS:
            return self._count_cache[1]
        response = self._request("HEAD", self.table, params={"select": "id"},
                                 headers={"Prefer": "count=exact", "Range": "0-0"})
        total = response.headers.get("content-range", "*/0").rsplit("/", 1)[-1]
        count = int(total) if total.isdigit() else 0
        self._count_cache = (now, count)
        return count

    def query(self, query_embeddings: Sequence[Sequence[float]], n_results: int,
              where: dict[str, Any] | None = None, include: Sequence[str] = ()) -> dict[str, Any]:
        """Tìm n_results tài liệu gần nhất (cosine) thỏa bộ lọc; trả về đúng dạng của Chroma."""
        result: dict[str, list[list[Any]]] = {
            "ids": [], "metadatas": [], "documents": [], "distances": [],
        }
        filters = where_to_filters(where)
        for vector in query_embeddings:
            rows = self._request("POST", f"rpc/{config.SUPABASE_MATCH_FUNCTION}", body={
                "query_embedding": compact_vector(vector), "match_count": int(n_results), **filters,
            }).json()
            result["ids"].append([row["id"] for row in rows])
            result["metadatas"].append([row["metadata"] for row in rows])
            result["documents"].append([row["document"] for row in rows])
            result["distances"].append([float(row["distance"]) for row in rows])
        return result

    def get(self, where: dict[str, Any] | None = None, include: Sequence[str] = ()) -> dict[str, Any]:
        """Id các tài liệu thỏa bộ lọc trường (position/level/language); store.py dùng để dọn kho."""
        params: dict[str, str] = {"select": "id"}
        for name, values in where_to_filters(where).items():
            if values is None:
                continue
            if name == "filter_skills":
                params["skills"] = "ov.{" + ",".join(_quote(item) for item in values) + "}"
            else:
                params[name[len("filter_"):-1]] = "in.(" + ",".join(_quote(v) for v in values) + ")"
        rows = self._request("GET", self.table, params=params).json()
        return {"ids": [row["id"] for row in rows]}

    # --- ghi (cần khóa secret) -------------------------------------------------------------
    def upsert(self, ids: Sequence[str], embeddings: Sequence[Sequence[float]],
               documents: Sequence[str], metadatas: Sequence[dict[str, Any]]) -> None:
        self._count_cache = None
        rows = [
            {
                "id": item,
                "position": meta["position"],
                "skills": [key[len(SKILL_KEY_PREFIX):] for key in meta if key.startswith(SKILL_KEY_PREFIX)],
                "level": meta.get("level"),
                "language": meta.get("language"),
                "url": meta["url"],
                "document": document,
                "metadata": meta,
                "embedding": compact_vector(vector),
                "embedding_model": config.EMBEDDING_MODEL,
            }
            for item, vector, document, meta in zip(ids, embeddings, documents, metadatas)
        ]
        for start in range(0, len(rows), UPSERT_BATCH):
            self._request(
                "POST", self.table, params={"on_conflict": "id"},
                body=rows[start:start + UPSERT_BATCH],
                headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
            )

    def delete(self, ids: Sequence[str]) -> None:
        self._count_cache = None
        for start in range(0, len(ids), 100):
            chunk = ids[start:start + 100]
            self._request("DELETE", self.table,
                          params={"id": "in.(" + ",".join(_quote(i) for i in chunk) + ")"})


def _describe_error(response: httpx.Response) -> str:
    """Thông báo lỗi PostgREST ngắn gọn; không chép khóa hay toàn bộ phản hồi."""
    try:
        payload = response.json()
        detail = payload.get("message") or payload.get("hint") or ""
    except ValueError:
        detail = ""
    if response.status_code in (401, 403):
        return (f"Supabase từ chối ({response.status_code}): khóa không đúng hoặc không có quyền "
                f"ghi. Nạp kho cần SUPABASE_SECRET_KEY. {detail}").strip()
    if response.status_code == 404:
        return f"Chưa có bảng hoặc hàm của kho học liệu trên Supabase (404). {detail}".strip()
    return f"Supabase báo lỗi {response.status_code}. {detail}".strip()


def open_supabase_collection(write: bool = False, http: httpx.Client | None = None) -> SupabaseCollection:
    """Mở kho Supabase theo cấu hình. write=True dùng khóa secret (chỉ script nạp kho)."""
    key = config.SUPABASE_SECRET_KEY if write else (config.SUPABASE_KEY or config.SUPABASE_SECRET_KEY)
    if write and not key:
        raise SupabaseKBError("Nạp kho lên Supabase cần SUPABASE_SECRET_KEY trong .env.")
    return SupabaseCollection(config.SUPABASE_URL, key, http=http)
