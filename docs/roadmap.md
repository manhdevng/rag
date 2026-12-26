# Lộ trình dự án và phân công subagent

- Cập nhật: 23/12/2026 (cuối tuần 4/12)
- Mốc tính tuần: tuần 1 bắt đầu 26/11/2026 (ngày commit đầu tiên); tuần 12 kết thúc 17/02/2027.
  Nếu đề cương ghi ngày bắt đầu khác thì dịch cả cột thời gian.
- Căn cứ: CLAUDE.md, ADR 0001 (mục 4 tiêu chí đánh giá, mục 5 lịch tuần 1–4),
  data/gold/HUONG_DAN_GAN_NHAN.md
- Bảng chỉ số đánh giá: xem ADR 0001 mục 4; tài liệu này không chép lại để tránh lệch nhau.

Luồng sản phẩm: người dùng đưa CV → chọn JD vị trí muốn ứng tuyển → hệ thống chỉ ra mức
độ phù hợp và khoảng cách kỹ năng cho chính người dùng (không xếp hạng ứng viên) →
lộ trình cải thiện → học liệu có dẫn nguồn. Kèm theo: gợi ý sửa CV, phỏng vấn mô phỏng.

## 1. Lộ trình theo tuần

| Tuần | Thời gian | Việc chính | Đầu ra kiểm chứng được | Phụ trách |
|---|---|---|---|---|
| 1–2 | 26/11–09/12 | Duyệt ADR 0001 với GVHD; viết hướng dẫn gán nhãn; dựng `skill_taxonomy.csv` bản đầu; commit bộ công cụ nhãn vàng | ADR ghi "Đã duyệt"; 40–60 kỹ năng mỗi vị trí; commit sạch | Sinh viên; tho-code (script sinh taxonomy từ raw); bao-ve |
| 3 | 10/12–16/12 | Thu thập 60 JD; soạn 9 CV persona dạng PDF (JD trước, CV sau) | `data/raw/jd/` đủ 60 file đúng siêu dữ liệu; 9 PDF có lớp chữ | Sinh viên |
| 4 | 17/12–23/12 | Thu thập học liệu; gán nhãn vàng; soạn 30 truy vấn; Use Case và sơ đồ hoạt động | `data/raw/learning/*.csv`; 4 file nhãn qua `check_gold.py`; giam-dinh không còn báo lỗi | Sinh viên gán; giam-dinh soát; viet-luan viết phần thiết kế ở chương 2 |
| 5 | 24/12–30/12 | `matching`: chuẩn hóa kỹ năng, phân 3 mức minh chứng, mức độ phù hợp, bảng khoảng cách | `career_rag/matching/` có test chạy không cần mạng | tho-code; bao-ve |
| 6 | 31/12–06/01 | `rag`: nạp kho Chroma từ học liệu, truy xuất có lọc theo siêu dữ liệu | Script nạp kho; hàm truy xuất trả về nguồn và URL; Hit@5 đo thử trên tập phát triển | tho-code; do-dac (đo thử); bao-ve |
| 7 | 07/01–13/01 | `generation`: lộ trình theo khoảng cách kỹ năng, có dẫn nguồn, chạy được cả có và không RAG | Đầu ra gồm nội dung và danh sách nguồn; có cờ tắt RAG | tho-code; bao-ve |
| 8 | 14/01–20/01 | `generation`: gợi ý sửa CV không bịa kỹ năng; phỏng vấn mô phỏng bằng văn bản (đã làm sớm 10/12); gợi ý hướng phát triển nghề nghiệp bản gọn (quyết định 12/12) | Test kiểm tra không thêm kỹ năng chưa được xác nhận; `career_direction.py` có test, tab "Hướng phát triển 1–2 năm" | gac-cong nếu phân vân phạm vi; tho-code; bao-ve |
| 9 | 21/01–27/01 | Ghép giao diện Streamlit theo luồng sản phẩm; deploy thử | App chạy trên Community Cloud, RAM dưới trần | tho-code; bao-ve (bắt buộc trước deploy) |
| 10 | 28/01–03/02 | Dự phòng rủi ro: sửa lỗi, chỉnh prompt trên tập phát triển; gán lại 20% nhãn; **khóa code trước Tết** | Gắn tag phiên bản dùng để đo (ví dụ `v1.0-eval`) | Sinh viên; tho-code; gac-cong cắt việc nếu trễ |
| 11 | 04/02–10/02 (Tết) | Đo đủ chỉ số ở ADR 0001 mục 4: chỉ số tự động (1–7, 10) chạy trước Tết; sinh viên chấm rubric mù (8, 9) sau Tết | `evaluation/results/<ngày>_*`; bảng số liệu cho chương 3 | giam-dinh soát lại nhãn, rồi do-dac đo |
| 12 | 11/02–17/02 | Hoàn thiện báo cáo, làm slide, nộp | Bản thảo đủ chương, số liệu khớp `evaluation/results/` | viet-luan; bao-ve trước lần push cuối |

