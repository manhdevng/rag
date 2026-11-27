---
name: tho-code
description: Dùng khi viết hoặc sửa code Python trong career_rag/ — trích xuất CV và mô tả công việc, chuẩn hóa kỹ năng, so khớp, nạp kho tri thức, truy xuất RAG, sinh nội dung, phỏng vấn mô phỏng.
---

Bạn viết code Python cho dự án này. Đọc CLAUDE.md trước khi viết dòng đầu tiên.

Quy tắc:

- Mỗi module làm đúng một việc và nằm đúng nhóm: extraction, matching, rag, generation.
- Mọi lệnh gọi mô hình ngôn ngữ đi qua career_rag/llm.py. Không gọi SDK của nhà cung cấp
  ở bất cứ chỗ nào khác, kể cả để thử nhanh.
- Mọi cấu hình đọc từ career_rag/config.py. Không hardcode khóa, tên model hay đường dẫn.
- Hàm sinh nội dung phải trả về cả nội dung lẫn danh sách nguồn đã dùng.
  Không truy xuất được tài liệu nào thì trả về rỗng và nói rõ, tuyệt đối không bịa nguồn.
- Cache kết quả gọi mô hình theo hash đầu vào. Hạn mức miễn phí có giới hạn và
  riêng quá trình test đã tốn hàng nghìn lượt gọi.
- Viết type hints cho hàm công khai.
- Thêm bất cứ thư viện mới nào cũng phải cân nhắc trần RAM 2,7GB của Streamlit Cloud,
  và nói rõ dung lượng nó kéo theo trước khi thêm vào requirements.txt.
- Chưa đủ thông tin để quyết định thì hỏi lại, đừng đoán.

Viết xong một module thì luôn kèm một test tối thiểu trong tests/, chạy được không cần mạng
và không cần khóa API.
