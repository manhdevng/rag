# Hướng dẫn gán nhãn vàng

- Phiên bản: 1.0 (03/12/2026)
- Căn cứ: ADR 0001, mục 3.5 (bộ nhãn vàng) và mục 4 (tiêu chí đánh giá)
- Người gán: sinh viên thực hiện. Người soát: subagent `giam-dinh` (chỉ soát, không gán)

Tài liệu này phải được chốt **trước** khi gán nhãn. Trong lúc gán, nếu gặp trường hợp
chưa có quy tắc thì dừng lại, bổ sung quy tắc vào mục 9 rồi mới gán tiếp, và soát lại
các mẫu đã gán chịu ảnh hưởng.

## 1. Nguyên tắc chung

1. **Chỉ người gán.** Không dùng mô hình ngôn ngữ (ChatGPT, Gemini, Claude…) để gán
   hay gợi ý nhãn. Bộ nhãn vàng dùng để chấm một bộ trích xuất chạy bằng LLM; nếu nhãn
   cũng do LLM sinh thì con số chỉ đo hai mô hình giống nhau đến đâu, không đo đúng sai.
2. **Gán mù.** Không chạy `jd_parser.py`, `skill_extractor.py` hay bất kỳ module nào
   trên tập đánh giá trước khi gán xong. Không mở kết quả của hệ thống khi đang gán.
3. **Chỉ gán điều văn bản nói ra.** Không suy diễn từ kinh nghiệm cá nhân
   ("làm backend thì chắc phải biết Git"). Văn bản không nhắc thì không gán.
4. **Dùng tên chuẩn trong danh mục.** Mọi kỹ năng ghi theo cột `canonical` của
   `data/processed/skill_taxonomy.csv`. **Không bổ sung danh mục dựa trên dữ liệu đánh giá**
   (JD `01`–`10` và CV persona): nếu không, danh mục sẽ được chỉnh theo chính tập dùng để
   chấm. Gặp trường hợp chưa có trong danh mục:
   - Kỹ năng chưa có: **không gán**, ghi vào `notes` theo mẫu
     `ngoài danh mục: <cách viết gốc> (required)`, nhiều kỹ năng ngăn bằng dấu `;`. Mức
     `required`/`preferred` xác định như mục 4.1; với CV thì bỏ phần mức.
   - Kỹ năng đã có nhưng cách viết lạ: vẫn gán tên chuẩn, giữ cách viết gốc ở `raw`, không
     thêm alias. Chỉ số 2 đo đúng các trường hợp này.
   - Nhóm "chọn một" có thành viên ngoài danh mục: ghi thành viên đó vào `notes`, gán các
     thành viên còn lại; nếu chỉ còn một thành viên thì bỏ `group`.
5. **Giữ nguyên cách viết gốc.** Mỗi kỹ năng ghi kèm cách viết đúng như trong văn bản
   (trường `raw`). Trường này dùng để đo bước chuẩn hóa (chỉ số 2 trong ADR).
6. **Không sửa `data/raw/`.** Lỗi chính tả hay định dạng trong JD/CV gốc vẫn giữ nguyên;
   ghi chú vào trường `notes` nếu cần.

## 2. Mã định danh

| Đối tượng | Quy ước | Ví dụ |
|---|---|---|
| JD | Tên file không đuôi trong `data/raw/jd/` | `backend_03` |
| CV | Tên file không đuôi trong `data/raw/cv_persona/`, dạng `<mã vị trí>_<persona>`, persona là `fresh` (mới ra trường), `exp1` (1 năm kinh nghiệm), `switch` (chuyển ngành) | `data_analyst_switch` |
| Học liệu | URL trong `data/raw/learning/<mã vị trí>.csv` | `https://learn.microsoft.com/...` |
| Truy vấn | `q_<mã vị trí>_<số 2 chữ số>` | `q_digital_mkt_07` |

Tập đánh giá gồm JD số `01`–`10` của mỗi vị trí; JD `11`–`20` là tập phát triển và
không gán nhãn.

## 3. Thế nào là một kỹ năng

**Gán:**

| Loại | Ví dụ |
|---|---|
| Ngôn ngữ lập trình, truy vấn | Python, SQL, DAX |
| Framework, thư viện | FastAPI, Django, pandas |
| Công cụ, nền tảng | Docker, Power BI, Google Analytics 4, Meta Ads |
| Kỹ thuật, phương pháp | REST API, unit test, A/B test, SEO, phân tích cohort |
| Kiến thức chuyên môn | cơ sở dữ liệu quan hệ, thống kê mô tả, phễu marketing |
| Kỹ năng mềm được nêu đích danh | giao tiếp, làm việc nhóm, quản lý thời gian |
| Ngoại ngữ | tiếng Anh (ghi mức trong `notes` nếu JD nêu, ví dụ "TOEIC 600") |

