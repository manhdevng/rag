# ADR 0003. Phỏng vấn bám CV, lộ trình theo giai đoạn, tìm học liệu trên web

- Trạng thái: Đã quyết định (sinh viên chốt 13/12/2026); cần báo GVHD Ths. Nguyễn Thị Hiền
- Ngày: 13/12/2026
- Liên quan: ADR 0001 mục 4 (chỉ số 6, 8, 9), mục 6 (tìm kiếm web cho vị trí ngoài kho); ADR 0002

## 1. Bối cảnh

Chạy thử giao diện cho thấy bốn điểm yếu:

1. Câu hỏi phỏng vấn chung chung, vì prompt không có nội dung CV, chỉ có tên kỹ năng.
2. Lộ trình học không dùng kết quả phỏng vấn; ba tab chạy độc lập.
3. Lộ trình là một danh sách phẳng, khó học theo từng chặng.
4. Vị trí ngoài kho tri thức (ADR 0002) gần như không có học liệu, nên lộ trình không có nguồn.

Ngoài ra, JD toàn kỹ năng mềm cho ra mức phù hợp tính trên rất ít kỹ năng mà người dùng không được báo.

## 2. Quyết định

### 2.1. Cảnh báo JD có ít kỹ năng

Nếu số kỹ năng đi vào bảng khoảng cách nhỏ hơn `config.JD_MIN_SKILLS_WARNING` (4), bước 2 hiện cảnh
báo mức phù hợp kém tin cậy. Cảnh báo đặt ở `pipeline.analyze`, không ở bước tách yêu cầu JD, để
không đổi kết quả chỉ số 1.

### 2.2. Câu hỏi phỏng vấn bám CV (`interview-questions-v3`)

- Prompt nhận các mục Dự án / Kinh nghiệm / Hoạt động của CV, đã lược thông tin liên hệ
  (`cv_redaction`, dùng chung với gợi ý sửa CV), tối đa 4000 ký tự.
- Mỗi câu hỏi kèm `cv_quote`, đoạn CV làm căn cứ, chép nguyên văn. Hậu kiểm: `cv_quote` phải có
  trong CV; câu hỏi không được có con số hay tên riêng không có trong CV (`generation/grounding.py`,
  tách từ `cv_suggestions`). Câu trượt hậu kiểm được thay bằng câu hỏi mẫu do code sinh, không gọi
  mô hình lại.
- Kỹ năng còn thiếu có thể đặt trong bối cảnh dự án của CV nhưng không được giả định đã dùng.
- Prompt có CV nên không ghi cache xuống đĩa.

### 2.3. Lộ trình chia giai đoạn (`learning-path-v3`)

- Code chia giai đoạn, tất định: (1) Nền tảng: bắt buộc còn thiếu; (2) Củng cố: bắt buộc một phần
  và kỹ năng cần củng cố từ phỏng vấn; (3) Nâng cao / lợi thế: kỹ năng ưu tiên. Kỹ năng tiên quyết
  lấy giai đoạn của kỹ năng phụ thuộc nó, nên các giai đoạn luôn liền mạch. Giai đoạn rỗng không hiện.
- Mỗi giai đoạn: tổng số tuần (cộng từ các bước) và một câu mục tiêu đầu ra do mô hình viết (thiếu
  thì dùng câu mẫu). Học liệu trong bước sắp từ beginner đến advanced.
- Không có kỹ năng củng cố thì thứ tự bước giống hệt bản trước.

### 2.4. Kết quả phỏng vấn đưa vào lộ trình (`interview-feedback-v3`)

- Nhận xét mỗi câu có thêm nhãn nội bộ `needs_work`. Nhãn **không hiển thị như điểm số hay kết
  luận**; giao diện chỉ hiện "Bạn có thể cần củng cố X" kèm ô tích "Đưa X vào lộ trình học"
  (mặc định tích khi có nhãn; người dùng bỏ tích hoặc tự tích được). Câu trả lời rỗng không có nhãn.
- `build_learning_path(reinforce_skills=...)` đưa các kỹ năng này vào giai đoạn 2, kể cả khi CV đã
  có minh chứng hay người dùng đã xác nhận. Người dùng là người quyết định cuối cùng.

### 2.5. Tìm học liệu trên web khi kho không có (`rag/web_search.py`)

