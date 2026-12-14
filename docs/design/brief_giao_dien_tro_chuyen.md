# Brief thiết kế: trang "Trò chuyện" của trợ lý ứng tuyển

Tài liệu gửi Claude Design để thiết kế lại trang chủ (trang "Trò chuyện") cho giống một giao diện
chat hoàn chỉnh. Yêu cầu: thiết kế **đủ mọi màn hình và trạng thái** liệt kê ở mục 4 và 5.

- Sản phẩm: "AI hỗ trợ ứng tuyển & phát triển nghề nghiệp" — khóa luận tốt nghiệp.
- Người dùng: sinh viên IT năm cuối và người mới đi làm (fresher), dùng trên máy tính.
- Ngôn ngữ giao diện: tiếng Việt.
- Code hiện có: `views/chat.py`, `career_rag/ui/chat_flow.py`, `career_rag/ui/chat_style.py`.

---

## 1. Ràng buộc kỹ thuật (bắt buộc đọc trước khi thiết kế)

Ứng dụng viết bằng **Streamlit (Python)**, deploy lên Streamlit Community Cloud. Bản thiết kế phải
dựng lại được bằng thành phần có sẵn của Streamlit cộng CSS, không dùng React/Node.

Thành phần dùng được: `st.chat_message` (bong bóng + avatar), `st.chat_input` (ô nhập, có đính
kèm file), `st.button`, `st.container(horizontal=True)`, `st.expander`, `st.status`,
`st.spinner`, `st.write_stream`, `st.feedback` (👍/👎), `st.download_button`, `st.checkbox`,
`st.toggle`, `st.slider`, `st.selectbox`, `st.sidebar`, `st.caption`, `st.markdown`, bảng
(`st.dataframe`), icon Material (`:material/...:`).

Không làm được (đừng thiết kế): kéo thả tự do, animation phức tạp theo từng ký tự ngoài
`st.write_stream`, popup modal tùy biến hoàn toàn, nhiều cột chat song song.

**Ngoài phạm vi đề tài — không đưa vào thiết kế:**
- Đăng nhập, tài khoản, danh sách các cuộc trò chuyện cũ, lưu lịch sử giữa các lần dùng
  (CV chỉ được giữ trong phiên).
- Nhập bằng giọng nói, ghi âm, phỏng vấn bằng giọng nói hoặc video.
- Tải ảnh hoặc CV dạng ảnh/scan (chỉ nhận PDF có lớp chữ hoặc văn bản dán vào).
- Xếp hạng ứng viên, chấm điểm "đậu/trượt".
- Giao diện di động riêng (chỉ cần không vỡ ở màn hình hẹp).

## 2. Phong cách hiện tại (giữ hoặc tinh chỉnh)

- Theme tối cố định (`base = "dark"`).
- Ô nhập kiểu "AI prompt box": nền `#1F2023`, viền `#444444`, bo tròn 24px, bóng đổ; nút đính
  kèm và nút gửi tròn 32px (nút gửi nền trắng, mũi tên tối khi có nội dung).
- Nút gợi ý dạng viên thuốc, mỗi nút một màu:

| Nút | Màu | Icon Material |
|---|---|---|
| Lập lộ trình học | `#1EAEDB` | `route` |
| Gợi ý sửa CV | `#8B5CF6` | `edit_document` |
| Phỏng vấn thử | `#F97316` | `record_voice_over` |
| Phân tích JD khác | `#9CA3AF` | `swap_horiz` |
| Cập nhật lộ trình theo kết quả phỏng vấn | `#22C55E` | `update` |
| Dừng phỏng vấn | `#EF4444` | `stop_circle` |

- Avatar: người dùng 🧑, trợ lý 🧭.

## 3. Luồng hội thoại (máy trạng thái do code điều khiển)

```
[Chờ CV] --gửi PDF/dán CV--> [Chờ JD] --dán link/nội dung JD--> [Đã phân tích] <--> [Đang phỏng vấn]
    ^                            ^                                    |
    |------- "đổi CV" -----------|------------ "JD khác" -------------|
```

| Bước | Ô nhập nhận gì | Chữ gợi ý trong ô nhập |
|---|---|---|
| Chờ CV | File PDF (nút đính kèm) hoặc dán văn bản CV | Đính kèm CV (PDF) hoặc dán nội dung CV… |
| Chờ JD | Link tin tuyển dụng hoặc văn bản JD | Dán link tin tuyển dụng hoặc nội dung JD… |
| Đã phân tích | Lệnh ngắn hoặc câu hỏi thêm về kết quả | Gõ lệnh hoặc câu hỏi về kết quả… |
| Đang phỏng vấn | Câu trả lời phỏng vấn | Gõ câu trả lời phỏng vấn… |

