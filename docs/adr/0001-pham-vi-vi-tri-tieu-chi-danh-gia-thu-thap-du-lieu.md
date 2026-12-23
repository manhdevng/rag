# ADR 0001. Phạm vi vị trí thử nghiệm, tiêu chí đánh giá và cách thu thập dữ liệu

- Trạng thái: Đã duyệt (GVHD Ths. Nguyễn Thị Hiền duyệt ngày 08/12/2026)
- Ngày: 27/11/2026
- Liên quan: Đề cương mục "Lý do lựa chọn đề tài" (phạm vi), "Phương pháp thực nghiệm và đánh giá", kế hoạch Tuần 1-4

## 1. Bối cảnh

Đề cương giới hạn thử nghiệm ở 2–3 vị trí thuộc tối đa hai lĩnh vực; báo cáo TopDev [1]
chỉ dùng nếu có vị trí CNTT. Đánh giá gồm: Precision/Recall/F1 cho trích xuất kỹ năng,
độ liên quan của nội dung truy xuất, độ đúng của nguồn dẫn, so sánh có và không RAG,
rubric chấm lộ trình, thời gian phản hồi. Không crawl tự động trang tuyển dụng.
Một người thực hiện trong 12 tuần, nên mọi khối lượng dữ liệu phải gán nhãn tay được.

## 2. Quyết định: ba vị trí, hai lĩnh vực

| Mã | Vị trí | Lĩnh vực | Mốc 1–2 năm tiếp theo (dùng cho gợi ý nghề nghiệp) |
|---|---|---|---|
| `backend` | Backend Developer, Fresher/Junior (nhiều ngôn ngữ, sửa đổi 16/12/2026; trước đó chỉ Python) | CNTT | Middle Backend; nhánh rẽ DevOps/Cloud |
| `data_analyst` | Data Analyst, Fresher/Junior | CNTT | Senior Data Analyst; nhánh rẽ Data Engineer |
| `digital_mkt` | Digital Marketing Executive | Kinh doanh/Marketing | Performance Marketing Specialist; nhánh rẽ Marketing Analyst |

Lý do:

- Hai vị trí CNTT là mảng sinh viên thực hiện hiểu rõ nhất, nên tự gán nhãn vàng đáng tin
  hơn; dùng được báo cáo TopDev [1].
- Thêm một vị trí ngoài CNTT để chứng minh hệ thống không gắn cứng vào một ngành,
  đúng tinh thần "nhiều nhóm ngành" trong đề cương, mà vẫn trong giới hạn hai lĩnh vực.
- Data Analyst và Digital Marketing chồng lấn kỹ năng (Excel, SQL, Google Analytics,
  trực quan hóa, A/B test). Điều này tạo tình huống thử thú vị cho gợi ý hướng phát triển
  nghề nghiệp xuyên ngành (ví dụ CV marketing được gợi ý hướng Marketing Analyst).
- Digital Marketing có nhiều kỹ năng mềm và cách gọi tên không đồng nhất (SEO/SEM,
  "chạy quảng cáo Facebook" vs "Meta Ads"), là phép thử khó cho bước chuẩn hóa kỹ năng.

Phương án đã cân nhắc và không chọn:

- Ba vị trí đều CNTT: gán nhãn dễ nhất nhưng không minh họa được tính đa ngành.
- Tài chính/nhân sự: JD tiếng Việt nhiều nhưng sinh viên khó tự gán nhãn chính xác.