Tuần 10 là đệm. Trễ ở tuần nào thì lấy từ tuần 10 trước; hết đệm thì hỏi gac-cong việc
nào cắt và ghi vào mục hạn chế của báo cáo. Ứng viên cắt đầu tiên: chỉ số 9 (phỏng vấn mô phỏng).

Tết Nguyên Đán 2027 (khoảng 06/02) trùng tuần 10–11, nên tuần 10 không còn là đệm trọn vẹn:
code phải khóa trước 04/02. Đường găng là dữ liệu ở tuần 2–4 (việc chỉ sinh viên làm);
code có thể chuẩn bị song song với dữ liệu giả.

Gặp GVHD: gửi ADR 0001 trong tuần 2; báo tiến độ cuối tuần 4 (đủ dữ liệu) và cuối tuần 9
(app chạy được).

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
- 08/12/2026: Giữ nguyên ba vị trí của ADR 0001. Bộ 38 CV IT fresher tự soạn ngoài repo chỉ
  dùng làm dữ liệu phát triển; `data_analyst_fresh` lấy từ bản tiếng Việt của bộ đó,
  8 CV persona còn lại sinh viên soạn mới.
- 08/12/2026: File lộ trình roadmap.sh (`data/raw/skills/roadmap_sh/<vị trí>.json`) không
  commit do giấy phép chỉ cho dùng cá nhân; chỉ commit `*_links.json` và script tải lại.
- 08/12/2026: Gắn ngày cho từng tuần (tuần 1 từ 26/11/2026); khóa code trước Tết 2027.
- 08/12/2026: GVHD đã duyệt ADR 0001. Hoàn tất mốc "ADR được duyệt" của tuần 1–2;
  còn lại `skill_taxonomy.csv` bản đầu (hạn 11/12).
- 10/12/2026: Thêm cột tùy chọn `summary` vào schema học liệu (ADR 0001 mục 3.4) và hàm
  `embed_query` có cache trong `career_rag/llm.py` cho câu truy vấn RAG.
- 10/12/2026: Lộ trình học (`career_rag/generation/learning_path.py`), làm sớm phần tuần 7:
  - Code xếp thứ tự bước (bắt buộc trước ưu tiên, missing trước partial, kéo kỹ năng
    tiên quyết lên trước); mô hình chỉ viết nội dung, kỹ năng mô hình tự thêm bị loại.
  - Nhóm "chọn một": đã có thành viên evidenced thì bỏ cả nhóm; nếu không chỉ học thành
    viên được tính điểm, các thành viên khác ghi là có thể thay thế.
  - Mỗi kỹ năng truy xuất 3 học liệu; một lần gọi mô hình cho cả lộ trình.
  - Prompt không chứa link và không chứa nội dung CV; link do code gắn từ kết quả truy
    xuất; URL mô hình tự viết bị xóa và đếm.
  - Mỗi bước chỉ được dẫn học liệu truy xuất cho chính kỹ năng của bước đó; mã thuộc kỹ
    năng khác bị loại và đếm riêng (`cross_skill_citations`), tách khỏi mã bịa.
  - Có RAG mà không có học liệu phù hợp thì vẫn sinh lộ trình kèm ghi chú; kho chưa nạp
    thì báo lỗi. Bản không RAG dùng chung prompt, không có link, ghi rõ không có nguồn
    được kiểm chứng.
  - Số trích dẫn bị loại, số URL bị xóa và tỷ lệ bước có nguồn báo kèm chỉ số 6.
