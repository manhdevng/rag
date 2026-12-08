# Lộ trình dự án và phân công subagent

- Cập nhật: 03/12/2026 (đang ở tuần 2/12)
- Căn cứ: CLAUDE.md, ADR 0001 (mục 4 tiêu chí đánh giá, mục 5 lịch tuần 1–4),
  data/gold/HUONG_DAN_GAN_NHAN.md
- Bảng chỉ số đánh giá: xem ADR 0001 mục 4; tài liệu này không chép lại để tránh lệch nhau.

Luồng sản phẩm: người dùng đưa CV → chọn JD vị trí muốn ứng tuyển → hệ thống chỉ ra mức
độ phù hợp và khoảng cách kỹ năng cho chính người dùng (không xếp hạng ứng viên) →
lộ trình cải thiện → học liệu có dẫn nguồn. Kèm theo: gợi ý sửa CV, phỏng vấn mô phỏng.

## 1. Lộ trình theo tuần

| Tuần | Việc chính | Đầu ra kiểm chứng được | Phụ trách |
|---|---|---|---|
| 1–2 | Duyệt ADR 0001 với GVHD; viết hướng dẫn gán nhãn; dựng `skill_taxonomy.csv` bản đầu; commit bộ công cụ nhãn vàng | ADR ghi "Đã duyệt"; 40–60 kỹ năng mỗi vị trí; commit sạch | Sinh viên; tho-code (script sinh taxonomy từ raw); bao-ve |
| 3 | Thu thập 60 JD; soạn 9 CV persona dạng PDF | `data/raw/jd/` đủ 60 file đúng siêu dữ liệu; 9 PDF có lớp chữ | Sinh viên |
| 4 | Thu thập học liệu; gán nhãn vàng; soạn 30 truy vấn; Use Case và sơ đồ hoạt động | `data/raw/learning/*.csv`; 4 file nhãn qua `check_gold.py`; giam-dinh không còn báo lỗi | Sinh viên gán; giam-dinh soát; viet-luan viết phần thiết kế ở chương 2 |
| 5 | `matching`: chuẩn hóa kỹ năng, phân 3 mức minh chứng, mức độ phù hợp, bảng khoảng cách | `career_rag/matching/` có test chạy không cần mạng | tho-code; bao-ve |
| 6 | `rag`: nạp kho Chroma từ học liệu, truy xuất có lọc theo siêu dữ liệu | Script nạp kho; hàm truy xuất trả về nguồn và URL; Hit@5 đo thử trên tập phát triển | tho-code; do-dac (đo thử); bao-ve |
| 7 | `generation`: lộ trình theo khoảng cách kỹ năng, có dẫn nguồn, chạy được cả có và không RAG | Đầu ra gồm nội dung và danh sách nguồn; có cờ tắt RAG | tho-code; bao-ve |
| 8 | `generation`: gợi ý sửa CV không bịa kỹ năng; phỏng vấn mô phỏng bằng văn bản | Test kiểm tra không thêm kỹ năng chưa được xác nhận | gac-cong nếu phân vân phạm vi; tho-code; bao-ve |
| 9 | Ghép giao diện Streamlit theo luồng sản phẩm; deploy thử | App chạy trên Community Cloud, RAM dưới trần | tho-code; bao-ve (bắt buộc trước deploy) |
| 10 | Dự phòng rủi ro: sửa lỗi, chỉnh prompt trên tập phát triển; khóa code | Gắn tag phiên bản dùng để đo | Sinh viên; tho-code; gac-cong cắt việc nếu trễ |
| 11 | Đo đủ chỉ số ở ADR 0001 mục 4; sinh viên chấm rubric mù | `evaluation/results/<ngày>_*`; bảng số liệu cho chương 3 | giam-dinh soát lại nhãn, rồi do-dac đo |
| 12 | Hoàn thiện báo cáo, làm slide, nộp | Bản thảo đủ chương, số liệu khớp `evaluation/results/` | viet-luan; bao-ve trước lần push cuối |

Tuần 10 là đệm. Trễ ở tuần nào thì lấy từ tuần 10 trước; hết đệm thì hỏi gac-cong việc
nào cắt và ghi vào mục hạn chế của báo cáo.

## 2. Thứ tự gọi subagent khi làm một module

1. gac-cong: chỉ khi việc chưa chắc nằm trong danh sách LÀM của CLAUDE.md.
2. tho-code: viết code kèm test.
3. do-dac: chỉ đo thử trên tập phát triển; đo chính thức để tuần 11.
4. bao-ve: ngay trước commit, push hoặc deploy.
5. viet-luan: cập nhật mục báo cáo liên quan, theo code thật.

bao-ve hoặc giam-dinh trả lời DỪNG thì ngưng cả chuỗi và báo sinh viên.

## 3. Việc chỉ sinh viên làm, không giao cho AI

- Gán nhãn vàng và gán lại 20% mẫu sau một tuần.
- Soạn 9 CV persona.
- Thu thập JD bằng tay, không crawl.
- Chọn học liệu và tự viết tóm tắt.
- Duyệt ADR và phạm vi với GVHD.
- Chấm rubric mù (chỉ số 8 và 9).
- Đồng ý cuối cùng trước khi deploy và nộp.

## 4. Quyết định đã chốt

- 03/12/2026: CV persona lưu ở `data/raw/cv_persona/` và được commit (sau khi bao-ve
  soát), để `cv_skills.jsonl` tái lập được từ repo. `data/raw/cv/` chỉ dành cho CV thật,
  vẫn trong `.gitignore`. Chi tiết ở ADR 0001 mục 3.2.