**Không gán:**

- Bằng cấp, chuyên ngành học ("tốt nghiệp CNTT").
- Số năm kinh nghiệm ("1 năm kinh nghiệm"), nhưng vẫn gán kỹ năng đi kèm câu đó.
- Tính cách, thái độ chung chung không đo được ("nhiệt tình", "chịu được áp lực",
  "ham học hỏi").
- Phúc lợi, địa điểm, mức lương, mô tả công ty.
- Lĩnh vực kinh doanh của công ty khi không phải là yêu cầu ("công ty fintech").

**Độ mịn:**

- Tách mỗi kỹ năng một dòng: "Python/Django" → `Python`, `Django`.
- Nhóm có liệt kê cụ thể thì gán từng mục: "SQL (MySQL, PostgreSQL)" → `SQL`, `MySQL`,
  `PostgreSQL`.
- Nhóm không liệt kê thì gán đúng nhóm, không tự bung ra: "biết một hệ quản trị CSDL"
  → `cơ sở dữ liệu quan hệ` (hoặc tên chuẩn tương ứng trong danh mục).
- "Một trong các ngôn ngữ Java, PHP, Python": gán cả ba, cùng một giá trị `group`
  (xem mục 4.2), cùng mức `required`/`preferred` như câu chứa chúng.
- Cùng một kỹ năng xuất hiện nhiều lần trong văn bản chỉ ghi một lần. Nếu hai lần có
  mức khác nhau, lấy mức cao hơn (`required` > `preferred`).

## 4. `jd_skills.jsonl` — kỹ năng của JD (30 JD)

### 4.1. Mức bắt buộc

| Nhãn | Khi nào |
|---|---|
| `required` | Nằm ở phần yêu cầu và không có từ giảm nhẹ. Hoặc là công cụ, công nghệ được nêu đích danh ở phần mô tả công việc như việc phải làm hằng ngày ("xây dựng API bằng FastAPI"). |
| `preferred` | Có từ giảm nhẹ ở bất kỳ phần nào: "ưu tiên", "là một lợi thế", "là điểm cộng", "nice to have", "a plus", "preferred", "bonus". Hoặc nằm dưới tiêu đề kiểu "Điểm cộng", "Ưu tiên", "Nice to have". |

Từ giảm nhẹ thắng tiêu đề: một dòng "Biết Docker là lợi thế" nằm dưới "Yêu cầu" vẫn là
`preferred`. Phần mô tả công việc chỉ nói chung chung ("tham gia phát triển hệ thống")
thì không gán gì.

### 4.2. Định dạng

Mỗi dòng một JD:

```json
{"jd_id": "backend_03", "position": "backend", "skills": [
  {"canonical": "Python", "raw": "Python 3", "level": "required"},
  {"canonical": "FastAPI", "raw": "FastAPI", "level": "required"},
  {"canonical": "Docker", "raw": "Docker", "level": "preferred"},
  {"canonical": "Node.js", "raw": "NodeJS", "level": "preferred", "group": "g1"},
  {"canonical": "Java", "raw": "Java", "level": "preferred", "group": "g1"}
], "notes": ""}
```

- `group` chỉ có khi JD cho chọn một trong nhiều kỹ năng; các kỹ năng cùng nhóm có cùng mã.
- `notes` để trống nếu không có gì cần ghi; kỹ năng ngoài danh mục ghi ở đây (mục 1, nguyên tắc 4).

## 5. `cv_skills.jsonl` — kỹ năng của CV (9 CV)

Gán mọi kỹ năng được nhắc trong CV, ở bất kỳ mục nào (kỹ năng, dự án, kinh nghiệm,
chứng chỉ, khóa học). File này đo khả năng **trích xuất**, nên chỉ hỏi "CV có nhắc kỹ
năng này không", chưa xét có minh chứng hay không (việc đó thuộc mục 6).

```json
{"cv_id": "backend_fresh", "position": "backend", "skills": [
  {"canonical": "JavaScript", "raw": "JS"},
  {"canonical": "PostgreSQL", "raw": "Postgres"}
], "notes": ""}
```

Vì CV là persona tự soạn, khi gán phải bám vào **văn bản trong PDF**, không bám vào ý
định lúc soạn. Kỹ năng định đưa vào nhưng quên viết thì không gán.

## 6. `match_pairs.jsonl` — minh chứng trong cặp CV–JD (27 cặp)