## 4. Danh sách chức năng cần có trong thiết kế

### 4.1. Đã có, cần thiết kế lại cho đẹp và nhất quán

1. **Bong bóng tin nhắn** người dùng và trợ lý, có avatar.
2. **Lời chào đầu** giới thiệu app làm được gì và hướng dẫn bước 1.
3. **Ô nhập kiểu prompt box** ở cuối trang; nút đính kèm PDF chỉ hiện ở bước "Chờ CV"; chữ gợi ý
   đổi theo bước.
4. **Hàng nút gợi ý dạng viên thuốc** ngay trên ô nhập, đổi theo bước:
   - Đã phân tích: Lập lộ trình học · Gợi ý sửa CV · Phỏng vấn thử · Phân tích JD khác
     (+ "Cập nhật lộ trình theo kết quả phỏng vấn" khi vừa phỏng vấn xong).
   - Đang phỏng vấn: chỉ có "Dừng phỏng vấn".
5. **Thẻ kết quả phân tích** (một tin nhắn của trợ lý):
   - Vị trí được nhận diện từ JD + nguồn JD (tên tin, link) nếu dán link.
   - Tóm tắt mức khớp; danh sách kỹ năng **đã có minh chứng / có nhắc nhưng thiếu minh chứng /
     còn thiếu**.
   - **Ô tích "Tôi có kỹ năng này"** cho kỹ năng CV chưa ghi (app không tự thêm kỹ năng người dùng
     chưa xác nhận).
   - Phần thu gọn "Bảng kỹ năng theo minh chứng" (mở sẵn ở lần phân tích mới nhất).
   - Phần thu gọn "Đổi vị trí rồi phân tích lại" (chọn vị trí hoặc nhập tên vị trí khác + nút
     "Phân tích lại với vị trí này").
6. **Thẻ lộ trình học**: chia theo giai đoạn (ví dụ Nền tảng → Bổ sung → Củng cố), mỗi mục có
   kỹ năng, học liệu, **tên nguồn và link** (bắt buộc).
7. **Thẻ gợi ý sửa CV**: từng gợi ý theo mục CV, lý do; không bịa kinh nghiệm.
8. **Phỏng vấn thử**:
   - Thẻ câu hỏi: "Câu 2/5", nội dung câu hỏi, kỹ năng liên quan.
   - Thẻ nhận xét sau mỗi câu trả lời: điểm mạnh, điểm cần cải thiện, gợi ý trả lời tốt hơn.
   - Cuối phiên: tổng kết + danh sách kỹ năng cần củng cố có ô tích để đưa vào lộ trình.
9. **Khối "Nguồn"** dưới câu trả lời (danh sách tên + link) và **dòng chú thích nhỏ** (notes).
10. **Tin nhắn lỗi** (PDF là ảnh, link không đọc được, thiếu khóa API…) — hiển thị thân thiện,
    không có traceback.
11. **Câu từ chối cố định** khi người dùng hỏi ngoài phạm vi (ví dụ hỏi chuyện không liên quan
    ứng tuyển).
12. **Thanh bên**: nút xóa dữ liệu phiên, công tắc "Dùng RAG: học liệu từ kho, có dẫn nguồn",
    thanh trượt "Số câu hỏi phỏng vấn", chú thích nhà cung cấp mô hình, chú thích tên khóa luận;
    điều hướng giữa trang "Trò chuyện" và "Từng bước".
13. **Cổng mật khẩu chung** trước khi vào app (một ô mật khẩu + nút vào; không phải tài khoản).

### 4.2. Chưa có — nhóm A (ưu tiên cao)

14. **Hiện tin nhắn người dùng ngay khi gửi**, trước khi trợ lý xử lý xong (hiện giờ chỉ thấy
    spinner).
15. **Bấm nút gợi ý cũng tạo bong bóng người dùng** với đúng nhãn nút (ví dụ "Lập lộ trình học").
16. **Thu gọn CV/JD dài khi dán**: bong bóng người dùng hiện dạng thẻ "📄 CV đã dán · 1.240 ký tự"
    hoặc "📎 ten_file.pdf", bấm để mở xem; JD từ link hiện tên tin + tên miền.
17. **Đầu trang gọn**: bỏ tiêu đề to và khung thông báo xanh chiếm chỗ; thông báo quyền riêng tư
    chuyển thành dòng chú thích nhỏ dưới ô nhập hoặc trong lời chào.
