# Hệ thống giao diện (áp dụng từ 13/12/2026)

Nguồn: bản thiết kế Claude Design làm theo `brief_giao_dien_tro_chuyen.md` (17 màn hình, file
`Design.html` sinh viên giữ ngoài repo vì nặng ~8MB và có nhúng font). Tài liệu này ghi lại phần
đã dựng vào code và phần còn lệch so với bản thiết kế.

## Token

| Nhóm | Giá trị |
|---|---|
| Nền trang | `radial-gradient(125% 125% at 50% 101%, cam #F55702 → hồng #EEAECA → xanh #94C9E9)`, cố định khi cuộn |
| Thẻ nội dung | `rgba(255,255,255,0.78)`, viền `rgba(23,24,28,0.12)`, bo 16px |
| Khối lõm trong thẻ | `rgba(23,24,28,0.06)`, bo 12px |
| Thanh bên | kính mờ `rgba(23,24,28,0.72)` + `blur(28px) saturate(140%)` |
| Ô nhập, bong bóng người dùng | `#1F2023`, viền `#444444`; ô nhập bo 24px, bong bóng bo 18px (góc dưới phải 6px) |
| Chữ trên nền sáng | chính `#17181C`, nội dung `#26282E`, phụ `#3A3C43`, chú thích `#4A4C53` |
| Chữ trên nền tối | chính `#ECEDEE`, nội dung `#D1D5DB`, phụ `#B6BAC2`, chú thích `#9CA3AF` |
| Font | tiêu đề Space Grotesk 600, nội dung Inter (tải từ Google Fonts ở trình duyệt) |

Màu nhấn theo chức năng (đậm trên nền sáng / tươi trên nền tối): lộ trình học `#155E75` /
`#67C8E6`, sửa CV `#6D28D9` / `#A78BFA`, phỏng vấn `#9A3412` / `#F97316`, cập nhật lộ trình
`#166534` / `#4ADE80`, lỗi `#B91C1C` / `#F87171`, thiếu minh chứng `#92400E` / `#FBBF24`.

## Code

- `.streamlit/config.toml`: theme, font, màu thanh bên.
- `career_rag/ui/theme.py`: token, CSS chung (nền, thanh bên, thẻ, cổng mật khẩu), viên thuốc
  trạng thái "Bước n/4 · …", logo thanh bên.
- `career_rag/ui/chat_style.py`: tin nhắn, ô nhập, viên thuốc gợi ý nền tối.
- `app.py`: thanh bên tự dựng (logo → hai trang → nội dung từng trang → "Cuộc trò chuyện mới" →
  chân trang); `st.navigation(position="hidden")` để logo nằm trên cùng.

## Chỗ lệch có chủ ý

- Bản thiết kế ghi giữ `base = "dark"`. Code dùng `base = "light"` cho vùng chính và màu tối
  riêng cho thanh bên (`[theme.sidebar]`): với nền gradient sáng, base dark làm chữ, bảng
  `st.dataframe` và ô tích của widget ra màu sáng, khó đọc. Ô nhập và bong bóng người dùng vẫn
  tối nhờ CSS.
- Dòng nhắc quyền riêng tư dưới ô nhập: Streamlit ghim `st.chat_input` ở đáy trang nên không đặt
  được nội dung bên dưới. Thông báo quyền riêng tư giữ ở đầu trang, thu nhỏ thành thẻ kính mờ.
- Nút "Xóa dữ liệu phiên" đổi tên thành "Cuộc trò chuyện mới" theo bản thiết kế; chức năng giữ
  nguyên (xóa toàn bộ dữ liệu phiên).

## Thẻ nội dung trong khung trò chuyện (`views/chat.py`)

- Kết quả phân tích: đầu thẻ có viên thuốc "Phù hợp 53% · 3/9 có minh chứng"; khối lõm nêu vị trí
  và cách nhận diện; câu tóm tắt; ba nhóm kỹ năng (xanh lá / nâu vàng / đỏ), mỗi kỹ năng chưa có
  minh chứng có ô "Tôi có kỹ năng này" ngay bên phải. Bảng đầy đủ trích dẫn, điểm và cách tính mức
  phù hợp nằm trong khối thu gọn. Dưới cùng là nút hỏi nhanh dựng từ kỹ năng còn thiếu.
  Viên thuốc chỉ ghi số liệu (không dùng chữ đánh giá kiểu "khớp khá") để giữ nguyên tắc không
  xếp hạng ứng viên.
- Tiến trình: `st.status` với nhãn theo việc đang làm; xong thì thẻ kết quả ghi "Đã chạy xong ·
  n giây".
- Lộ trình học: số giai đoạn trong vòng tròn kèm số tuần, mỗi bước là một khối lõm, khối "Nguồn đã
  dùng (n)", hàng nút tải về `lo-trinh-hoc.md` và 👍/👎.
- Gợi ý sửa CV: nhãn tím "Gợi ý n · Mục …" ở đầu mỗi gợi ý, tải về `goi-y-sua-cv.md`.
- Phỏng vấn: viên thuốc "Câu n / N", dòng kỹ năng, câu đang hỏi có viền cam; nhận xét chia khối
  tiêu chí / điểm mạnh / cần cải thiện / khung trả lời tốt hơn / học liệu.
- Câu trả lời câu hỏi thêm có hàng 👍/👎. Đánh giá chỉ nằm trong `st.session_state`, không ghi đi đâu.

## Chưa dựng

- Nút "Sao chép" và "Tạo lại câu trả lời": Streamlit không có sẵn thao tác ghi clipboard; tải về
  `.md` thay cho sao chép.
- Hiện chữ dần bằng `st.write_stream`: các hàm sinh nội dung trả về kết quả đã hậu kiểm một lần,
  không trả theo luồng.
- Thẻ tổng kết buổi phỏng vấn (làm tốt / nên luyện thêm / kỹ năng cần củng cố gom một chỗ): hiện
  ô tích "Đưa … vào lộ trình học" vẫn nằm dưới từng nhận xét.