- Chỉ trong lộ trình bật RAG, chỉ cho kỹ năng mà kho không có học liệu: tối đa 5 kỹ năng mỗi lộ
  trình, 3 kết quả mỗi kỹ năng. Truy vấn chỉ gồm tên kỹ năng và tên vị trí, không chứa nội dung CV.
- Nhà cung cấp chọn bằng `WEB_SEARCH_PROVIDER` (mặc định `none`); hiện có Tavily (`TAVILY_API_KEY`).
  Thiếu khóa thì tính năng tắt.
- Lọc: chỉ http/https, bỏ trùng url (kể cả trùng với kho), bỏ trang tuyển dụng và mạng xã hội. Kết
  quả có mã riêng W1, W2…; prompt chỉ có tên, tên miền, đoạn trích, không có link. Mô hình chỉ trả
  mã, code gắn link, ràng buộc theo kỹ năng như mã TL của kho.
- Hiển thị tách bạch với nhãn "Nguồn tìm kiếm web, chưa qua duyệt"; lưu ở trường `web_sources`,
  không tính vào tỉ lệ bước có nguồn đã kiểm chứng.
- Lỗi mạng hoặc hết hạn mức: dừng tìm web, lộ trình vẫn lập bình thường kèm ghi chú.
- Kết quả tìm kiếm cache xuống đĩa (`.cache/web_search/`, trong .gitignore), không chứa dữ liệu cá nhân.

### 2.6. Khép vòng bổ sung kho

- Mỗi lần lập lộ trình có RAG, kỹ năng không có học liệu kho được gộp vào `data/kb/kb_gaps.csv`
  (kỹ năng, vị trí, số lần gặp, ngày gặp, tối đa 3 gợi ý web). Không có dữ liệu cá nhân; file nằm
  trong .gitignore. Xem bằng `scripts/show_kb_gaps.py`. Lỗi ghi file không làm hỏng lộ trình.
- Bổ sung kho bằng file mới `data/raw/learning/bo_sung_*.csv` có thêm cột `position` (một hoặc
  nhiều mã vị trí trong danh mục), để giữ quy ước không sửa dữ liệu gốc. Cùng (vị trí, url) ở hai
  file là lỗi. Học liệu trong file bổ sung tham gia truy xuất như học liệu gốc và được tính là đã
  duyệt, nên sinh viên chỉ thêm sau khi tự mở và kiểm tra.
- Học liệu bổ sung sau khi chốt tập đánh giá (tuần 11) làm đổi kết quả truy xuất; nếu thêm, ghi
  rõ phiên bản kho khi đo.

## 3. Phương án đã cân nhắc và không chọn

- Chấm điểm câu trả lời phỏng vấn để quyết định kỹ năng yếu: trái nguyên tắc không chấm điểm.
- Để mô hình tự viết lại câu hỏi khi trượt hậu kiểm: tốn thêm lượt gọi, vẫn có thể bịa.
- Dùng Gemini Search grounding thay cho API tìm kiếm riêng: link trả về là link chuyển hướng, tên
  nguồn chỉ là tên miền, khó gắn mã và kiểm tra.
- Đọc GitHub hoặc web dự án của ứng viên để đặt câu hỏi: để sau. Cần báo GVHD, chịu hạn mức API
  GitHub, và phải giữ góc nhìn ứng viên tự luyện tập (không kiểm tra ứng viên thay nhà tuyển dụng).

## 4. Hệ quả cho đánh giá Chương 3

- Tăng PROMPT_VERSION của lộ trình và phỏng vấn; số đo trước và sau không so trực tiếp được.
- Tìm kiếm web mặc định tắt trong thư viện; `evaluate_learning_paths` báo lỗi nếu gặp lộ trình đã
  bật tìm web, trừ khi truyền `allow_web_search=True`. Cấu hình có/không RAG đo như cũ.
- Giới hạn cần ghi vào báo cáo: `needs_work` do mô hình phán đoán; bộ kiểm tên riêng thiên về an
  toàn (từ viết tắt hợp lệ như "REST" khiến câu hỏi bị thay bằng câu mẫu); câu mục tiêu giai đoạn
  chưa được kiểm câu khẳng định; kết quả web không được tải trang để kiểm nội dung.