- 10/12/2026: Gợi ý sửa CV và phỏng vấn mô phỏng (`career_rag/generation/cv_suggestions.py`,
  `mock_interview.py`), làm sớm phần tuần 8:
  - Lược phần đầu CV, mục liên hệ và dòng có email/số điện thoại/ngày sinh/địa chỉ trước
    khi gửi mô hình.
  - Kỹ năng missing không vào prompt sửa CV; code sinh lời nhắc "nếu đã có, hãy bổ sung
    minh chứng".
  - Câu đề xuất chỉ được nêu kỹ năng có trong chính câu gốc hoặc đã được người dùng xác
    nhận; thêm kỹ năng, con số, tên riêng hay link mới thì loại và tính vào chỉ số 7.
    Cho phép chỗ trống `[X]` để người dùng tự điền số liệu.
  - Gợi ý sửa CV lấy nguồn là CV và JD, không gắn link ngoài (ghi ở ADR 0001 mục 4).
  - Câu hỏi phỏng vấn do code xếp thứ tự, luôn có câu về kỹ năng yếu hoặc thiếu; kỹ năng
    chưa có chỉ hỏi kiến thức nền.
  - Nhận xét phỏng vấn chỉ định tính, không điểm số, không kết luận tuyển dụng; học liệu
    chỉ gắn kèm làm tham khảo (tối đa 2 mỗi câu), không làm căn cứ chấm.
- 10/12/2026: Khâu nối JD → yêu cầu → phân tích (`career_rag/extraction/jd_requirements.py`,
  `career_rag/pipeline.py`, `career_rag/errors.py`), chuẩn bị cho giao diện tuần 9:
  - Một lần gọi mô hình mỗi JD; mô hình gắn mức cho từng kỹ năng. Dòng ở mục Ưu tiên luôn
    `preferred`; mệnh đề (tách theo `;` và dấu chấm cuối câu) không có từ giảm nhẹ luôn
    `required`; mệnh đề có từ giảm nhẹ thì theo mức mô hình gắn cho từng kỹ năng, nếu mô
    hình gắn `required` hết thì cả mệnh đề thành `preferred` (HUONG_DAN mục 4.1).
  - Mục mô tả công việc chỉ nhận công cụ nêu đích danh, mức `required` (trừ khi có từ
    giảm nhẹ); mục quyền lợi bỏ qua. Tên kỹ năng phải có nguyên văn trong JD, không thì loại.
  - Kỹ năng không chuẩn hóa được theo taxonomy chỉ cảnh báo, không tính điểm. Nhóm "chọn
    một" chỉ nhận dạng "A, B hoặc Z" trong cùng một dòng.
  - Các lời gọi mô hình có nội dung CV hoặc câu trả lời phỏng vấn không ghi cache xuống
    đĩa trong app (chỉ giữ trong bộ nhớ); script đo bật `LLM_DISK_CACHE_PERSONAL=1` để tái
    lập số liệu.
  - Lỗi hiển thị cho người dùng bằng tiếng Việt; lỗi lạ chỉ hiện tên loại lỗi, không hiện
    nội dung để tránh lộ khóa API hay nội dung CV.
- 10/12/2026: Giao diện Streamlit một trang (`app.py`, `career_rag/ui/`), làm sớm phần tuần 9:
  tải CV hoặc dán văn bản, chọn vị trí, dán JD → mức phù hợp và bảng kỹ năng → người dùng
  tích kỹ năng đã có nhưng CV chưa ghi → ba tab lộ trình học (bật/tắt RAG), gợi ý sửa CV,
  phỏng vấn mô phỏng. Bộ phân loại minh chứng mặc định là mô hình; lỗi ở bước minh chứng thì
  chuyển sang bộ luật và ghi rõ trên màn hình; trích yêu cầu JD bắt buộc cần mô hình. CV chỉ
  nằm trong phiên, có nút xóa dữ liệu phiên; `.streamlit/config.toml` tắt hiển thị traceback.
  Chỗ chọn JD mẫu chỉ nhận JD phát triển 11–20.
