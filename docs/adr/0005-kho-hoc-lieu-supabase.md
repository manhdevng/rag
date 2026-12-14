# ADR 0005. Kho học liệu trên Supabase (Postgres + pgvector)

- Trạng thái: Đã quyết định (sinh viên chốt 14/12/2026); cần báo GVHD Ths. Nguyễn Thị Hiền
- Ngày: 14/12/2026
- Liên quan: ADR 0001 mục 3.4 (kho học liệu), ADR 0004 (không có tài khoản); CLAUDE.md (stack, trần RAM)

## 1. Bối cảnh

Kho học liệu cho RAG nằm trong ChromaDB lưu ở `data/kb/chroma/` (khoảng 150 tài liệu, 8,8MB).
Thư mục này nằm trong `.gitignore`, nên bản deploy trên Streamlit Community Cloud không có kho:
mọi chức năng bật RAG sẽ báo "kho chưa nạp". Ổ đĩa của Streamlit Cloud cũng bị xóa mỗi lần app
khởi động lại, nên không thể nạp một lần rồi giữ.

## 2. Quyết định

- Đưa **chỉ kho học liệu** lên Supabase: bảng `public.learning_resources` có cột `vector(3072)`
  (pgvector) và hàm `match_learning_resources` tìm theo khoảng cách cosine, lọc theo vị trí,
  mức độ, ngôn ngữ, kỹ năng **trước** khi lấy top-k (giống `where` của Chroma). Migration:
  `supabase/migrations/20261214085300_learning_resources_kb.sql`.
- Chọn nơi đặt kho bằng biến `KB_BACKEND` (`chroma` hoặc `supabase`). Code còn lại không đổi:
  `career_rag/rag/supabase_store.py` cung cấp đúng các phương thức collection mà `store.py`,
  `retriever.py`, `errors.py` đang gọi. Chroma vẫn giữ để chạy trên máy và cho test.
- Gọi REST API (PostgREST) của Supabase bằng `httpx` có sẵn; không thêm thư viện `supabase-py`.
- Phân quyền bằng Row Level Security:
  - App dùng khóa publishable (`SUPABASE_KEY`), chỉ **đọc** được.
  - Chỉ `scripts/ingest_learning.py --backend supabase` trên máy sinh viên dùng khóa secret
    (`SUPABASE_SECRET_KEY`) để ghi. Khóa secret không bao giờ đặt trong Secrets của Streamlit Cloud.
- Embedding vẫn tính bằng `models/gemini-embedding-001` qua `career_rag.llm` (có cache); mỗi dòng
  lưu tên model, app báo lỗi nếu kho lẫn model khác cấu hình.

## 3. Không làm

- Không lưu CV, JD, câu trả lời phỏng vấn hay lịch sử trò chuyện lên Supabase. CV vẫn chỉ dùng
  trong phiên (ADR 0004). Không có tài khoản người dùng, không có Supabase Auth.
- Không đánh chỉ mục HNSW/IVFFlat: pgvector chỉ đánh chỉ mục vector tới 2000 chiều, và với
  khoảng 150 dòng thì quét tuần tự vẫn nhanh và cho kết quả chính xác.

## 4. Hệ quả

- Bản deploy có kho học liệu ổn định, không tốn lượt gọi embedding khi khởi động, không thêm file
  nhị phân vào repo, không tăng RAM của app (không cần mở Chroma trên Cloud).
- Mỗi lần truy xuất thêm một lượt gọi mạng tới Supabase (project "KLTN_NNM" ở Mumbai, `ap-south-1`).
  Đo ngày 14/12/2026 (máy sinh viên, 8 kỹ năng, k=3): ban đầu khoảng 43 giây. Sau ba sửa đổi còn
  khoảng 3 giây, kết quả không đổi: (1) `retrieve` dừng khi kho trả ít dòng hơn số đã xin, thay vì
  nhân đôi tới hết kho (tới 7 lượt gọi cho kỹ năng không có học liệu); (2) lộ trình và phỏng vấn
  truy xuất các kỹ năng song song (`retriever.map_parallel`, tối đa 6 luồng); (3) nhớ số đếm kho
  5 phút và gửi vector làm tròn 9 chữ số có nghĩa (không mất gì so với float32 mà pgvector lưu).
- Gói miễn phí của Supabase tạm dừng project sau một thời gian không dùng; trước buổi bảo vệ
  phải mở lại project và chạy thử.
- Khi đo (tuần 11) phải ghi rõ đã đo trên kho nào. Cả hai kho cùng dữ liệu và cùng vector, cùng
  khoảng cách cosine, nên Hit@5 và MRR phải trùng nhau; nếu lệch thì là lỗi cần tìm.
- Báo cáo (chương 2) cần cập nhật phần kiến trúc: kho vector là Supabase/pgvector khi deploy,
  ChromaDB khi chạy trên máy.
