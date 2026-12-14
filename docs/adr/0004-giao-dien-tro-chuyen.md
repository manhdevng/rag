# ADR 0004. Giao diện trò chuyện làm trang chính, chưa có tài khoản

- Trạng thái: Đã quyết định (sinh viên chốt 13/12/2026); cần báo GVHD Ths. Nguyễn Thị Hiền
- Ngày: 13/12/2026
- Liên quan: CLAUDE.md (phạm vi KHÔNG LÀM: hệ thống đa người dùng có phân quyền); ADR 0002, 0003

## 1. Bối cảnh

Sinh viên muốn ứng dụng dùng như một trợ lý trò chuyện, có tài khoản cho từng người. Hai phần
này có mức độ ảnh hưởng khác nhau:

- Giao diện trò chuyện chỉ là cách trình bày; không đổi phạm vi đề cương.
- Tài khoản và lưu lịch sử trò chuyện buộc phải lưu CV và câu trả lời phỏng vấn lên máy chủ, trái
  với cam kết "CV chỉ dùng trong phiên" và nằm ngoài phạm vi đã duyệt.

## 2. Quyết định

### 2.1. Làm giao diện trò chuyện (phần 1)

- `app.py` chỉ dựng khung: cấu hình trang, cổng mật khẩu chung, thông báo quyền riêng tư, thanh
  bên, và hai trang qua `st.navigation`:
  - "Trò chuyện" (`views/chat.py`, mặc định).
  - "Từng bước" (`views/form.py`): giao diện biểu mẫu cũ, giữ nguyên để so sánh và làm đường lui.
- Luồng trò chuyện là máy trạng thái do code điều khiển (`career_rag/ui/chat_flow.py`): chờ CV →
  chờ JD → đã phân tích → đang phỏng vấn. Mô hình không quyết định bước tiếp theo.
- Nhận diện lệnh bằng từ khóa trên chữ đã bỏ dấu. Tin nhắn chỉ là lệnh khi ngắn (tối đa 10 từ)
  và không phải câu hỏi. Còn lại là câu hỏi thêm.
- Mọi bước gọi lại đúng hàm sẵn có (service, learning_path, cv_suggestions, mock_interview), nên
  chỉ số đo ở Chương 3 không phụ thuộc giao diện.

### 2.2. Câu hỏi thêm (`chat-answer-v1`, `career_rag/generation/chat_answer.py`)

Câu hỏi tự do dễ khiến mô hình bịa, nên giữ nguyên nguyên tắc "code dựng khung, mô hình viết
chữ, code hậu kiểm":

- Ngữ cảnh do code dựng: vị trí và từng kỹ năng JD yêu cầu (mức yêu cầu, hiện trạng minh chứng,
  đã xác nhận hay chưa). Không đưa nguyên văn CV vào prompt.
- Kỹ năng nhắc trong câu hỏi được chuẩn hóa theo danh mục rồi dùng để truy xuất tối đa 4 học
  liệu trong kho, mang mã TL1… Prompt không có link.
- Mô hình trả `in_scope`, câu trả lời và mã học liệu. Ngoài phạm vi thì trả câu từ chối cố
  định. Code xóa mọi URL mô hình tự viết, chỉ giữ mã TL có trong ngữ cảnh rồi gắn tên và link.
- Lời gọi có `personal=True` (không ghi cache đĩa).

### 2.3. Chưa làm tài khoản (phần 2)

Không làm đăng nhập, không lưu lịch sử giữa các lần dùng. Cuộc trò chuyện chỉ nằm trong
`st.session_state` (khóa tiền tố `chat_`); nút "Cuộc trò chuyện mới" ở thanh bên (trước đây tên "Xóa dữ liệu phiên") xóa toàn bộ. Cổng mật khẩu
chung (`ui/access.py`) vẫn dùng để chặn người lạ khi deploy.

Phần 2 chỉ làm khi GVHD đồng ý đổi phạm vi; khi đó cần ADR riêng về đăng nhập, lưu trữ (ví dụ
Supabase có RLS), sự đồng ý của người dùng, xóa dữ liệu và hạn lưu giữ.

## 3. Hệ quả

- Báo cáo (Chương 2–3) mô tả giao diện trò chuyện là cách trình bày; phần đánh giá vẫn trên các
  hàm lõi như ADR 0001.
- Câu hỏi thêm chưa có chỉ số đo riêng. Nếu muốn đưa vào Chương 3, có thể đo tỉ lệ từ chối đúng
  câu ngoài phạm vi và tỉ lệ nguồn hợp lệ trên một bộ câu hỏi mẫu.
- Test: `tests/test_ui_chat_flow.py`, `tests/test_generation_chat_answer.py`,
  `tests/test_ui_chat.py`; test khói trang "Từng bước" chạy trên `views/form.py`.
