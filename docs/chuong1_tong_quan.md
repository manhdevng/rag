# Chương 1. Tổng quan vấn đề nghiên cứu

> Ghi chú cho người duyệt (xóa khi hoàn thiện):
>
> - Bản này gồm dàn ý đầy đủ của chương 1 và nội dung hoàn chỉnh của mục 1.1.
>   Các mục 1.2 đến 1.6 mới là dàn ý, chờ duyệt mục 1.1 rồi viết tiếp.
> - Số trong ngoặc vuông dùng chung danh mục tài liệu tham khảo ở mục 2.6
>   (hiện có [1] đến [7]). Tài liệu mới tìm được sẽ đánh số tiếp từ [8].
>   Khi gộp thành một danh mục chung cho cả báo cáo, cần đánh số lại toàn bộ
>   theo thứ tự xuất hiện nếu khoa yêu cầu.
> - Chỗ đánh dấu [CẦN NGUỒN] là khẳng định chưa có tài liệu trong danh mục.
>   Có nguồn thì thay bằng số tài liệu; không tìm được thì xóa câu đó.

## Dàn ý chương 1

**1.1. Lý do chọn đề tài**

- 1.1.1. Bối cảnh: người tìm việc, nhất là sinh viên mới tốt nghiệp, phải tự đối
  chiếu CV với từng mô tả công việc, tự nhận ra kỹ năng còn thiếu và tự tìm cách bù.
- 1.1.2. Khả năng và giới hạn của AI tạo sinh: mô hình ngôn ngữ lớn trích xuất được
  kỹ năng qua prompt, nhưng nội dung sinh ra khó kiểm chứng nếu không bám nguồn.
- 1.1.3. Hướng tiếp cận của đề tài: kết hợp RAG, đứng ở phía người tìm việc,
  không xếp hạng ứng viên; điều kiện thực hiện dẫn tới lựa chọn này.

**1.2. Mục tiêu nghiên cứu**

- 1.2.1. Mục tiêu tổng quát: xây dựng ứng dụng web hỗ trợ một người dùng phân tích
  CV so với mô tả công việc, chỉ ra khoảng cách kỹ năng và gợi ý lộ trình học có dẫn nguồn.
- 1.2.2. Mục tiêu cụ thể: liệt kê bảy chức năng theo danh sách LÀM (đọc CV PDF, tách yêu
  cầu JD, chuẩn hóa và so khớp kỹ năng, gợi ý hướng phát triển và lộ trình có dẫn nguồn,
  gợi ý sửa CV, phỏng vấn mô phỏng bằng văn bản) và mục tiêu đánh giá định lượng.

**1.3. Đối tượng và phạm vi nghiên cứu**

- 1.3.1. Đối tượng nghiên cứu: kỹ thuật RAG, trích xuất kỹ năng bằng mô hình ngôn ngữ
  qua prompt, chuẩn hóa kỹ năng theo khung ESCO, O*NET và roadmap.sh; dữ liệu là CV
  PDF có lớp văn bản và mô tả công việc tiếng Việt, tiếng Anh.
- 1.3.2. Phạm vi thực hiện: ba vị trí thuộc hai lĩnh vực theo ADR 0001 (Backend
  Developer Python, Data Analyst, Digital Marketing Executive, cấp Fresher/Junior);
  quy mô dữ liệu theo kế hoạch (60 JD thu thập thủ công, 9 CV persona tự soạn);
  triển khai trên Streamlit Community Cloud, trần RAM khoảng 2,7GB.
- 1.3.3. Những nội dung không thực hiện, kèm lý do ngắn cho từng mục: không huấn luyện
  hay tinh chỉnh mô hình ngôn ngữ; không crawl tự động trang tuyển dụng; không xử lý CV
  dạng ảnh hoặc scan; không xếp hạng ứng viên hay ra quyết định tuyển dụng; không làm
  ứng dụng di động; không làm hệ thống đa người dùng có phân quyền; không chấm phỏng vấn
  bằng giọng nói hoặc video.
- 1.3.4. Phân biệt vị trí được đánh giá (chỉ ba vị trí trên) với vị trí chỉ hỗ trợ trong
  bản demo (không có số liệu định lượng), theo ADR 0001 mục 6.

**1.4. Phương pháp nghiên cứu**

- 1.4.1. Nghiên cứu tài liệu: kiến trúc RAG, các hướng trích xuất kỹ năng, khung đánh
  giá hệ thống AI tạo sinh (nội dung chi tiết ở chương 2, mục này chỉ nêu cách làm).
- 1.4.2. Thu thập dữ liệu và xây dựng nhãn vàng: thu thập JD thủ công có ghi nguồn,
  URL, ngày truy cập; soạn CV persona hư cấu; tách tập phát triển và tập đánh giá;
  gán nhãn theo hướng dẫn viết trước, gán lại 20% mẫu để kiểm tra độ nhất quán.
- 1.4.3. Phát triển phần mềm theo vòng lặp hằng tuần: mỗi nhóm extraction, matching,
  rag, generation có test; khóa phiên bản code trước khi đo chính thức.
- 1.4.4. Thực nghiệm và đánh giá: chỉ số theo ADR 0001 mục 4 (Precision, Recall, F1;
  chỉ số truy xuất; RAGAS; độ đúng nguồn dẫn; tỉ lệ thông tin bịa; rubric chấm mù;
  thời gian phản hồi); so sánh cấu hình có và không RAG. Kết quả trình bày ở chương 3.

**1.5. Đóng góp dự kiến**