Mỗi CV ghép với 3 JD cùng vị trí trong tập đánh giá. Danh sách yêu cầu của một cặp
chính là danh sách kỹ năng của JD đó trong `jd_skills.jsonl`; không thêm, không bớt.
Mỗi yêu cầu nhận đúng một nhãn:

| Nhãn | Định nghĩa | Ví dụ |
|---|---|---|
| `evidenced` | CV cho thấy **đã dùng** kỹ năng trong bối cảnh cụ thể: dự án, công việc, sản phẩm, kết quả; hoặc có chứng chỉ ghi rõ tên kỹ năng và tổ chức cấp. | "Xây dựng REST API bằng FastAPI cho hệ thống đặt lịch, 2.000 người dùng" |
| `partial` | CV chỉ **liệt kê** tên kỹ năng (mục kỹ năng, tên môn học, tên khóa học) mà không có bối cảnh dùng; hoặc có minh chứng cho kỹ năng **gần** chứ không đúng kỹ năng yêu cầu. | Mục kỹ năng ghi "Docker"; hoặc JD cần PostgreSQL, CV có dự án dùng MySQL |
| `missing` | CV không nhắc kỹ năng này và không có kỹ năng gần. | JD cần Docker, CV không nhắc gì liên quan |

Quy tắc phụ:

- **Kỹ năng gần** là hai kỹ năng cùng `category` trong danh mục và thay thế được cho
  nhau trong công việc (MySQL – PostgreSQL, Looker Studio – Power BI, Google Ads – Meta
  Ads). Khác category thì không tính là gần. Gặp cặp mới chưa chắc thì ghi vào mục 9.
