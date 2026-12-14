# KLTN — Ứng dụng AI tạo sinh kết hợp RAG trong hỗ trợ ứng tuyển và phát triển nghề nghiệp cá nhân

Khóa luận tốt nghiệp đại học, 12 tuần, một người thực hiện.
Sinh viên: Nguyễn Ngọc Mạnh. Giáo viên hướng dẫn: Ths. Nguyễn Thị Hiền.

## Phạm vi

LÀM: đọc CV dạng PDF; tách yêu cầu từ mô tả công việc; chuẩn hóa và so khớp kỹ năng,
chỉ ra khoảng cách; gợi ý hướng phát triển nghề nghiệp kèm lộ trình học có dẫn nguồn;
gợi ý chỉnh sửa CV; phỏng vấn mô phỏng bằng văn bản; đánh giá định lượng.

KHÔNG LÀM: huấn luyện hay tinh chỉnh mô hình ngôn ngữ; crawl tự động trang tuyển dụng;
CV dạng ảnh hoặc scan; xếp hạng ứng viên hay ra quyết định tuyển dụng; ứng dụng di động;
hệ thống đa người dùng có phân quyền; chấm phỏng vấn bằng giọng nói hoặc video;
kiến trúc đa tác tử trong sản phẩm.

Subagent là công cụ để xây dự án, không phải một phần của sản phẩm.
Không viết "hệ thống đa tác tử" vào báo cáo.

## Stack

Python 3.11, Streamlit, LangChain, ChromaDB, PyMuPDF.
Kho học liệu khi deploy đặt trên Supabase (Postgres + pgvector), chọn bằng KB_BACKEND (ADR 0005);
Supabase chỉ chứa học liệu công khai, không bao giờ chứa CV hay dữ liệu người dùng.
Mô hình ngôn ngữ gọi qua API; đổi nhà cung cấp bằng biến LLM_PROVIDER trong .env
(google hoặc openai). Gói chính là career_rag/ với bốn nhóm:
extraction, matching, rag, generation.

## Ràng buộc không được phá

- Mọi gợi ý, học liệu và lộ trình phải kèm tên và link nguồn.
- Không bịa kinh nghiệm hay kỹ năng mà người dùng chưa xác nhận.
- Sản phẩm deploy lên Streamlit Community Cloud, trần RAM khoảng 2,7GB.
  Tránh thư viện nặng; cân nhắc kỹ trước khi thêm bất cứ thứ gì kéo theo PyTorch.
- Không commit .env. Không commit CV thật trong data/raw/cv/.
- Tên biến và hàm bằng tiếng Anh; chú thích và chuỗi hiển thị bằng tiếng Việt.

## Quy ước thư mục

- data/raw/ là dữ liệu gốc, không bao giờ sửa.
- data/processed/ là dữ liệu đã xử lý, sinh lại được từ raw.
- data/gold/ là bộ nhãn vàng do người gán thủ công.
- evaluation/results/ là nơi ghi kết quả đo, không ghi đè.
- docs/ là bản thảo báo cáo. docs/adr/ ghi các quyết định kỹ thuật.