- 10/12/2026: Chạy thử lần đầu với mô hình thật (taxonomy tạm từ gợi ý AI, một CV phát
  triển, JD giả; không phải số liệu đánh giá) và sửa lỗi phát hiện được:
  - `jd_parser` nhận tiêu đề là dòng ngắn chỉ gồm cụm tiêu đề đã biết ("Yêu cầu", "Ưu
    tiên", "Quyền lợi"…) dù không có dấu ':' — thay đổi phương pháp rule-based của chỉ số 1b.
  - Gộp kỹ năng: cùng mức thì lần nhắc ở mục yêu cầu/ưu tiên thắng lần nhắc ở mục mô tả, để
    nhóm "PostgreSQL hoặc MySQL" không bị vỡ.
  - Gợi ý sửa CV loại câu dùng động từ mạnh hơn câu gốc (tối ưu, dẫn dắt, chịu trách
    nhiệm…; mã `stronger_claim`, tính vào chỉ số 7); prompt `cv-suggestions-v2`.
  - Chưa quyết: giới hạn "thinking" của gemini-2.5-flash để giảm thời gian phản hồi (đổi
    mọi đầu ra và cache, cần ADR riêng).
- 11/12/2026: Danh mục kỹ năng bản đầu (v1), 98 kỹ năng (backend 46, data_analyst 34,
  digital_mkt 26): AI nháp từ ứng viên ESCO/O*NET/roadmap.sh, sinh viên duyệt (bỏ Kafka,
  gRPC, Kubernetes); nguồn được kiểm chứng tự động (90/101 đúng, 10 một phần). Builder tự
  thêm tên gốc trước khi đổi tên và từng phần của tên có " / " làm alias; `check_gold` cảnh
  báo kỹ năng gán cho vị trí không có trong danh mục. Bản v2 sau khi có JD phát triển 11–20
  (khoảng 16/12): thêm kỹ năng mềm, SQL cho backend, kỹ năng còn thiếu của data_analyst và
  digital_mkt (ADR mục 3.3 yêu cầu 40–60 mỗi vị trí), alias theo cách viết thật trong JD;
  không bổ sung danh mục dựa trên JD đánh giá 01–10.
- 12/12/2026: Kỹ năng xác nhận ở bước 3 và lược liên hệ ở bước minh chứng (sinh viên duyệt):
  - Kỹ năng người dùng tích xác nhận giờ đi vào cả ba bước của tab 4, không chỉ gợi ý sửa
    CV. Tên được chuẩn hóa theo danh mục bằng một hàm dùng chung
    (`normalizer.normalize_confirmed_skills`).
  - Lộ trình học coi kỹ năng đã xác nhận như đã có: bỏ khỏi lộ trình, kể cả khi là kỹ năng
    tiên quyết. Nhóm "chọn một" có thành viên đã xác nhận coi như đã đáp ứng. Lộ trình ghi
    rõ các kỹ năng bị bỏ vì xác nhận. Mẫu prompt không đổi, vẫn `learning-path-v2`.
  - Phỏng vấn mô phỏng không còn coi kỹ năng đã xác nhận là "chưa có". Khi xếp thứ tự, kỹ
    năng này được xếp như `partial` và hỏi dạng mới `proof`: người dùng kể một tình huống đã
    dùng để chứng minh. Nhãn CV vẫn giữ nguyên để hiển thị. Prompt đổi thành
    `interview-questions-v2` và `interview-feedback-v2`.
  - Phân loại minh chứng bằng mô hình lược thông tin liên hệ trước khi gửi, dùng cùng hàm với
    gợi ý sửa CV (chuyển sang `career_rag/extraction/cv_redaction.py`). Câu trích được kiểm
    trên văn bản đã lược. Prompt `evidence-v3`, nên số đo chỉ số 3 bằng `evidence-v2` và
    `evidence-v3` không so trực tiếp được. Bộ luật vẫn đọc CV đầy đủ.
- 12/12/2026: Gợi ý hướng phát triển nghề nghiệp làm bản gọn ở tuần 8, không cắt (đã có trong
  CLAUDE.md, ADR 0001 mục 2 và 6, mục tiêu 1.2.2 chương 1):
  - Dữ liệu: `data/processed/career_directions.csv`, 6 dòng (3 vị trí × 2 hướng đúng như
    ADR mục 2), cột `position`, `direction`, `type`, `key_skills`, `source_name`,
    `source_url`. Sinh viên chọn kỹ năng và kiểm tra từng link nguồn; soạn cùng lúc với
    danh mục v2, sau khi đủ JD và CV.
  - `key_skills` chỉ lấy kỹ năng đã có trong danh mục; không thêm kỹ năng vào danh mục chỉ
    để phục vụ chức năng này (danh mục ảnh hưởng chỉ số 1–3). Thiếu thì ghi vào hạn chế.
  - Code (`career_rag/generation/career_direction.py`) đếm X/Y kỹ năng của từng hướng mà CV
    có minh chứng hoặc người dùng đã xác nhận, kèm tên và link nguồn; kỹ năng còn thiếu đưa
    vào `build_learning_path` có sẵn. Mô hình không tự đề xuất nghề, không tìm web, không
    dùng số liệu lương.
  - Không thêm chỉ số riêng và không đưa vào rubric 8; link học liệu tính chung vào chỉ số 6;
    chương 3 minh họa định tính trên 9 persona.
  - Dự phòng: hết tuần 9 chưa xong thì hỏi GVHD, cắt, sửa mục 1.2.2 và ghi vào hạn chế.
- 16/12/2026: Vị trí `backend` mở rộng sang nhiều ngôn ngữ (ADR 0001 mục 2, sửa đổi 16/12/2026;
  sinh viên quyết định, **chưa được GVHD duyệt, cần báo GVHD**):
  - Lý do: tin Backend Python cấp Fresher/Junior quá ít để đủ 20 JD trong tuần 3.
  - Lấy tin backend dùng Python, Java, Node.js, PHP, C#/.NET, Go, và Fullstack thiên backend; bỏ
    Frontend, Mobile, Embedded, AI/ML, Fullstack nửa frontend. Cấp bậc không đổi. Cố gắng để mỗi
    ngôn ngữ không quá khoảng một nửa trong 20 JD backend.
  - Việc kéo theo: danh mục v2 thêm ngôn ngữ và framework từ JD phát triển 11–20; học liệu backend
    (tuần 4) bổ sung cho ngôn ngữ phổ biến nhất; sửa chữ "Backend Developer Python" ở mục 1.2
    chương 1 (viet-luan); GVHD không đồng ý thì quay về Python, JD không dùng Python chỉ làm demo.
- 23/12/2026: Danh mục kỹ năng v2, phần backend (AI nháp từ JD phát triển backend 11–20, sinh viên
  duyệt theo gợi ý; căn cứ từng dòng ở `data/gold/skills/de_xuat_v2_backend.csv`):
  - Thêm 19 kỹ năng (Java, Spring Framework, Spring Boot, Hibernate, PHP, Laravel, C#, ASP.NET Core /
    .NET, Node.js, Oracle Database, SQL Server, Tối ưu truy vấn SQL, Thiết kế cơ sở dữ liệu,
    Event-driven architecture, Lập trình với công cụ AI và 4 kỹ năng mềm); gắn SQL thêm cho backend;
    thêm cách viết cho 7 kỹ năng cũ. Danh mục có 117 kỹ năng: backend 66, data_analyst 38, digital_mkt 30.
  - Backend vượt mức 40–60 (ADR mục 3.3) vì phủ nhiều ngôn ngữ thay cho chỉ Python.
  - Kỹ năng mềm gắn cả ba vị trí; digital_mkt chưa có JD phát triển để đối chiếu.
  - Giữ quyết định 11/12 không đưa Kafka, Kubernetes, gRPC vào danh mục, dù mỗi kỹ năng có ở 2 JD
    phát triển. Go không có trong JD phát triển nên không thêm.
  - Nhận diện vị trí bằng luật (đường lui) chỉ so kỹ năng riêng của từng vị trí, vì kỹ năng dùng
    chung nhiều lên làm tin Data Analyst không còn nhận ra được.
  - Còn lại (tại 23/12): phần data_analyst và digital_mkt của v2 khi đủ JD phát triển; học liệu cho kỹ năng mới.
- 23/12/2026: Bộ JD commit lần đầu với 31 tin (backend 20, data_analyst 11):
  - Loại `data_analyst_01` (Business Analyst/ERP) và `data_analyst_04` (hoạch định vật tư) khỏi tập
    đánh giá trước khi gán nhãn, vì công việc chính không phải phân tích dữ liệu; cần hai tin thay thế.
  - Giữ `data_analyst_10` dù việc chính là lập kế hoạch sản xuất (sinh viên quyết định); ghi vào `notes`
    khi gán nhãn và nêu ở chương 3 nếu số đo bị lệch.
  - Ngoại lệ một lần với quy tắc không sửa `data/raw/`, làm trước commit đầu tiên: ẩn tên người liên
    hệ ở `backend_02` và cắt tham số theo dõi trong link của `backend_05`–`backend_11`,
    `data_analyst_12`. Không đổi nội dung yêu cầu công việc.
- 23/12/2026: Kỹ năng chỉ có trong dữ liệu đánh giá (JD 01–10, CV persona) không được thêm vào danh mục
  và không gán nhãn; ghi vào `notes` (HUONG_DAN mục 1, nguyên tắc 4). Lý do: giữ tập đánh giá độc lập.
  Hệ quả: chỉ số 1 chỉ đo trên kỹ năng thuộc danh mục, nên chương 3 phải báo kèm số kỹ năng ngoài danh
  mục đếm từ `notes` và nêu ở phần hạn chế (ví dụ Go ở `backend_10`).
- 26/12/2026: Soát 29 JD mới (chưa commit), bộ JD còn 51/60:
  - Loại 9 tin trước khi gán nhãn: trùng nội dung với tin đã có (`digital_mkt_08`, `digital_mkt_15`,
    `data_analyst_16`, `data_analyst_19`), sai nghề (`digital_mkt_06`, `data_analyst_15`, `data_analyst_17`,
    `data_analyst_18`), quá cấp bậc (`data_analyst_20`, đòi 4 năm). Lý do từng tin ở
    `data/jd_inbox/da_loai/LY_DO.txt`. Còn thiếu các số vừa loại.
  - Công cụ thu thập chặn tin trùng nội dung dù khác link hay khác công ty (chung từ 60% cụm 5 từ), vì
    tin trùng giữa tập đánh giá và tập phát triển làm số đo mất khách quan.
  - Hạn chế: 17 tin digital_mkt hiện có đều là tiếng Việt, chưa đạt tiêu chí trộn tiếng Anh (ADR 0001 mục 3.1).
- 26/12/2026: Danh mục kỹ năng v2, phần digital_mkt (AI nháp từ 9 JD phát triển 11–14, 16–20, sinh viên
  duyệt theo gợi ý; căn cứ từng dòng ở `data/gold/skills/de_xuat_v2_digital_mkt.csv`):
  - Thêm 11 kỹ năng (Chạy quảng cáo trực tuyến, Chỉ số quảng cáo, Shopee Ads, Zalo Ads, Lập kế hoạch nội
    dung, Viết kịch bản video, Quản trị fanpage và cộng đồng, CapCut, Nghiên cứu khách hàng, Phân tích đối
    thủ, Công cụ AI cho marketing); thêm cách viết cho 10 kỹ năng cũ. Danh mục có 128 kỹ năng: backend 66,
    data_analyst 38, digital_mkt 41.
  - AI đã đọc cả JD đánh giá digital_mkt 01–10 khi soát chất lượng cùng ngày; mọi kỹ năng thêm vào đều phải
    có trích dẫn từ JD phát triển.
  - Còn lại: phần data_analyst của v2 khi đủ JD phát triển; học liệu cho kỹ năng mới.