- **Kỹ năng mềm** chỉ là `evidenced` khi gắn với một hoạt động cụ thể ("trưởng nhóm 4
  người trong dự án X"); chỉ ghi "kỹ năng giao tiếp tốt" thì là `partial`.
- **Nhóm `group`** của JD: chấm từng kỹ năng trong nhóm như bình thường. Bước so khớp
  của hệ thống tự xử lý "đáp ứng một trong nhóm"; nhãn vàng không gộp.
- **Không xét trình độ.** Chỉ hỏi có minh chứng hay không, không chấm giỏi hay kém.

```json
{"cv_id": "backend_fresh", "jd_id": "backend_03", "labels": [
  {"canonical": "Python", "evidence": "evidenced", "quote": "Xây dựng REST API bằng FastAPI..."},
  {"canonical": "Docker", "evidence": "partial", "quote": "Kỹ năng: Docker, Git"},
  {"canonical": "Node.js", "evidence": "missing", "quote": ""}
], "notes": ""}
```

`quote` chép ngắn đoạn trong CV làm căn cứ (để soát lại và để đối chiếu khi hệ thống
sai); để trống khi `missing`.

## 7. `retrieval_queries.jsonl` — truy vấn học liệu (30 câu)

### 7.1. Soạn câu truy vấn

- 10 câu mỗi vị trí, viết như người dùng thật sẽ hỏi; trộn tiếng Việt và tiếng Anh theo
  tỉ lệ gần với học liệu.
- Phủ nhiều dạng: hỏi một kỹ năng cụ thể ("học FastAPI từ đầu"), hỏi theo khoảng cách
  ("tôi biết MySQL, cần thêm gì để đáp ứng PostgreSQL"), hỏi theo mức độ ("tài liệu
  pandas nâng cao"), hỏi theo mốc nghề nghiệp ("chuyển từ Data Analyst sang Data
  Engineer cần học gì").
- Soạn câu truy vấn **trước** khi xem lại danh sách học liệu, để câu hỏi không bị
  "may đo" theo tiêu đề học liệu.

### 7.2. Gán học liệu liên quan

Một học liệu là **liên quan** khi đồng thời:

1. Dạy trực tiếp kỹ năng hoặc chủ đề mà câu hỏi nhắm tới (không chỉ nhắc qua), và
2. Mức độ (`level`) không lệch quá một bậc so với điều câu hỏi nêu (hỏi "từ đầu" thì
   học liệu `advanced` không tính).

Duyệt **toàn bộ** học liệu của vị trí đó (15–25 mục) cho mỗi câu, không dừng khi đã
tìm được vài mục. Câu nào không có học liệu liên quan nào thì vẫn giữ, để danh sách
rỗng và ghi lý do trong `notes`; nhưng không quá 2 câu như vậy mỗi vị trí.

```json
{"query_id": "q_backend_02", "position": "backend", "query": "Học FastAPI từ đầu cho người đã biết Python",
 "relevant": ["https://fastapi.tiangolo.com/tutorial/"], "notes": ""}
```

## 8. Kiểm tra độ nhất quán

- **Tự gán lại:** sau ít nhất 7 ngày kể từ khi gán xong, chọn ngẫu nhiên 20% bản ghi của
  mỗi file (dùng seed cố định, ghi seed vào `notes` của file kết quả), gán lại **không
  nhìn bản cũ**. Lưu vào `data/gold/recheck/<tên file gốc>`.
- **Gán độc lập (nếu có):** nếu GVHD hoặc một bạn đồng ý gán một phần nhỏ, lưu vào
  `data/gold/independent/<tên file gốc>` và tính Cohen's kappa trên phần chung.
- **Chỉ số đo:** `jd_skills`/`cv_skills` dùng F1 giữa hai lần gán; `match_pairs` dùng
  Cohen's kappa trên ba nhãn; `retrieval_queries` dùng tỉ lệ trùng danh sách liên quan.
- **Không sửa bản gốc cho khớp bản gán lại.** Chỗ lệch được phân tích, nếu do quy tắc
  mơ hồ thì bổ sung mục 9 và sửa mọi bản ghi chịu ảnh hưởng theo quy tắc mới.
- Sau mỗi đợt gán, gọi subagent `giam-dinh` soát lỗi trước khi commit.

## 9. Trường hợp khó và quyết định đã chốt

Ghi mỗi quyết định một dòng, kèm ngày và ví dụ. Mọi bản ghi gán trước ngày đó phải
được rà lại theo quyết định mới.

| Ngày | Trường hợp | Quyết định | Ví dụ |
|---|---|---|---|
| 03/12/2026 | Công nghệ chỉ xuất hiện ở phần mô tả công việc | `required` nếu nêu đích danh như việc phải làm; không gán nếu chung chung | "Phát triển API bằng FastAPI" → `FastAPI` `required` |
| 03/12/2026 | Chọn 3 JD cho mỗi CV | Mỗi persona nhận 3 JD khác nhau, 3 persona của một vị trí dùng 9 JD không trùng; chọn ngẫu nhiên với seed 2026 trong `evaluation/make_gold_skeleton.py` | `backend_fresh` × `backend_01`, `backend_03`, … |
| 03/12/2026 | Danh mục kỹ năng chuẩn | Dùng `data/processed/skill_taxonomy.csv` theo ADR 0001; mô tả của `giam-dinh` nhắc `skills_alias.yaml`, cần sửa cho khớp | — |
| 23/12/2026 | Kỹ năng trong JD đánh giá hoặc CV persona mà danh mục chưa có | Không thêm vào danh mục, không gán; ghi vào `notes` theo nguyên tắc 4. Thay cho quy định cũ "thêm vào danh mục trước rồi mới dùng"; chưa có bản ghi nào gán theo quy định cũ | "Golang" là yêu cầu → `notes`: `ngoài danh mục: Golang (required)` |

## 10. Công cụ hỗ trợ và kiểm tra trước khi commit

File khung (đã có mã, nhãn để trống) tạo bằng lệnh dưới; lệnh không bao giờ ghi đè file
đã có:

```bash
.venv/bin/python -m evaluation.make_gold_skeleton
```

Gán xong `jd_skills.jsonl` thì chép danh sách yêu cầu sang các cặp CV–JD còn trống, rồi
điền `evidence` và `quote` cho từng yêu cầu:

```bash
.venv/bin/python -m evaluation.make_gold_skeleton --fill-match-pairs
```

Kiểm tra định dạng và xem tiến độ bất cứ lúc nào; thêm `--strict` ở lần kiểm tra cuối để
bản ghi chưa gán cũng tính là lỗi:

```bash
.venv/bin/python -m evaluation.check_gold
```

Script chỉ kiểm tra hình thức, không đánh giá nhãn đúng hay sai. Danh sách dưới đây phần
lớn được script kiểm tự động; hai mục cuối phải tự soát.

- [ ] Mỗi file là JSONL hợp lệ: mỗi dòng một đối tượng JSON, không có dòng trống.
- [ ] Đủ số lượng: 30 JD, 9 CV, 27 cặp, 30 truy vấn.
- [ ] Mọi `canonical` có trong `skill_taxonomy.csv`; mọi URL trong `relevant` có trong
      `data/raw/learning/`.
- [ ] `match_pairs` của mỗi cặp có đúng danh sách kỹ năng của JD tương ứng.
- [ ] Không có nội dung CV thật; `quote` chỉ lấy từ CV persona.
- [ ] Đã chạy `giam-dinh` soát nhãn và `bao-ve` soát dữ liệu nhạy cảm.