- **Sửa đổi 16/12/2026 (sinh viên quyết định; CHƯA được GVHD duyệt, phải báo GVHD), vị trí
  `backend` không còn giới hạn ở Python:**
  - Lý do: khi thu thập JD tuần 3, tin Backend Python cấp Fresher/Junior trên các trang tuyển dụng
    quá ít, khó đủ 20 tin; phần lớn tin backend fresher dùng Java, Node.js, PHP, C#/.NET, Go.
  - Tiêu chí chọn tin backend: lấy tin backend dùng Python, Java (Spring), Node.js (Express/NestJS),
    PHP (Laravel), C# (.NET) hoặc Go; lấy tin Fullstack khi phần backend là chính. Bỏ tin Frontend,
    Mobile, Embedded/C++, AI/ML Engineer, tin Fullstack có phần frontend chiếm khoảng một nửa yêu
    cầu, và tin trộn nhiều ngôn ngữ không có ngôn ngữ chính. Cấp bậc như mục 3.1 (Intern/Fresher/
    Junior, dưới 3 năm kinh nghiệm).
  - Đa dạng: cố gắng để mỗi ngôn ngữ không quá khoảng một nửa trong 20 JD backend; báo cáo
    Chương 3 ghi tỷ lệ ngôn ngữ thực tế của tập JD.
  - Hệ quả: danh mục kỹ năng v2 thêm ngôn ngữ và framework backend thực sự xuất hiện trong JD
    phát triển 11–20 (không dựa trên JD đánh giá 01–10); số kỹ năng backend có thể vượt mức 40–60
    ở mục 3.3, khi đó ghi chú lý do. Học liệu backend (mục 3.4) bổ sung cho các ngôn ngữ và
    framework phổ biến nhất trong JD; kỹ năng chưa có học liệu xử lý như hiện tại (ghi "chưa có
    học liệu" hoặc tìm kiếm web, luôn kèm nguồn). Ba CV persona backend do sinh viên chọn ngôn ngữ.
    Không phải sửa code: mã và nhãn vị trí vốn không gắn với Python.
  - Nếu GVHD không đồng ý: quay về Backend Python, các JD backend không dùng Python chuyển sang
    dùng làm dữ liệu demo, không tính vào số liệu Chương 3.

## 3. Thu thập dữ liệu

Nguyên tắc chung: thu thập thủ công, mỗi mục đều lưu tên nguồn, URL và ngày truy cập;
`data/raw/` sau khi lưu không sửa nữa.

### 3.1. Mô tả công việc (JD) — `data/raw/jd/`

- Số lượng: 20 JD mỗi vị trí, tổng 60 JD.
- Nguồn: các trang tuyển dụng công khai như TopCV, ITviec, VietnamWorks, LinkedIn Jobs.
  Mở từng tin, sao chép thủ công nội dung, không dùng script tải trang.
- Đa dạng: trộn tiếng Việt và tiếng Anh; nhiều quy mô công ty; không lấy quá 2 JD của
  cùng một công ty; chỉ lấy tin Fresher/Junior (Digital Marketing: tối đa 2 năm kinh nghiệm).
  Tiêu chí riêng cho tin backend (nhiều ngôn ngữ): xem mục 2, sửa đổi 16/12/2026.
- Định dạng: mỗi JD một file `.txt`, tên `<mã vị trí>_<số thứ tự 2 chữ số>.txt`
  (ví dụ `backend_01.txt`), đầu file là phần siêu dữ liệu, sau dòng `---` là nguyên văn JD:

```
position: backend
title: Junior Python Developer
company: <tên công ty>
source: TopCV
url: https://...
accessed: 2026-12-03
language: vi
---
<nguyên văn mô tả công việc>
```

- **Sửa đổi 14/12/2026 (sinh viên quyết định; cần báo GVHD), cách đưa tin vào `data/raw/jd/`:**
  sinh viên vẫn tự mở trang tuyển dụng và tự chọn từng tin theo các tiêu chí trên. Thay cho việc
  tự gõ siêu dữ liệu và chép tay, sinh viên ghi link tin đã chọn (hoặc link kèm nội dung đã
  Ctrl+A/Ctrl+C) vào hộp nháp `data/jd_inbox/<mã vị trí>.txt`, rồi chạy
  `python -m scripts.import_jd_inbox <mã vị trí>`. Công cụ:
  - với khối chỉ có link: tải **đúng link đó, một lần**, bằng `career_rag/extraction/jd_fetch.py`
    (module lấy JD từ link của ứng dụng, ADR 0002); không mở trang danh sách hay trang tìm kiếm,
    không theo link nào khác trên trang, các lần tải cách nhau 2 giây. Số trang được tải đúng bằng
    số tin sinh viên đã chọn, nên đây không phải crawl tự động (vẫn nằm ngoài phạm vi);
  - trang chặn truy cập (403/429, cần đăng nhập, CAPTCHA): báo lỗi, không tìm cách vượt; sinh
    viên dán nội dung tin vào khối đó;
  - với nội dung dán cả trang: mô hình chỉ chọn khoảng dòng thuộc tin tuyển dụng, code ghép lại
    đúng các dòng đó, nên nguyên văn JD không bị viết lại chữ nào;
  - điền siêu dữ liệu (nguồn suy từ tên miền, `accessed` là ngày chạy, ngôn ngữ đoán theo dấu
    tiếng Việt), tự đánh số (tập đánh giá trước), không ghi đè, từ chối công ty đã đủ 2 tin, bỏ
    tin trùng link, không ghi tin có tiêu đề Senior/Lead/Manager và cảnh báo tin đòi từ 3 năm
    kinh nghiệm.
  Hộp nháp nằm trong .gitignore; khối đã nhập được chép sang `data/jd_inbox/da_nhap/` để tra lại.
  Báo cáo chương 3 mô tả đúng cách làm này: sinh viên chọn tin thủ công, công cụ tải đúng link
  đã chọn hoặc tách nội dung đã dán.
- Chia tập: 10 JD/vị trí (30 JD) làm tập đánh giá, gán nhãn vàng; 10 JD/vị trí còn lại
  dùng để phát triển, chỉnh prompt và đưa vào kho tri thức. Không chỉnh prompt trên tập
  đánh giá.

### 3.2. CV — `data/raw/cv_persona/` (commit) và `data/raw/cv/` (CV thật, trong .gitignore)

- Không dùng CV thật trong bộ đánh giá công khai. Tự soạn CV giả lập theo persona:
  3 persona mỗi vị trí (sinh viên mới ra trường, có 1 năm kinh nghiệm, người chuyển ngành),
  tổng 9 CV, xuất PDF có lớp văn bản (từ Word/Google Docs), không dùng ảnh scan.
- CV persona lưu ở `data/raw/cv_persona/`, tên file `<mã vị trí>_<persona>.pdf`
  (ví dụ `backend_fresh.pdf`), và được commit để `data/gold/cv_skills.jsonl` tái lập được
  từ repo (quyết định 03/12/2026). Điều kiện: mọi thông tin nhận dạng (họ tên, email,
  số điện thoại, trường, công ty, ảnh) đều hư cấu, và bao-ve soát trước mỗi lần commit.
- `data/raw/cv/` chỉ dành cho CV thật dùng để thử hoặc demo, giữ trong .gitignore.
- Mỗi persona cố ý có kỹ năng viết theo nhiều cách (JS/JavaScript, "Postgres"/PostgreSQL)
  và một vài kỹ năng chỉ được nhắc mà không có minh chứng, để thử phân loại
  "có minh chứng / một phần / chưa thấy".
- Nếu xin được CV thật để demo: phải có đồng ý của chủ CV, chỉ để trên máy cá nhân,
  không đưa vào báo cáo và không commit.

### 3.3. Khung kỹ năng — `data/raw/skills/`

- ESCO (Ủy ban châu Âu, có API và tải miễn phí) và O*NET (Bộ Lao động Hoa Kỳ,
  giấy phép CC BY 4.0) để lấy nhãn kỹ năng chuẩn và từ đồng nghĩa.
- roadmap.sh (Backend, Data Analyst) để tham khảo thứ tự kỹ năng tiên quyết.
- Kết quả xử lý: một danh mục kỹ năng chuẩn ở `data/processed/skill_taxonomy.csv`
  (cột: `canonical`, `aliases`, `position`, `category`, `prerequisites`, `source_url`),
  khoảng 40–60 kỹ năng mỗi vị trí, sinh lại được từ raw và phần chỉnh tay có ghi chú.

### 3.4. Học liệu cho kho tri thức — `data/raw/learning/`

- Khoảng 15–25 học liệu mỗi vị trí, ưu tiên nguồn có tổ chức phát hành rõ ràng:
  tài liệu chính thức (Python, FastAPI, PostgreSQL, Docker), Microsoft Learn, Kaggle Learn,
  freeCodeCamp, Google Skillshop/Analytics Help, khóa học miễn phí của trường đại học.
- Mỗi học liệu một dòng trong `data/raw/learning/<mã vị trí>.csv`, cột:
  `title`, `publisher`, `url`, `skills`, `level` (beginner/intermediate/advanced),
  `duration_hours`, `language`, `accessed`. Đây chính là siêu dữ liệu để lọc khi truy xuất.
- Cột tùy chọn `summary` (bổ sung 10/12/2026): 2–3 câu do sinh viên tự viết sau khi đọc
  tài liệu. Khi có, `summary` được đưa vào văn bản nhúng (cùng tiêu đề, nhà phát hành,
  kỹ năng, mức độ) để tăng chất lượng truy xuất; file 8 cột không có `summary` vẫn đọc được.
- Chỉ lưu đoạn tóm tắt do mình viết hoặc đoạn trích ngắn, không sao chép nguyên khóa học.

### 3.5. Bộ nhãn vàng — `data/gold/`

| Tệp | Nội dung | Quy mô |
|---|---|---|
| `jd_skills.jsonl` | Kỹ năng chuẩn + mức bắt buộc/ưu tiên của từng JD tập đánh giá | 30 JD |
| `cv_skills.jsonl` | Kỹ năng chuẩn có trong từng CV | 9 CV |
| `match_pairs.jsonl` | Cặp CV–JD, mỗi yêu cầu gán một trong ba nhãn minh chứng | 9 CV × 3 JD cùng vị trí = 27 cặp |
| `retrieval_queries.jsonl` | Câu truy vấn + danh sách học liệu liên quan | 30 câu (10/vị trí) |

Quy tắc gán nhãn viết thành `data/gold/HUONG_DAN_GAN_NHAN.md` trước khi gán.
Gán lại 20% mẫu sau một tuần để đo độ nhất quán của chính người gán; nếu GVHD hoặc một bạn
đồng ý gán độc lập một phần nhỏ thì tính thêm Cohen's kappa.

## 4. Tiêu chí đánh giá

Ngưỡng dưới đây là mục tiêu tham khảo để tự kiểm tra, không phải cam kết; báo cáo ghi
đúng số đo được, kể cả khi thấp hơn.

| # | Thành phần | Chỉ số | Tập dữ liệu | Ngưỡng tham khảo |
|---|---|---|---|---|
| 1 | Trích xuất kỹ năng (CV, JD) | Precision, Recall, F1 (micro), so trên nhãn đã chuẩn hóa | `jd_skills`, `cv_skills` | F1 ≥ 0,75 |
| 1b | So sánh phương pháp trích xuất | Rule-based (`jd_parser.py`) và LLM (`skill_extractor.py`) trên cùng tập | như trên | LLM có Recall cao hơn |
| 2 | Chuẩn hóa kỹ năng | Tỉ lệ ánh xạ đúng về nhãn chuẩn | các cách viết trong nhãn vàng | ≥ 0,85 |
| 3 | Phân loại khoảng cách kỹ năng | Accuracy, macro-F1 của 3 nhãn minh chứng | `match_pairs` | macro-F1 ≥ 0,70 |
| 4 | Truy xuất học liệu | Hit@5, MRR@5; RAGAS context precision và context recall | `retrieval_queries` | Hit@5 ≥ 0,80 |
| 5 | Nội dung sinh ra | RAGAS faithfulness, answer relevancy | lộ trình và tư vấn sinh ra | faithfulness ≥ 0,80 |
| 6 | Độ đúng nguồn dẫn | Tỉ lệ URL trích dẫn có trong tài liệu đã truy xuất; tỉ lệ URL truy cập được; kiểm tay nguồn có hỗ trợ nội dung | mọi đầu ra có dẫn nguồn | 100% URL có trong ngữ cảnh |
| 7 | Không bịa thông tin | Tỉ lệ gợi ý CV thêm kỹ năng/kinh nghiệm chưa được xác nhận | 9 CV × gợi ý chỉnh sửa | 0% |
| 8 | Lộ trình: có và không RAG | Rubric 1–5: phù hợp vị trí, khả thi theo thời gian học, bám sát hồ sơ, đúng thứ tự tiên quyết, có nguồn kiểm chứng; chấm mù (không biết bản nào có RAG) | 9 persona × 2 cấu hình | bản có RAG điểm trung bình cao hơn |
| 9 | Phỏng vấn mô phỏng | Rubric 1–5 cho phản hồi: đúng trọng tâm, cụ thể, góp ý dùng được | 3 phiên/vị trí | điểm trung bình ≥ 3,5 |
| 10 | Thời gian phản hồi | p50, p95 theo từng chức năng, tách lần đầu và lần trúng cache | mọi lần chạy đánh giá | p95 lộ trình ≤ 30 giây |

Ghi chú triển khai:

- RAGAS dùng LLM làm giám khảo, chỉ cài trong `requirements-dev.txt`, không đưa vào bản
  deploy để giữ trần RAM.
- Kết quả mỗi lần đo ghi vào `evaluation/results/<ngày>_<tên thí nghiệm>/`, không ghi đè;
  lưu kèm tên model, nhiệt độ và phiên bản prompt.
- Cố định model và nhiệt độ 0 khi đo; chạy lại cùng cấu hình phải cho số liệu giống nhau
  (nhờ cache theo hash).
- Nguồn của gợi ý sửa CV (bổ sung 10/12/2026, cần trao đổi với GVHD): gợi ý sửa CV chỉ
  viết lại nội dung đã có, nên nguồn của nó là chính CV và JD người dùng đưa vào. Mỗi gợi ý
  kèm câu gốc trích nguyên văn từ CV và ghi rõ căn cứ là CV và JD; không gắn link ngoài.
  Yêu cầu "kèm tên và link nguồn" áp dụng cho học liệu, lộ trình và học liệu tham khảo
  kèm câu hỏi phỏng vấn.
- Chỉ số 7 báo tỉ lệ trước bộ lọc chống bịa (bộ lọc và bộ đo dùng chung luật, nên tỉ lệ
  sau lọc luôn là 0%), kèm kiểm tay các trường hợp luật không bắt được: số viết bằng chữ,
  tên riêng viết thường, phóng đại vai trò.

## 5. Lịch thu thập (khớp Tuần 1–4 của đề cương)

| Tuần | Việc | Đầu ra |
|---|---|---|
| 1–2 | Chốt ADR này với GVHD; viết hướng dẫn gán nhãn; dựng khung kỹ năng từ ESCO/O*NET/roadmap.sh | ADR được duyệt, `skill_taxonomy.csv` bản đầu |
| 3 | Thu thập 60 JD và soạn 9 CV persona | `data/raw/jd/`, `data/raw/cv_persona/` |
| 4 | Thu thập học liệu; gán nhãn vàng; soạn câu truy vấn truy xuất; Use Case và sơ đồ hoạt động | `data/raw/learning/`, `data/gold/`, thiết kế hệ thống |

## 6. Bổ sung vị trí sau này

Ba vị trí ở mục 2 là phạm vi đánh giá chính thức. Có thể thêm vị trí khác vào sản phẩm,
nhưng phải tách bạch hai việc:

- **Vị trí được đánh giá:** chỉ ba vị trí ở mục 2. Đề cương giới hạn thử nghiệm ở 2–3 vị trí,
  tối đa hai lĩnh vực, nên mọi số liệu ở Chương 3 chỉ tính trên ba vị trí này.
- **Vị trí được hỗ trợ trong demo:** có thể thêm tùy ý, đúng với ý "hướng tới nhiều nhóm
  ngành bằng kho tri thức kết hợp tìm kiếm web" trong đề cương. Báo cáo ghi rõ các vị trí
  này chưa được đánh giá định lượng.

Để thêm vị trí mà không phải sửa code:

- Không viết cứng tên vị trí hay danh sách kỹ năng trong `career_rag/`. Danh sách vị trí
  đọc từ dữ liệu (`skill_taxonomy.csv`, `data/raw/learning/<mã vị trí>.csv`); mã vị trí mới
  chỉ cần thêm dòng dữ liệu và file học liệu tương ứng.
- Mỗi vị trí mới cần tối thiểu: mã vị trí, các mốc 1–2 năm tiếp theo, 30–60 kỹ năng chuẩn
  kèm nguồn, 10–15 học liệu, 5–10 JD mẫu. Không cần nhãn vàng vì không đánh giá.
- Vị trí chưa có trong kho tri thức thì dùng tìm kiếm web để lấy học liệu và vẫn phải dẫn nguồn.
- Chỉ thêm vị trí sau khi bộ dữ liệu và nhãn vàng của ba vị trí chính đã xong (hết Tuần 4),
  để không lấy mất thời gian của phần được chấm điểm.

- **Sửa đổi 14/12/2026 (sinh viên quyết định; cần báo GVHD), thêm hai nguồn tìm tin:**
  - *Email Job Alert:* sinh viên đăng ký nhận tin trên ITviec/TopCV/VietnamWorks. Khi sinh viên
    yêu cầu, trợ lý lập trình đọc các email đó trong hộp thư của sinh viên và ghi danh sách link
    vào `data/jd_inbox/goi_y.jsonl` (trong .gitignore). Trang thu thập hiện danh sách này; sinh
    viên tự bấm Chọn hoặc Bỏ qua từng tin. Không có bước nào tự mở trang danh sách hay tự chọn tin.
  - *Nhóm việc làm trên mạng xã hội:* không tải link (phải đăng nhập, điều khoản cấm thu thập
    tự động). Sinh viên dán nội dung bài và link bài chỉ để ghi nguồn ("Nhóm Facebook", "Nhóm Zalo").
  - Mọi nguồn: số điện thoại và email trong nội dung được tự thay bằng "[đã che]" trước khi lưu,
    để `data/raw/jd/` không chứa thông tin liên hệ cá nhân.

- **Sửa đổi 14/12/2026 (sinh viên quyết định; CHƯA được GVHD duyệt, phải xin duyệt trước khi
  dùng số liệu của vị trí mới trong Chương 3), mở rộng bộ đánh giá:**
  - Danh sách vị trí được đánh giá không còn cố định ở ba vị trí của mục 2. Danh sách nằm ở
    `evaluation/positions.csv` (cột `code`, `label`); sinh viên thêm vị trí trên trang thu thập
    JD (`scripts/jd_collector_app.py`). Mã vị trí tự tạo từ tên (bỏ dấu, chữ thường, nối bằng `_`).
  - Mỗi vị trí thêm vào bộ đánh giá có cùng quy mô với ba vị trí cũ: 20 JD (01–10 đánh giá,
    11–20 phát triển), 3 CV persona (`fresh`, `exp1`, `switch`), nhãn vàng cho JD tập đánh giá,
    CV và các cặp so khớp, 10 truy vấn truy xuất. Tiêu chí chọn tin ở mục 3.1 áp dụng như cũ.
  - Vị trí mới còn cần danh mục kỹ năng (`skill_taxonomy.csv`) và học liệu
    (`data/raw/learning/<mã vị trí>.csv`); khi chưa có, sản phẩm xử lý JD của vị trí đó như
    "vị trí khác" (danh mục rỗng, học liệu từ tìm kiếm web).
  - Mâu thuẫn cần GVHD quyết: đề cương giới hạn thử nghiệm ở 2–3 vị trí, tối đa hai lĩnh vực
    (mục 1). Nếu GVHD không đồng ý, Chương 3 chỉ báo số liệu của ba vị trí ở mục 2, các vị trí
    còn lại chuyển thành vị trí demo như đoạn trên.

## 7. Hệ quả

- `career_rag/matching/` có thể bắt đầu ngay khi có `skill_taxonomy.csv` và vài JD mẫu.
- Mọi số liệu ở Chương 3 chỉ có giá trị trong phạm vi ba vị trí này; báo cáo phải nêu rõ
  kết quả không đại diện cho toàn bộ thị trường nghề nghiệp.
- Đổi vị trí sau Tuần 4 sẽ phải thu thập và gán nhãn lại, nên cần chốt với GVHD sớm.