- Một ứng dụng web chạy được, thực hiện trọn luồng từ CV và JD tới lộ trình học có dẫn nguồn.
- Bộ dữ liệu nhỏ có nhãn vàng cho ba vị trí và danh mục kỹ năng chuẩn, tái lập được từ repo.
- Quy trình đánh giá so sánh có và không RAG trên cùng dữ liệu. Mục này chỉ nêu
  đóng góp dự kiến, không khẳng định kết quả trước khi đo.

**1.6. Bố cục báo cáo**

- Chương 1 tổng quan vấn đề nghiên cứu; chương 2 cơ sở lý thuyết, phân tích và thiết kế
  hệ thống; chương 3 xây dựng, thực nghiệm và đánh giá ứng dụng; phần kết luận nêu
  kết quả đạt được, hạn chế và hướng phát triển.

---

## 1.1. Lý do chọn đề tài

### 1.1.1. Bối cảnh

Sinh viên mới tốt nghiệp gặp khó khăn khi tìm được việc làm đúng ngành đào tạo
[CẦN NGUỒN]. Nhà tuyển dụng thường phản ánh khoảng cách giữa kỹ năng của ứng viên
mới ra trường và yêu cầu của vị trí tuyển dụng [CẦN NGUỒN].

Để ứng tuyển một vị trí, ứng viên phải đọc mô tả công việc, xác định yêu cầu bắt buộc
và yêu cầu ưu tiên, rồi đối chiếu với CV của mình. Việc này lặp lại cho từng tin tuyển
dụng. Nhận ra kỹ năng còn thiếu mới là bước đầu. Ứng viên còn phải biết nên học gì
trước, học ở đâu và nguồn học có đáng tin hay không.

Việc đối chiếu thủ công gặp thêm trở ngại nếu mô tả công việc không theo một cấu
trúc chung. Tin tuyển dụng tại Việt Nam thường viết xen tiếng Việt và tiếng Anh, và
cùng một kỹ năng được gọi bằng nhiều tên khác nhau [CẦN NGUỒN]. Một ứng viên ít kinh
nghiệm khó tự nhận ra hai cách gọi khác nhau là cùng một yêu cầu.

### 1.1.2. Khả năng và giới hạn của AI tạo sinh

Mô hình ngôn ngữ lớn có thể được dùng để trích xuất kỹ năng từ văn bản thông qua
prompt, không cần huấn luyện một mô hình chuyên biệt [3]. Khả năng này phù hợp khi
CV và mô tả công việc không theo một mẫu cố định.

Tuy vậy, mô hình ngôn ngữ chỉ dựa trên tham số đã học có thể sinh ra nội dung sai
hoặc không có thật [CẦN NGUỒN]. Với bài toán hỗ trợ nghề nghiệp, rủi ro này có hai
dạng cụ thể. Thứ nhất, lộ trình học có thể dẫn tới học liệu không tồn tại hoặc đã lỗi
thời. Thứ hai, gợi ý sửa CV có thể thêm kỹ năng hay kinh nghiệm mà người dùng chưa có.
Cả hai dạng đều gây hại trực tiếp cho người dùng, vì người dùng sẽ mất thời gian hoặc
đưa thông tin sai vào hồ sơ ứng tuyển.

Retrieval-Augmented Generation (RAG) truy xuất tài liệu liên quan từ một kho tri thức
bên ngoài rồi đưa vào ngữ cảnh khi sinh câu trả lời. Hướng này phù hợp khi tri thức
cần dùng thay đổi thường xuyên và khi câu trả lời cần dẫn nguồn kiểm chứng được [1].
Đề tài yêu cầu mọi gợi ý học tập phải kèm tên và link nguồn để người dùng tự kiểm
tra. Yêu cầu này trùng với trường hợp sử dụng RAG nêu ở [1]. Vì vậy, RAG được chọn
cho phần gợi ý lộ trình của đề tài.

### 1.1.3. Hướng tiếp cận của đề tài

Một số công trình gần đây đã nghiên cứu bài toán so khớp CV với mô tả công việc.
Synapse kết hợp truy xuất dày đặc nhiều giai đoạn, xếp hạng lại và RAG [2]. JobMatchAI
kết hợp đồ thị tri thức, tìm kiếm ngữ nghĩa và giải thích kết quả [4]. Đề tài này
không đặt mục tiêu so sánh hay vượt các công trình đó. Đề tài chọn đứng ở phía người
tìm việc: kết quả so khớp dùng để một người dùng tự nhìn ra khoảng cách kỹ năng của
mình so với một mô tả công việc cụ thể, rồi nhận lộ trình học có dẫn nguồn. Hệ thống
không xếp hạng ứng viên và không đưa ra quyết định tuyển dụng.

Điều kiện thực hiện cũng góp phần định hình lựa chọn kỹ thuật. Đề tài do một người
thực hiện trong 12 tuần, không huấn luyện hay tinh chỉnh mô hình, và sản phẩm triển
khai trên hạ tầng có trần RAM khoảng 2,7GB. Trong các điều kiện này, gọi mô hình ngôn
ngữ qua API kết hợp RAG là hướng khả thi. Phân tích chi tiết lựa chọn RAG thay vì
fine-tuning được trình bày ở mục 2.1.

Từ các lý do trên, đề tài "Ứng dụng AI tạo sinh kết hợp RAG trong hỗ trợ ứng tuyển và
phát triển nghề nghiệp cá nhân" được lựa chọn. Đề tài tập trung vào ba yêu cầu: chỉ ra
khoảng cách kỹ năng giữa CV và mô tả công việc, gợi ý lộ trình học có dẫn nguồn, và
không thêm vào hồ sơ thông tin mà người dùng chưa xác nhận. Mức độ đáp ứng các yêu cầu
này được đo và trình bày ở chương 3.
