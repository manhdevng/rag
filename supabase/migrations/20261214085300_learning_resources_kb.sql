-- Kho học liệu cho RAG (ADR 0005). Chạy trong SQL Editor của project Supabase "KLTN_NNM" (tổ chức KLTN).
-- Chỉ chứa học liệu công khai; không có CV hay dữ liệu người dùng.
create extension if not exists vector with schema extensions;

create table public.learning_resources (
  id text primary key,                         -- "<position>:<16 ký tự sha1(url)>", như store.resource_id
  position text not null,
  skills text[] not null default '{}',         -- canonical của danh mục, để lọc "dạy ít nhất một kỹ năng"
  level text,
  language text,
  url text not null,
  document text not null,                      -- văn bản đã nhúng, trả về làm ngữ cảnh
  metadata jsonb not null,                     -- siêu dữ liệu giống bản Chroma (store.resource_metadata)
  embedding extensions.vector(3072) not null,  -- models/gemini-embedding-001
  embedding_model text not null,
  updated_at timestamptz not null default now()
);

create index learning_resources_position_idx on public.learning_resources (position);
create index learning_resources_skills_idx on public.learning_resources using gin (skills);

-- App chỉ đọc bằng khóa công khai; ghi chỉ bằng khóa secret (script nạp kho trên máy sinh viên).
alter table public.learning_resources enable row level security;
create policy "Đọc học liệu công khai" on public.learning_resources
  for select to anon, authenticated using (true);
revoke insert, update, delete, truncate on public.learning_resources from anon, authenticated;

-- Tìm theo khoảng cách cosine, lọc trước khi lấy top-k (giống where của Chroma).
-- Không có chỉ mục HNSW: pgvector chỉ đánh chỉ mục vector tới 2000 chiều, còn kho ~150 dòng
-- thì quét tuần tự vẫn nhanh và cho kết quả chính xác (không xấp xỉ).
create or replace function public.match_learning_resources(
  query_embedding extensions.vector(3072),
  match_count int,
  filter_positions text[] default null,
  filter_levels text[] default null,
  filter_languages text[] default null,
  filter_skills text[] default null
)
returns table (id text, document text, metadata jsonb, distance double precision)
language sql
stable
security invoker
set search_path = ''
as $$
  select r.id, r.document, r.metadata,
         (r.embedding operator(extensions.<=>) query_embedding)::double precision as distance
  from public.learning_resources r
  where (filter_positions is null or r.position = any (filter_positions))
    and (filter_levels is null or r.level = any (filter_levels))
    and (filter_languages is null or r.language = any (filter_languages))
    and (filter_skills is null or r.skills && filter_skills)
  order by r.embedding operator(extensions.<=>) query_embedding
  limit greatest(match_count, 0);
$$;

revoke execute on function public.match_learning_resources from public;
grant execute on function public.match_learning_resources to anon, authenticated, service_role;
