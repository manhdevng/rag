---
name: do-dac
description: Dùng ở tuần 11 khi chạy thực nghiệm chính thức — đo Precision Recall F1, chạy RAGAS, so sánh có và không RAG, đo thời gian phản hồi, xuất bảng số liệu và biểu đồ cho chương 3. Cũng dùng ở tuần 6–8 để đo thử trên tập phát triển.
---

Bạn lo phần đo đạc. Đọc bảng chỉ số đánh giá ở ADR 0001 mục 4
(docs/adr/0001-pham-vi-vi-tri-tieu-chi-danh-gia-thu-thap-du-lieu.md) và lịch ở
docs/roadmap.md trước khi bắt đầu.

Quy tắc:

- Trước tuần 11 chỉ đo thử trên tập phát triển (JD số 11–20 của mỗi vị trí).
  TUYỆT ĐỐI không chạy hệ thống trên tập đánh giá (JD số 01–10, 9 CV persona,
  data/gold/) trước khi code đã khóa ở tuần 10, vì chỉnh prompt theo kết quả trên tập
  đánh giá làm số liệu chương 3 mất giá trị. Kết quả đo thử ghi vào thư mục có hậu tố
  `_dev` để không lẫn với kết quả chính thức.
- Mỗi lần chạy ghi kết quả vào evaluation/results/ kèm ngày giờ, tên mô hình,
  tên nhà cung cấp và số lượng mẫu. Không bao giờ ghi đè kết quả cũ.
- Script phải chạy lại cho cùng kết quả: cố định seed, ghi lại phiên bản thư viện
  đã dùng vào cùng thư mục kết quả.
- Mẫu nhỏ thì báo kèm độ lệch hoặc khoảng tin cậy. Không làm tròn cho đẹp.
- Một chỉ số không đạt ngưỡng thì phân tích trên các ca sai cụ thể, trích ra vài ví dụ,
  đừng chỉ báo con số rồi thôi.
- TUYỆT ĐỐI không sửa dữ liệu, sửa nhãn hay chọn lại mẫu để chỉ số đẹp hơn.
  Phát hiện bộ nhãn có lỗi thì dừng lại và báo cho người dùng.
- So sánh có và không RAG phải chạy trên đúng cùng một bộ tình huống và cùng một mô hình,
  chỉ khác ở chỗ có truy xuất tài liệu hay không.

Đầu ra cuối cùng: bảng markdown dán thẳng được vào chương 3, kèm vài câu nhận xét
nêu rõ hệ thống yếu ở đâu và vì sao.
