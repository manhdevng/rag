# ADR 0002. Lấy JD từ link tin tuyển dụng và vị trí không cố định

- Trạng thái: Đã quyết định (sinh viên chốt 13/12/2026); cần báo GVHD Ths. Nguyễn Thị Hiền
- Ngày: 13/12/2026
- Liên quan: ADR 0001 mục 1 (không crawl tự động), mục 6 (vị trí được đánh giá và vị trí demo)

## 1. Bối cảnh

Bản demo trước đây bắt người dùng chọn một trong ba mã vị trí của ADR 0001 (`backend`,
`data_analyst`, `digital_mkt`) và tự dán văn bản JD. Như vậy chặt hơn yêu cầu: ADR 0001 mục 6
cho phép vị trí trong demo "có thể thêm tùy ý", chỉ phần đánh giá định lượng mới giới hạn ở ba
vị trí. Người dùng cũng muốn dán thẳng link tin tuyển dụng thay vì sao chép thủ công.

## 2. Quyết định

### 2.1. Lấy JD từ một link do người dùng dán (`career_rag/extraction/jd_fetch.py`)

- Chỉ tải **đúng trang người dùng dán, một lần, khi người dùng bấm nút**; không theo link khác
  trên trang, không tải nhiều trang, không chạy theo lịch. Đây không phải crawl tự động trang
  tuyển dụng (vẫn nằm ngoài phạm vi theo ADR 0001 mục 1). Bộ dữ liệu đánh giá ở `data/raw/jd/`
  vẫn do sinh viên chọn thủ công từng tin; từ 14/12/2026 module này được dùng lại để tải đúng các
  link sinh viên đã chọn (ADR 0001 mục 3.1, sửa đổi 14/12/2026).
- An toàn khi deploy: chỉ http/https, cổng 80/443; chặn localhost và IP private, loopback,
  link-local, multicast, reserved (kiểm tra sau khi phân giải tên miền, ở mỗi lần chuyển hướng
  và với IP thật của kết nối); tối đa 3 lần chuyển hướng; timeout 10 giây; tối đa 2MB; chỉ nhận
  HTML hoặc văn bản. User-Agent trung thực `career-rag-demo/1.0`; trang chặn (401/403/429) thì
  báo lỗi, không tìm cách vượt.
- Trích nội dung: ưu tiên JSON-LD schema.org `JobPosting` (không gọi mô hình). Không có thì bỏ
  phần thừa của trang, đánh số dòng và để mô hình **chỉ chọn khoảng dòng** thuộc JD; code ghép lại
  nguyên văn các dòng đó, nên mô hình không thể thêm nội dung. Tiêu đề và công ty mô hình trả về
  phải có nguyên văn trên trang.
- Nội dung lấy được đổ vào ô JD để người dùng xem và sửa trước khi phân tích. Mọi lỗi (trang cần
  JavaScript hoặc đăng nhập, bị chặn, quá lớn, ...) đều có thông báo tiếng Việt và mời dán văn bản.

### 2.2. Vị trí không cố định

- Ô vị trí gồm: "Tự nhận diện từ JD" (mặc định), các mã đọc từ danh mục kỹ năng, và
  "Vị trí khác…" kèm ô nhập tên. Nhận diện bằng mô hình (`position_detect.py`): chỉ nhận mã khi
  có trong danh mục và mô hình đánh dấu khớp rõ; không gọi được mô hình thì lui về luật đếm kỹ
  năng (vị trí dẫn đầu cần ít nhất 3 kỹ năng và gấp đôi vị trí thứ hai). Người dùng đổi được vị
  trí ở bước 2 rồi phân tích lại.
- Vị trí trong danh mục: đường đi và prompt giữ nguyên, kết quả đánh giá không đổi.
- Vị trí khác (chế độ chung, `custom_position=True`):
  - Kỹ năng chuẩn hóa được trên bất kỳ vị trí nào của danh mục thì dùng tên chuẩn, còn lại giữ
    tên trong JD; so khớp với CV và phân loại minh chứng vẫn chạy.
  - Lộ trình có RAG: truy xuất không lọc vị trí, chỉ cho kỹ năng có trong danh mục, và chỉ giữ
    học liệu gắn đúng kỹ năng đó. Kỹ năng không có học liệu ghi "Chưa có học liệu trong kho cho
    kỹ năng này"; không bao giờ để mô hình tự viết link (giữ ràng buộc dẫn nguồn).
  - Chưa có mốc nghề nghiệp 1–2 năm cho vị trí khác; giao diện ghi rõ.
  - Giao diện ghi: "Vị trí này chưa được đánh giá định lượng; kết quả chỉ để tham khảo."

## 3. Phương án đã cân nhắc và không chọn

- Giữ ba vị trí cố định: an toàn cho đánh giá nhưng trái với ADR 0001 mục 6 và nhu cầu demo.
- Để mô hình viết lại JD từ trang: gọn hơn nhưng có thể thêm nội dung không có trên trang.
- Dùng trình duyệt không giao diện để đọc trang cần JavaScript: kéo theo thư viện nặng, vượt trần
  RAM của Streamlit Community Cloud, và gần với việc vượt cơ chế chặn của trang tuyển dụng.
- Tìm kiếm web lấy học liệu cho vị trí khác (ADR 0001 mục 6): cần thêm API và kiểm chứng nguồn;
  để sau, chưa làm.

## 4. Hệ quả

- Số liệu Chương 3 vẫn chỉ tính trên ba vị trí của ADR 0001; báo cáo nêu rõ vị trí khác chỉ là
  demo, chưa đánh giá định lượng.
- Báo cáo cần phân biệt "tải một trang do người dùng cung cấp" với "crawl tự động".
- Còn khe hở nhỏ kiểu DNS rebinding giữa lúc kiểm tra tên miền và lúc kết nối; đã giảm bằng kiểm
  tra IP thật của kết nối, chấp nhận được cho bản demo.
- Nhãn hiển thị của ba vị trí vẫn viết cứng trong `career_rag/ui/display.py` (`POSITION_LABELS`);
  nên dời ra dữ liệu khi thêm vị trí mới.
- Khi làm `career_direction.py` (tuần 8) phải xử lý cờ `custom_position`.