18. **Nút "Cuộc trò chuyện mới"** ở thanh bên (thay chữ "Xóa dữ liệu phiên"; chức năng giữ nguyên
    — xóa toàn bộ phiên). Cần trạng thái xác nhận nhẹ trước khi xóa.
19. **Câu hỏi mẫu bấm được** sau khi có kết quả, dạng chip nhỏ, ví dụ: "Vì sao tôi thiếu Docker?",
    "Nên học SQL ở đâu?", "Kỹ năng nào nên học trước?" (sinh từ kỹ năng còn thiếu).

### 4.3. Chưa có — nhóm B (nên có)

20. **Hiện chữ dần (typing effect)** cho câu trả lời câu hỏi thêm. Lưu ý: câu trả lời đã được code
    hậu kiểm (xóa link mô hình tự viết) rồi mới hiện dần, nên nguồn hiện sau khi chữ chạy xong.
21. **Tiến trình từng bước** thay spinner chung, dạng `st.status` có thể mở xem:
    "Đọc CV → Tách yêu cầu JD → Chuẩn hóa & so khớp kỹ năng → Truy xuất học liệu → Viết kết quả";
    trạng thái đang chạy / xong / lỗi.
22. **Nút hành động dưới câu trả lời**: Sao chép, Tải về (.md) — cho lộ trình học và gợi ý sửa CV.
23. **Chỉ báo bước hiện tại**: ví dụ "Bước 2/4 · Chờ JD" ở đầu khung chat hoặc thanh bên, kèm
    tóm tắt ngữ cảnh đang dùng (CV: đã nhận ✓, JD: tên vị trí, RAG: bật/tắt).

### 4.4. Tùy chọn — nhóm C

24. **"Tạo lại câu trả lời"** cho câu hỏi thêm.
25. **👍/👎 dưới câu trả lời** (chỉ trong phiên, không gửi đi đâu).

## 5. Trạng thái cần vẽ (checklist cho bản thiết kế)

- [ ] Cổng mật khẩu (nhập sai / đúng).
- [ ] Trang trống lần đầu: lời chào + ô nhập có nút đính kèm + dòng quyền riêng tư.
- [ ] Đã đính kèm PDF, chưa gửi (thẻ file trong ô nhập).
- [ ] Đang xử lý CV (tiến trình từng bước).
- [ ] Lỗi CV (PDF dạng ảnh / quá ngắn) — có hướng dẫn làm lại.
- [ ] Chờ JD: bong bóng CV đã thu gọn + yêu cầu bước 2.
- [ ] Đã dán link JD → đang đọc link → lỗi không đọc được link.
- [ ] Kết quả phân tích đầy đủ (thẻ kết quả, ô tích kỹ năng, hai phần thu gọn) + hàng nút gợi ý
      + chip câu hỏi mẫu.
- [ ] Lộ trình học theo giai đoạn có nguồn; bản khi RAG tắt (ít/không có học liệu, có chú thích).
- [ ] Gợi ý sửa CV.
- [ ] Câu hỏi thêm: đang gõ chữ dần → xong có nguồn; câu bị từ chối ngoài phạm vi.
- [ ] Phỏng vấn: câu hỏi 1/N → nhận xét → câu tiếp → tổng kết + ô tích củng cố + nút xanh
      "Cập nhật lộ trình theo kết quả phỏng vấn".
- [ ] Đổi JD / đổi CV giữa chừng.
- [ ] Thanh bên mở và thu gọn; xác nhận "Cuộc trò chuyện mới".
- [ ] Màn hình hẹp (~400px): bong bóng, hàng nút gợi ý xuống dòng, ô nhập không vỡ.

## 6. Nguyên tắc nội dung

- Mọi gợi ý, học liệu, lộ trình **luôn kèm tên và link nguồn**; thiết kế phải có chỗ rõ ràng cho
  nguồn, không giấu nguồn.
- Không hiển thị kỹ năng/kinh nghiệm như thể người dùng có khi họ chưa xác nhận — phân biệt rõ
  "có minh chứng trong CV", "bạn tự xác nhận", "còn thiếu".
- Chữ hiển thị bằng tiếng Việt, giọng thân thiện, ngắn.
- Dữ liệu mẫu trong bản thiết kế dùng **CV và JD hư cấu** (tên, trường, công ty giả), không dùng
  CV thật.

## 7. Bàn giao mong muốn

1. Mockup các trạng thái ở mục 5 (theme tối).
2. Bảng token: màu, bo góc, khoảng cách, cỡ chữ, màu từng loại thẻ (kết quả, lộ trình, sửa CV,
   phỏng vấn, lỗi, nguồn).
3. Ghi chú cho từng thành phần: dùng thành phần Streamlit nào + CSS gì để dựng.
