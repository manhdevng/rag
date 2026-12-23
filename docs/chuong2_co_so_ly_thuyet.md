# Chương 2. Cơ sở lý thuyết, phân tích và thiết kế hệ thống

## 2.1. Tổng quan kiến trúc RAG và lựa chọn RAG thay vì fine-tuning

Retrieval-Augmented Generation (RAG) là kiến trúc kết hợp một bước truy xuất
(retrieval) trên một kho tri thức bên ngoài với một bước sinh văn bản
(generation) bằng mô hình ngôn ngữ lớn. Thay vì yêu cầu mô hình trả lời chỉ
dựa trên tham số đã học, hệ thống RAG truy xuất các đoạn tài liệu liên quan
đến truy vấn rồi đưa các đoạn đó vào ngữ cảnh của lời gọi mô hình, giúp câu
trả lời bám vào nguồn dữ liệu cụ thể thay vì chỉ dựa vào tri thức đã huấn
luyện sẵn. Tài liệu lộ trình công nghệ cho kỹ sư AI xếp RAG và fine-tuning là
hai hướng thích nghi mô hình ngôn ngữ cho một miền ứng dụng cụ thể, đồng thời
đối chiếu rõ trường hợp nên dùng hướng nào: fine-tuning phù hợp khi cần thay
đổi hành vi hoặc văn phong của mô hình một cách ổn định và có ngân sách để
huấn luyện lại tham số, còn RAG phù hợp khi tri thức cần dùng thay đổi
thường xuyên, cần dẫn nguồn kiểm chứng được, và không có điều kiện huấn
luyện mô hình riêng [1].

Đồ án này buộc phải chọn RAG, vì hai ràng buộc không thể thương lượng đã nêu
trong phạm vi dự án. Thứ nhất, CLAUDE.md quy định rõ trong mục phạm vi
"KHÔNG LÀM": không huấn luyện hay tinh chỉnh mô hình ngôn ngữ. Ràng buộc này
tự nó đã loại bỏ fine-tuning khỏi các lựa chọn khả thi, bất kể fine-tuning có
phù hợp về mặt kỹ thuật hay không. Thứ hai, sản phẩm được triển khai trên
Streamlit Community Cloud với trần RAM khoảng 2,7GB. Mức RAM này không đủ để
tự host một mô hình ngôn ngữ cỡ vừa trở lên, dù là để suy luận (inference)
đơn thuần chứ chưa nói đến huấn luyện hay tinh chỉnh; cũng theo đó, hệ thống
không tự host embedding model mà gọi mô hình này qua API, và không có bước
xếp hạng lại (reranker).

Vì mô hình ngôn ngữ được gọi qua API thay vì tự host, một phần dữ liệu người
dùng (nội dung CV, mô tả công việc) sẽ được gửi ra ngoài tới nhà cung cấp.
Với nhà cung cấp Google (LLM_PROVIDER=google đang dùng mặc định trong
career_rag/config.py), điều khoản dịch vụ bổ sung của Gemini API quy định
các điều kiện sử dụng dữ liệu riêng cho API [6], và tài liệu chính sách ghi
log dữ liệu của Gemini API nêu rõ sự khác biệt giữa tier miễn phí và tier trả
phí về việc dữ liệu có được dùng để cải thiện sản phẩm hay không [7]. Đây là
yếu tố cần cân nhắc khi chọn tier sử dụng, nhưng không làm thay đổi lựa chọn
kiến trúc RAG ở trên, bởi việc tự host mô hình để tránh gửi dữ liệu ra ngoài
vẫn không khả thi trong giới hạn RAM đã nêu.

Tóm lại, lựa chọn RAG trong đồ án này không xuất phát từ việc so sánh ưu thế
kỹ thuật giữa RAG và fine-tuning trong trường hợp tổng quát, mà xuất phát từ
hai ràng buộc cụ thể của dự án: không được phép huấn luyện/tinh chỉnh mô hình,
và hạ tầng triển khai không đủ tài nguyên để tự host mô hình. RAG là hướng
duy nhất còn lại cho phép hệ thống vừa gọi mô hình ngôn ngữ qua API, vừa đưa
được tri thức miền ứng dụng (kỹ năng, lộ trình học, nguồn tham khảo) vào quá
trình sinh câu trả lời mà không cần thay đổi tham số mô hình.

## 2.2. Các hướng tiếp cận trích xuất kỹ năng trong tài liệu

Trích xuất kỹ năng (skill extraction) từ văn bản CV và mô tả công việc là
bước đầu vào cho so khớp CV–JD. Tài liệu hiện có cho thấy ba hướng tiếp cận
chính, khác nhau ở chỗ có cần dữ liệu huấn luyện riêng hay không.

Hướng thứ nhất là rule-based/keyword matching: xác định kỹ năng bằng cách so
khớp văn bản với một danh sách từ khóa hoặc mẫu biểu thức chính quy (regex)
đã định nghĩa trước, kết hợp công cụ xử lý ngôn ngữ tự nhiên truyền thống như
spaCy để nhận dạng mẫu cú pháp. Hướng này không cần dữ liệu gán nhãn, triển
khai nhanh, nhưng JobMatchAI ghi nhận precision đạt 0,94 trong khi recall chỉ
đạt 0,12 khi dùng tổ hợp regex và pattern của spaCy để trích kỹ năng [4]. Con
số này cho thấy rõ đánh đổi của hướng rule-based: những kỹ năng khớp đúng mẫu
đã định nghĩa thì được nhận diện chính xác, nhưng phần lớn kỹ năng diễn đạt
theo cách khác với mẫu đã liệt kê bị bỏ sót, khiến recall rất thấp.

Hướng thứ hai là huấn luyện hoặc tinh chỉnh một mô hình nhận dạng thực thể
có tên (NER) chuyên biệt cho kỹ năng. Model card của DistilBERT resume NER
v1 trên HuggingFace tự báo cáo F1 khoảng 0,97 trên một tập kiểm thử riêng
[5]. Số liệu này do chính nơi công bố mô hình tự đo trên tập dữ liệu không
công khai, nên không có cơ sở để đối chiếu độc lập hay suy rộng sang dữ liệu
CV tiếng Việt của đồ án. Quan trọng hơn, hướng này đòi hỏi huấn luyện hoặc
tinh chỉnh một mô hình riêng cho tác vụ, điều mà CLAUDE.md đã loại khỏi phạm
vi đồ án, nên hướng này không được xem xét để triển khai dù số liệu tự báo
cáo có vẻ khả quan.

Hướng thứ ba là dùng mô hình ngôn ngữ lớn tổng quát thông qua prompt, không
huấn luyện thêm. Skill-LLM khảo sát việc tái sử dụng các mô hình ngôn ngữ
tổng quát cho tác vụ trích xuất kỹ năng bằng cách thiết kế prompt phù hợp,
thay vì huấn luyện một mô hình chuyên biệt [3]. Hướng này phù hợp với ràng
buộc của đồ án vì không cần huấn luyện, và có thể triển khai bằng cách gọi
mô hình ngôn ngữ đã có qua career_rag/llm.py.

Trong code của đồ án, career_rag/extraction/jd_parser.py áp dụng hướng
rule-based cho bước tách cấu trúc JD. Module này tách JD thành các mục
required, preferred, other_sections và untitled. Một dòng được nhận là tiêu
đề khi kết thúc bằng dấu ":", là markdown heading bắt đầu bằng "#", hoặc là
dòng toàn chữ hoa từ hai từ trở lên. Ngoài ra, một dòng ngắn đứng riêng,
không có gạch đầu dòng, không kết thúc bằng dấu câu, và chỉ gồm cụm tiêu đề
đã biết ("Yêu cầu", "Ưu tiên", "Mô tả công việc", "Quyền lợi"...) cộng vài
từ đệm cũng được nhận là tiêu đề dù không có dấu ":". Dòng nội dung có từ
khóa nhưng có thêm từ khác, ví dụ "Ưu tiên ứng viên biết Docker", không bị
nhận là tiêu đề. Tiêu đề được phân loại bằng danh sách từ khóa cố định
(_REQUIRED_KEYWORDS, _PREFERRED_KEYWORDS). Đây là bước tách cấu trúc văn
bản, không phải trích xuất thực thể kỹ năng, và module không gọi LLM. Hạn
chế đã biết của jd_parser.py cùng bản chất với hạn chế của hướng rule-based
nêu trên: một JD không có tiêu đề rõ ràng sẽ rơi toàn bộ vào untitled, và
một tiêu đề không khớp danh sách từ khóa sẽ được giữ nguyên tên trong
other_sections thay vì được phân loại đúng. Khâu sau
(career_rag/extraction/jd_requirements.py) giảm một phần hạn chế này: JD
không có tiêu đề nào thì mọi dòng được coi là mục yêu cầu, kèm cảnh báo; mục
có tiêu đề lạ chỉ được đọc nếu tiêu đề khớp danh sách từ khóa của mục mô tả
công việc, còn không thì bị bỏ qua.

Việc trích xuất kỹ năng theo đúng nghĩa (nhận diện tên kỹ năng trong văn
bản) được đồ án triển khai ở career_rag/extraction/skill_extractor.py, theo
hướng thứ ba đã nêu: dùng mô hình ngôn ngữ tổng quát qua prompt, không huấn
luyện thêm [3]. Luồng ứng dụng gọi hàm extract_jd_skills() của module này
thông qua career_rag/extraction/jd_requirements.py. Hàm nhận các dòng JD đã
đánh số và gắn tên mục, rồi gọi mô hình một lần cho cả JD qua
llm.invoke_structured(). Hàm này dùng cơ chế Structured Output của LangChain
(model.with_structured_output(schema)) với schema Pydantic JDSkillList; mỗi
phần tử gồm tên kỹ năng, số dòng, mức (required/preferred) và loại
(tool/other). Cách làm này ép mô hình trả về đúng JSON theo schema đã khai
báo, thay vì trả văn bản tự do rồi phải tự viết logic phân tích cú pháp
(parse) kết quả. roadmap.sh liệt kê Structured Output/Function Calling như
một kỹ thuật tiêu chuẩn khi tích hợp mô hình ngôn ngữ vào một pipeline xử lý
có cấu trúc đầu ra xác định [1]. Hàm extract_skills() bản đầu, trả về danh
sách tên kỹ năng thô theo schema SkillList, vẫn còn trong module để tương
thích nhưng luồng ứng dụng không còn gọi tới.

Kết quả mô hình trả về chỉ là đề xuất. jd_requirements.py kiểm tra tên kỹ
năng có xuất hiện nguyên văn trong dòng JD hay không, quyết định mức bằng
luật từ giảm nhẹ khi mâu thuẫn với mô hình, rồi chuẩn hóa tên về danh mục kỹ
năng bằng career_rag/matching/normalizer.py. Việc so khớp với CV do các bộ
phân loại minh chứng trong career_rag/matching/ đảm nhận. Chi tiết các bước
này được mô tả ở mục 2.5.2 và mục 2.5.4.

## 2.3. Kiến trúc so khớp CV–JD dựa trên embedding và RAG trong tài liệu

Một hướng kiến trúc được mô tả trong tài liệu gần đây cho bài toán so khớp
CV–JD là kết hợp truy xuất dày đặc nhiều giai đoạn (multi-stage dense
retrieval) với bước xếp hạng lại (reranking) và một bước sinh văn bản bằng
RAG. Synapse mô tả một pipeline theo hướng này: embedding CV và JD vào cùng
một không gian vector, truy xuất các ứng viên liên quan bằng tìm kiếm tương
đồng, xếp hạng lại kết quả truy xuất qua nhiều giai đoạn, rồi dùng RAG để
sinh phần giải thích hoặc kết quả so khớp cuối cùng [2]. Lộ trình công nghệ
kỹ sư AI cũng mô tả khái quát kiến trúc chuẩn gồm vector database để lưu
embedding và bước truy xuất làm nền cho sinh văn bản có dẫn nguồn [1].

Mô tả trên phản ánh hướng tiếp cận được ghi nhận trong tài liệu, không phải
mô tả hệ thống của đồ án. Hệ thống đã triển khai khác hướng này ở hai điểm.
Thứ nhất, career_rag/matching/ không so khớp CV–JD bằng embedding: kỹ năng
được chuẩn hóa bằng tra bảng danh mục, rồi minh chứng trong CV được phân
loại bằng luật hoặc bằng mô hình ngôn ngữ. Thứ hai, embedding và truy xuất
trong career_rag/rag/ chỉ dùng cho kho học liệu: học liệu được nhúng qua API
và lưu trong ChromaDB (khi chạy trên máy) hoặc Postgres có pgvector trên Supabase
(khi deploy), rồi truy xuất theo độ tương đồng cosine có lọc theo
siêu dữ liệu. Code hiện không có bước xếp hạng lại. Thiết kế cụ thể của hai
package được trình bày ở mục 2.5.2.

## 2.4. Khung đánh giá hệ thống RAG

Tài liệu lộ trình công nghệ kỹ sư AI phân loại việc đánh giá hệ thống AI tạo
sinh thành ba nhóm: deterministic evals (đo bằng chỉ số xác định như
precision, recall, F1 so với nhãn tham chiếu), model-based evals (dùng một
mô hình khác, hoặc một framework đánh giá như RAGAS, để chấm điểm các khía
cạnh như độ trung thực với nguồn truy xuất hay mức liên quan của câu trả
lời), và human evals (người đánh giá trực tiếp chất lượng đầu ra) [1].

Kế hoạch đánh giá của đồ án, dự kiến thực hiện ở tuần 11, dự định áp dụng cả
ba nhóm trên: đo Precision/Recall/F1 của kết quả so khớp kỹ năng đối chiếu
với nhãn vàng trong data/gold/, chạy các chỉ số theo khung RAGAS cho phần
sinh văn bản có truy xuất, và so sánh chất lượng câu trả lời giữa cấu hình
có RAG và không RAG. Đây là kế hoạch đo, chưa phải kết quả. Tại thời điểm
viết, thư mục evaluation/results/ không chứa file nào, nên chưa có số liệu
Precision/Recall/F1, chưa có số liệu RAGAS, và chưa có kết quả so sánh
có/không RAG nào để trích dẫn ở đây. Mọi số liệu cụ thể cho các phép đo này
sẽ được bổ sung sau khi đo xong, tại chương 3.

## 2.5. Thiết kế hệ thống đã triển khai tới hiện tại

Mục này mô tả thiết kế của ứng dụng theo mã nguồn trong career_rag/, app.py và
scripts/ tại thời điểm viết (cập nhật 14/12/2026). Nội dung dựa trên việc đọc trực tiếp mã
nguồn, không dựa trên thiết kế dự kiến. Chỗ nào code chưa làm thì được ghi rõ là
chưa làm hoặc dự kiến. Sơ đồ Use Case và sơ đồ hoạt động dùng ký pháp UML [8].

Cần phân biệt hai trạng thái. Về mã nguồn, cả bốn nhóm extraction, matching, rag,
generation và lớp giao diện đã có code và có test tự động trong thư mục tests/. Về dữ liệu,
tại thời điểm viết đã có danh mục kỹ năng bản đầu (data/processed/skill_taxonomy.csv)
và 147 học liệu trong ba tệp data/raw/learning/ (backend, data_analyst, digital_mkt).
Kho học liệu đã được nạp đủ 147 bản ghi, cả trên ChromaDB ở máy lẫn trên Supabase
(mục 2.5.2), nên nhánh có RAG đã chạy thử trên học liệu thật. Thư mục data/raw/jd/
vẫn chưa có JD nào, và bảng kỹ năng gần data/gold/skills/related_skills.csv mới có
dòng tiêu đề. Mục này không đưa số liệu đánh giá nào, vì chưa có phép đo chính thức
(xem mục 2.4).

### 2.5.1. Tác nhân và chức năng

Ứng dụng có một tác nhân duy nhất là người dùng cá nhân: người đưa CV của chính
mình vào để đối chiếu với một mô tả công việc mình quan tâm. Ứng dụng không có tác
nhân nhà tuyển dụng, không có chức năng xếp hạng nhiều ứng viên, không có đăng
nhập hay phân quyền. Mỗi phiên làm việc chỉ xử lý một CV và một JD. Màn hình kết
quả ghi rõ mức phù hợp "chỉ để bạn tự tham khảo", không phải điểm tuyển dụng và
không dự đoán kết quả ứng tuyển (hằng FIT_DISCLAIMER trong career_rag/ui/display.py).

Hình 2.1 trình bày sơ đồ Use Case của ứng dụng; quan hệ «include» chỉ bước luôn
được thực hiện bên trong một chức năng, quan hệ «extend» chỉ bước tùy chọn.

```mermaid
flowchart LR
    ND["«actor»<br/>Người dùng cá nhân"]

    subgraph HT["Ứng dụng hỗ trợ ứng tuyển và phát triển nghề nghiệp"]
        UC1(["Nhập CV: tải PDF có lớp chữ hoặc dán văn bản"])
        UC2(["Chọn vị trí ứng tuyển<br/>hoặc để ứng dụng tự nhận diện"])
        UC3(["Nhập JD: dán văn bản<br/>hoặc dán link tin tuyển dụng"])
        UC3a(["Chọn JD mẫu của tập phát triển"])
        UC4(["Phân tích CV với JD"])
        UC4a(["Trích yêu cầu kỹ năng từ JD"])
        UC4b(["Phân loại minh chứng trong CV"])
        UC5(["Xem mức phù hợp và bảng khoảng cách kỹ năng"])
        UC6(["Xác nhận kỹ năng đã có nhưng CV chưa ghi"])
        UC7(["Lập lộ trình học"])
        UC7a(["Truy xuất học liệu và dẫn nguồn (RAG)"])
        UC8(["Nhận gợi ý sửa CV"])
        UC9(["Phỏng vấn mô phỏng bằng văn bản"])
        UC9a(["Gắn học liệu tham khảo cho câu hỏi"])
        UC9b(["Đưa kỹ năng cần củng cố vào lộ trình"])
        UC11(["Hỏi thêm về kết quả phân tích"])
        UC10(["Bắt đầu cuộc trò chuyện mới<br/>(xóa dữ liệu phiên)"])
    end

    ND --- UC1
    ND --- UC2
    ND --- UC3
    ND --- UC4
    ND --- UC5
    ND --- UC6
    ND --- UC7
    ND --- UC8
    ND --- UC9
    ND --- UC10
    ND --- UC11

    UC3a -.->|"«extend»"| UC3
    UC4 -.->|"«include»"| UC4a
    UC4 -.->|"«include»"| UC4b
    UC7a -.->|"«extend»"| UC7
    UC9a -.->|"«extend»"| UC9
    UC9b -.->|"«extend»"| UC9
```

*Hình 2.1. Sơ đồ Use Case của ứng dụng (một tác nhân là người dùng cá nhân).*

Ứng dụng có hai trang gọi cùng các hàm xử lý, chỉ khác cách trình bày. Trang
"Trò chuyện" (views/chat.py, trang mặc định) dẫn người dùng qua các chức năng
trong một khung hội thoại. Trang "Từng bước" (views/form.py) giữ giao diện biểu mẫu,
và các chức năng trong Hình 2.1 khớp với bốn bước của trang này: (1) nhập CV, chọn vị trí, nhập JD rồi bấm "Phân tích"; (2) xem mức phù hợp
và bảng kỹ năng theo ba nhãn minh chứng; (3) tích chọn kỹ năng đã có; (4) ba thẻ
"Lộ trình học", "Gợi ý sửa CV" và "Phỏng vấn mô phỏng". Ô chọn JD mẫu chỉ hiện khi
thư mục data/raw/jd/ có JD của tập phát triển (số thứ tự 11–20); JD tập đánh giá
(01–10) bị bỏ qua theo tên tệp và không bao giờ được mở (career_rag/ui/service.py).

Hai việc không thuộc sơ đồ vì không do người dùng thực hiện trên giao diện. Thứ nhất,
dựng danh mục kỹ năng (scripts/build_skill_taxonomy.py) và nạp kho học liệu
(scripts/ingest_learning.py) là bước chuẩn bị chạy ngoài ứng dụng. Thứ hai, chức
năng "gợi ý hướng phát triển nghề nghiệp" (mốc 1–2 năm tiếp theo ghi trong ADR 0001
mục 2) có trong danh sách LÀM nhưng code hiện chưa có module nào thực hiện; đây là
phần chưa làm (dự kiến ở mục 2.5.7). Các chức năng UC2 (tự nhận diện vị trí), UC3
(dán link), UC9b và UC11 được bổ sung sau thiết kế ban đầu và được mô tả ở mục
2.5.6.

### 2.5.2. Kiến trúc tổng thể

Mã nguồn chia thành lớp giao diện, một khâu điều phối và bốn nhóm xử lý. Mọi lời
gọi mô hình ngôn ngữ và embedding đi qua một module duy nhất là career_rag/llm.py.
Hình 2.2 cho thấy các thành phần và chiều phụ thuộc giữa chúng.

```mermaid
flowchart TB
    subgraph GD["Lớp giao diện"]
        APP["app.py, views/<br/>Streamlit, hai trang, trạng thái phiên"]
        UIS["ui/service.py<br/>nạp tài nguyên, phân tích có đường lui"]
        UID["ui/display.py<br/>hàm hiển thị thuần"]
        CHF["ui/chat_flow.py<br/>máy trạng thái trang Trò chuyện"]
        ACC["ui/access.py<br/>cổng mật khẩu chung"]
    end

    PIPE["pipeline.py<br/>điều phối phần phân tích CV–JD"]

    subgraph EX["extraction"]
        CVX["cv_extractor.py<br/>đọc PDF bằng PyMuPDF"]
        JDP["jd_parser.py<br/>tách mục JD bằng quy tắc"]
        SKX["skill_extractor.py<br/>trích kỹ năng JD bằng mô hình"]
        JDR["jd_requirements.py<br/>kiểm tra, gắn mức, chuẩn hóa"]
        JRU["jd_rules.py<br/>trích kỹ năng JD bằng luật"]
        JDF["jd_fetch.py<br/>lấy JD từ một link"]
        POS["position_detect.py<br/>nhận diện vị trí"]
    end

    subgraph MA["matching"]
        NOR["normalizer.py<br/>tra danh mục kỹ năng"]
        EVL["evidence_llm.py<br/>minh chứng bằng mô hình"]
        EVR["evidence_rules.py<br/>minh chứng bằng luật"]
        GAP["gap.py<br/>mức phù hợp, bảng khoảng cách"]
    end

    subgraph RG["rag"]
        STO["store.py<br/>mở kho theo KB_BACKEND"]
        SUP["supabase_store.py<br/>Postgres + pgvector qua REST"]
        RET["retriever.py<br/>truy xuất có lọc siêu dữ liệu"]
        CIT["citations.py<br/>tách và so khớp URL"]
        WEB["web_search.py<br/>tìm web, mặc định tắt"]
        GAPS["kb_gaps.py<br/>ghi kỹ năng thiếu học liệu"]
    end

    subgraph GE["generation"]
        LP["learning_path.py<br/>lộ trình học"]
        CVS["cv_suggestions.py<br/>gợi ý sửa CV"]
        MI["mock_interview.py<br/>phỏng vấn mô phỏng"]
        CA["chat_answer.py<br/>trả lời câu hỏi thêm"]
    end

    LLM["llm.py<br/>điểm gọi mô hình duy nhất, cache"]
    API[("API nhà cung cấp<br/>google hoặc openai")]
    DATA[("Dữ liệu: skill_taxonomy.csv,<br/>related_skills.csv, kho Chroma")]
    SB[("Supabase: bảng learning_resources,<br/>chỉ học liệu công khai")]

    APP --> UIS
    APP --> UID
    APP --> GE
    APP --> CHF
    APP --> ACC
    APP --> JDF
    UIS --> POS
    UIS --> JRU
    UIS --> PIPE
    PIPE --> CVX
    PIPE --> JDR
    JDR --> JDP
    JDR --> SKX
    JDR --> NOR
    PIPE --> EVL
    PIPE --> EVR
    PIPE --> GAP
    LP --> RET
    MI --> RET
    CA --> RET
    LP --> WEB
    APP --> GAPS
    JDF --> LLM
    POS --> LLM
    LP --> CIT
    CVS --> CIT
    MI --> CIT
    RET --> STO
    STO --> LLM
    SKX --> LLM
    EVL --> LLM
    GE --> LLM
    RET --> LLM
    LLM --> API
    NOR --> DATA
    STO --> DATA
    STO --> SUP
    SUP --> SB
```

*Hình 2.2. Kiến trúc tổng thể theo module của mã nguồn hiện tại. Các module của
chức năng bổ sung được mô tả ở mục 2.5.6.*

**Lớp giao diện.** app.py dựng khung chung (giao diện, cổng mật khẩu chung, thanh
bên) và hai trang trong thư mục views/; giao diện chỉ vẽ và giữ trạng thái trong
st.session_state. career_rag/ui/service.py nạp danh mục kỹ năng, bảng kỹ năng gần
và kho học liệu, đồng thời chạy phần phân tích có đường lui (mô tả ở mục 2.5.3).
career_rag/ui/display.py gồm các hàm thuần biến kết quả thành chuỗi Markdown hoặc
bảng; module này không tạo link nào, mọi link hiển thị lấy từ danh sách nguồn do
nhóm generation trả về. Hai module trong career_rag/ui/ không import streamlit nên
kiểm thử được bằng pytest.

**Khâu điều phối (career_rag/pipeline.py).** Hàm analyze() chỉ làm phần phân tích:
đọc CV, trích yêu cầu JD, phân loại minh chứng, lập bảng khoảng cách. Ba chức năng
sinh nội dung không nằm trong analyze(); giao diện gọi riêng từng chức năng khi
người dùng bấm nút, nên người dùng chỉ tốn lượt gọi mô hình cho chức năng mình cần.

**Lớp cấu hình và gọi mô hình.** career_rag/config.py đọc .env. LLM_PROVIDER chọn
"google" (mặc định, model gemini-2.5-flash) hoặc "openai" (model gpt-4o-mini).
Embedding luôn dùng Google (models/gemini-embedding-001) bất kể LLM_PROVIDER. Nhiệt
độ sinh đọc từ LLM_TEMPERATURE, mặc định 0. career_rag/llm.py cung cấp hàm
invoke_structured() dùng chung cho mọi tác vụ cần đầu ra có cấu trúc: hàm gọi
with_structured_output() của LangChain với một schema Pydantic, như đã nêu ở mục
2.2 [1]. Khóa cache gồm nhà cung cấp, tên model, nhiệt độ, tên schema và prompt.
Mỗi prompt sinh nội dung mang một chuỗi phiên bản (ví dụ "evidence-v3",
"learning-path-v2"), nên đổi prompt thì cache cũ không còn được dùng.

**Nhóm extraction.** cv_extractor.py đọc văn bản theo trang từ PDF bằng PyMuPDF,
nhận cả đường dẫn và nội dung dạng bytes; module không làm OCR. jd_parser.py tách
JD thành mục yêu cầu, ưu tiên, các mục có tiêu đề khác và phần không tiêu đề bằng
quy tắc. jd_requirements.py là khâu biến JD thành danh sách yêu cầu kỹ năng chuẩn:
chọn dòng từ mục yêu cầu, mục ưu tiên và mục mô tả công việc (mục quyền lợi bị bỏ),
gọi skill_extractor.extract_jd_skills() một lần cho cả JD, kiểm tra kết quả, gắn
mức bắt buộc hoặc ưu tiên theo luật từ giảm nhẹ ("ưu tiên", "lợi thế", "a plus"…),
chuẩn hóa về tên chuẩn và nhận diện nhóm "chọn một" dạng "A, B hoặc C" trong cùng
một dòng. Hàm extract_skills() cũ (trích danh sách kỹ năng thô, mô tả ở mục 2.2)
vẫn còn trong code nhưng luồng của ứng dụng không gọi tới.

**Nhóm matching.** normalizer.py tra danh mục kỹ năng theo khóa so khớp tất định
(chuẩn hóa Unicode, không phân biệt hoa thường, giữ nguyên các ký tự "#", "+", "."
để "C#", "C++" và "C" không bị gộp); cách viết chưa có trong danh mục trả về rỗng,
không đoán gần đúng. Có hai bộ phân loại minh chứng cùng một giao diện
EvidenceClassifier, mỗi yêu cầu nhận một trong ba nhãn: evidenced (có minh chứng),
partial (mới liệt kê hoặc chỉ có kỹ năng gần), missing (chưa thấy trong CV).
evidence_llm.py gọi mô hình một lần cho cả cặp CV–JD; evidence_rules.py dùng luật
trên các mục của CV (cv_sections.py) và không gọi mạng. gap.py tính mức phù hợp:

    mức phù hợp = Σ (trọng số mức × điểm minh chứng) / Σ trọng số mức

với trọng số 2 cho yêu cầu bắt buộc, 1 cho yêu cầu ưu tiên, và điểm minh chứng
1; 0,5; 0 cho ba nhãn evidenced, partial, missing. Mỗi nhóm "chọn một" tính là một
đơn vị, lấy thành viên có minh chứng tốt nhất. Theo chú thích trong code, các trọng
số này là lựa chọn đơn giản, không được hiệu chỉnh trên dữ liệu. Mỗi dòng của bảng
khoảng cách ghi số điểm nó đóng góp, nên người dùng thấy được từng kỹ năng ảnh
hưởng tới mức phù hợp ra sao.

**Nhóm rag.** learning_io.py đọc và kiểm tra tệp học liệu data/raw/learning/<mã vị
trí>.csv theo các cột của ADR 0001 mục 3.4, chuẩn hóa cột kỹ năng về tên chuẩn.
store.py lưu học liệu vào ChromaDB tại data/kb/chroma: vector được tính qua
llm.embed_texts() rồi đưa vào kho, collection được mở với embedding_function=None
để không dùng hàm nhúng mặc định của Chroma, telemetry được tắt. Mỗi kỹ năng của
một học liệu được ghi thành một khóa boolean "skill:<tên chuẩn>" trong siêu dữ liệu.
retriever.py truy xuất theo độ tương đồng cosine và lọc ngay trong truy vấn Chroma
theo vị trí, kỹ năng, mức độ và ngôn ngữ; kết quả không trùng URL, không có tài liệu
khớp thì trả danh sách rỗng. Hàm retrieve_context() có cờ use_rag; khi tắt, không
truy xuất gì và đầu ra ghi rõ không có nguồn. citations.py tách URL trong văn bản
và so với tập URL được phép.

Kho học liệu có hai nơi đặt, chọn bằng biến KB_BACKEND (ADR 0005). Giá trị "chroma"
dùng ChromaDB như trên, cho chạy trên máy và cho test. Giá trị "supabase" dùng bảng
learning_resources trên Postgres của Supabase, với cột vector(3072) của pgvector, và
một hàm SQL match_learning_resources tìm theo khoảng cách cosine sau khi lọc theo vị
trí, mức độ, ngôn ngữ và kỹ năng. Lý do có lựa chọn thứ hai là thư mục data/kb/chroma
nằm trong .gitignore và ổ đĩa của Streamlit Community Cloud bị xóa mỗi lần ứng dụng
khởi động lại, nên bản deploy không giữ được kho Chroma. supabase_store.py gọi REST
API của Supabase bằng httpx, không thêm thư viện mới, và cung cấp đúng các phương
thức collection mà store.py và retriever.py đang dùng; bộ lọc kiểu Chroma được dịch
sang điều kiện của REST API. Nhờ vậy phần còn lại của code không phụ thuộc nơi đặt
kho. Vì vector có 3072 chiều, vượt giới hạn 2000 chiều của chỉ mục HNSW trong
pgvector, hàm tìm kiếm quét tuần tự; với khoảng 150 bản ghi, cách này đủ nhanh.
Phân quyền dùng Row Level Security: ứng dụng chỉ dùng khóa publishable nên chỉ đọc
được, còn khóa secret để ghi chỉ dùng trong script nạp kho chạy trên máy và không đặt
trong cấu hình của bản deploy. Bảng chỉ chứa học liệu công khai; CV và mọi dữ liệu
người dùng không được ghi lên Supabase. Khi so trên cùng các truy vấn có lọc, năm kết
quả đầu của hai nơi đặt kho trùng nhau, điểm tương đồng lệch nhau không quá khoảng
10⁻⁶.

Để giảm độ trễ khi kho nằm xa (máy chủ Supabase đặt ở Mumbai), retriever.py có hai
điều chỉnh. Thứ nhất, vòng lặp truy xuất dừng ngay khi kho trả về ít bản ghi hơn số
đã xin, tức là không còn gì để lấy thêm. Thứ hai, hàm map_parallel() cho phép truy
xuất cho nhiều kỹ năng cùng lúc (tối đa 6 luồng) mà vẫn giữ thứ tự kết quả; lộ trình
học và phần gắn học liệu cho câu hỏi phỏng vấn dùng hàm này. Số bản ghi của kho được
nhớ trong 5 phút để không phải hỏi lại mỗi lần. Theo ghi chép trong ADR 0005, phần
truy xuất cho 8 kỹ năng (k = 3) giảm từ khoảng 43 giây xuống khoảng 3 giây; đây là số đo thủ
công trên máy phát triển, không phải phép đo chính thức.

**Nhóm generation.** Ba module learning_path.py, cv_suggestions.py và
mock_interview.py cùng một cách chia việc: code quyết định khung (kỹ năng nào được
xét, thứ tự, nguồn nào được phép), mô hình chỉ viết câu chữ, sau đó code hậu kiểm
đầu ra. Chi tiết ở mục 2.5.4.

### 2.5.3. Sơ đồ hoạt động của luồng chính

Luồng chính gồm hai giai đoạn. Giai đoạn phân tích chạy khi người dùng bấm
"Phân tích". Giai đoạn sinh nội dung chạy riêng cho từng thẻ khi người dùng yêu
cầu. Hình 2.3 trình bày giai đoạn phân tích theo đúng thứ tự kiểm tra trong
service.run_analysis() và pipeline.analyze().

```mermaid
flowchart TD
    A(["Người dùng nhập CV, chọn vị trí, nhập JD, bấm Phân tích"]) --> C{"JD rỗng hoặc<br/>vị trí không có<br/>trong danh mục?"}
    C -- "Có" --> E2["Báo lỗi tiếng Việt"]
    C -- "Không" --> D["Đọc CV trong bộ nhớ:<br/>PDF dạng bytes hoặc văn bản dán"]
    D --> D1{"PDF mở được và<br/>có lớp chữ?"}
    D1 -- "Không" --> E3["Báo lỗi: PDF hỏng, hoặc CV dạng ảnh/scan ngoài phạm vi"]
    D1 -- "Có" --> F["Tách mục JD bằng quy tắc,<br/>chọn dòng yêu cầu, ưu tiên, mô tả"]
    F --> B{"Có khóa API<br/>của mô hình?"}
    B -- "Có" --> G["Một lần gọi mô hình:<br/>trích kỹ năng theo dòng JD"]
    G --> G1{"Lời gọi mô hình<br/>bị lỗi?"}
    G1 -- "Không" --> H
    B -- "Không" --> GR["Trích bằng bộ luật: dò tên chuẩn và alias<br/>của danh mục trong từng dòng (jd_rules.py)"]
    G1 -- "Có" --> GR
    GR --> HR["Cùng khâu kiểm tra, gắn mức, chuẩn hóa như bên dưới;<br/>phân loại minh chứng bằng bộ luật, ghi rõ trên màn hình"]
    HR --> K
    H["Code kiểm tra: tên phải có nguyên văn trong JD,<br/>gắn mức theo luật từ giảm nhẹ, chuẩn hóa theo danh mục"]
    H --> I["Một lần gọi mô hình:<br/>phân loại minh chứng cho mọi yêu cầu"]
    I --> I1{"Lời gọi mô hình<br/>bị lỗi?"}
    I1 -- "Có" --> I2["Chạy lại bằng bộ luật,<br/>dùng lại kết quả trích JD, ghi rõ trên màn hình"]
    I1 -- "Không" --> J["Code kiểm tra quote có thật trong CV;<br/>không có thì hạ nhãn xuống missing"]
    I2 --> K
    J --> K["Lập bảng khoảng cách và tính mức phù hợp"]
    K --> L["Hiển thị mức phù hợp kèm lời nhắc chỉ để tự tham khảo,<br/>bảng kỹ năng theo ba nhãn, các cảnh báo"]
    L --> M["Người dùng tích kỹ năng đã có nhưng CV chưa thể hiện"]
    M --> N(["Chuyển sang giai đoạn sinh nội dung"])
```

*Hình 2.3. Sơ đồ hoạt động của giai đoạn phân tích CV với JD.*

Hai điểm trong Hình 2.3 cần lưu ý. Thứ nhất, bước trích yêu cầu JD có đường lui
bằng luật (career_rag/extraction/jd_rules.py): thiếu khóa API, hoặc lời gọi mô hình
ở bước này lỗi, thì ứng dụng dò tên chuẩn và alias của các kỹ năng thuộc vị trí
trong từng dòng JD đã chọn. Kết quả có cùng dạng với đầu ra của mô hình, nên đi qua
cùng khâu kiểm tra tên, gắn mức theo luật từ giảm nhẹ, nhận nhóm "chọn một" và chuẩn
hóa. Khi đó bước phân loại minh chứng cũng dùng bộ luật, vì mô hình không dùng được.
Bộ trích bằng luật có giới hạn: chỉ nhận ra kỹ năng đã có trong danh mục, nên kỹ
năng JD nhắc tới mà danh mục chưa có bị bỏ sót; và một mệnh đề có từ giảm nhẹ thì
mọi kỹ năng trong mệnh đề đều thành ưu tiên. Màn hình ghi rõ hai giới hạn này.
Thứ hai, bước phân loại minh chứng có đường lui: lỗi xảy ra sau khi đã trích xong
JD thì ứng dụng chạy lại bằng bộ luật evidence_rules.py, không gọi mô hình thêm, và
hiện thông báo cho người dùng biết bộ phân loại đang dùng.

Hình 2.4 trình bày giai đoạn sinh nội dung. Ba thẻ độc lập với nhau; người dùng có
thể dùng thẻ nào trước cũng được.

```mermaid
flowchart TD
    S(["Có bảng khoảng cách và danh sách kỹ năng đã xác nhận"]) --> T{"Người dùng chọn thẻ"}

    T -- "Lộ trình học" --> P1{"Bật RAG?"}
    P1 -- "Có" --> P2{"Có khóa embedding và<br/>kho học liệu đã nạp?"}
    P2 -- "Không" --> PE["Báo lỗi: kho chưa sẵn sàng"]
    P2 -- "Có" --> P3["Code chọn kỹ năng missing/partial, bỏ kỹ năng<br/>và nhóm chọn một đã được xác nhận,<br/>xếp thứ tự, kéo kỹ năng tiên quyết lên trước"]
    P1 -- "Không" --> P3n["Code chọn và xếp kỹ năng như trên,<br/>không truy xuất"]
    P3 --> P4["Truy xuất tối đa 3 học liệu mỗi kỹ năng,<br/>lọc theo vị trí và kỹ năng, gán mã TL1, TL2..."]
    P4 --> P5["Một lần gọi mô hình: prompt có mã, tên, tóm tắt,<br/>không có link và không có nội dung CV"]
    P3n --> P5n["Một lần gọi mô hình với cùng quy tắc prompt,<br/>không có học liệu"]
    P5 --> P6["Code hậu kiểm: loại mã ngoài ngữ cảnh hoặc của kỹ năng khác,<br/>xóa URL mô hình tự viết, loại kỹ năng mô hình tự thêm"]
    P6 --> P7["Hiển thị lộ trình, gắn tên và link từ kho,<br/>ghi chú kỹ năng bị bỏ vì đã xác nhận"]
    P5n --> P7n["Hiển thị lộ trình kèm ghi chú không có nguồn được kiểm chứng<br/>và kỹ năng bị bỏ vì đã xác nhận"]

    T -- "Gợi ý sửa CV" --> C1["Lược thông tin liên hệ khỏi CV<br/>(cv_redaction.py)"]
    C1 --> C2["Code sinh lời nhắc bổ sung minh chứng<br/>cho kỹ năng còn thiếu"]
    C2 --> C3["Một lần gọi mô hình: chỉ nêu kỹ năng CV có nhắc<br/>và kỹ năng đã xác nhận"]
    C3 --> C4["Code hậu kiểm từng chỉnh sửa;<br/>vi phạm thì loại và đếm"]
    C4 --> C5["Hiển thị câu gốc, câu đề xuất, lý do,<br/>số gợi ý bị loại, lời nhắc"]

    T -- "Phỏng vấn mô phỏng" --> Q1["Người dùng chọn số câu hỏi"]
    Q1 --> Q2["Code chọn kỹ năng để hỏi; kỹ năng đã xác nhận xếp như partial,<br/>hỏi dạng proof; JD có kỹ năng yếu hoặc thiếu<br/>thì luôn có ít nhất một câu về chúng"]
    Q2 --> Q3["Một lần gọi mô hình viết câu hỏi;<br/>gắn tối đa 2 học liệu mỗi câu nếu kho sẵn sàng"]
    Q3 --> Q4["Người dùng trả lời câu hiện tại"]
    Q4 --> Q5{"Câu trả lời rỗng?"}
    Q5 -- "Có" --> Q4
    Q5 -- "Không" --> Q6["Một lần gọi mô hình nhận xét định tính;<br/>code xóa điểm số, kết luận tuyển dụng, link"]
    Q6 --> Q7{"Còn câu hỏi?"}
    Q7 -- "Còn" --> Q4
    Q7 -- "Hết" --> Q8["Hiển thị học liệu tham khảo của phiên"]
```

*Hình 2.4. Sơ đồ hoạt động của giai đoạn sinh nội dung theo ba thẻ.*

Danh sách kỹ năng người dùng xác nhận ở bước 3 được truyền vào cả ba thẻ qua tham
số confirmed_skills. Cả ba chức năng chuẩn hóa danh sách này bằng cùng một hàm
normalizer.normalize_confirmed_skills(), nên "đã xác nhận" được hiểu giống nhau ở
mọi nơi. Mỗi chức năng dùng danh sách theo cách riêng:

- **Lộ trình học** (learning_path.select_targets()): kỹ năng đã xác nhận được coi
  như đã có và bị bỏ khỏi lộ trình, kể cả khi đó là kỹ năng tiên quyết của một kỹ
  năng khác. Nhóm "chọn một" có thành viên đã xác nhận được coi là đã đáp ứng, nên
  cả nhóm bị bỏ. Lộ trình ghi rõ các kỹ năng bị bỏ vì xác nhận (trường
  skipped_confirmed). Mẫu prompt không đổi.
- **Phỏng vấn mô phỏng** (mock_interview.plan_targets()): kỹ năng đã xác nhận mà
  CV chưa có minh chứng không còn bị coi là chưa có. Khi xếp thứ tự, kỹ năng này
  được xếp như partial. Câu hỏi thuộc dạng mới proof: yêu cầu người dùng kể một tình
  huống cụ thể đã dùng kỹ năng để chứng minh điều mình xác nhận; mô hình không được
  tự nêu dự án hay kết quả thay người dùng. Nhãn minh chứng của CV vẫn được giữ
  nguyên để hiển thị.
- **Gợi ý sửa CV** (suggest_cv_edits()): chỉ kỹ năng đã xác nhận mới được phép xuất
  hiện trong câu đề xuất khi câu gốc không có kỹ năng đó (mục 2.5.4).

Khi người dùng đổi danh sách xác nhận sau khi đã tạo kết quả, giao diện nhắc tạo lại
kết quả theo danh sách mới.

### 2.5.4. Cơ chế chống bịa thông tin và dẫn nguồn

Nguyên tắc chung trong code là không tin đầu ra của mô hình theo mặc định. Mọi lời
gọi sinh nội dung đều dùng đầu ra có cấu trúc, rồi code đối chiếu đầu ra với dữ
liệu gốc (JD, CV, câu trả lời của người dùng, kết quả truy xuất) trước khi hiển thị.
Bảng 2.1 tóm tắt phần việc của mô hình và phần kiểm tra của code ở từng bước.

*Bảng 2.1. Phần việc của mô hình và phần kiểm tra của code ở từng bước.*

| Bước | Mô hình làm | Code kiểm tra | Xử lý khi vi phạm |
|---|---|---|---|
| Trích yêu cầu JD (jd_requirements.py) | Liệt kê kỹ năng theo dòng, đề xuất mức và loại | Tên phải có nguyên văn trong JD; ở mục mô tả công việc chỉ nhận công cụ nêu đích danh; mức quyết định theo luật từ giảm nhẹ khi mâu thuẫn | Tên không có trong JD bị bỏ và nêu trong cảnh báo; kỹ năng không chuẩn hóa được chỉ hiển thị, không tính điểm |
| Phân loại minh chứng (evidence_llm.py) | Gán nhãn và trích một đoạn CV làm căn cứ | Đoạn trích phải có thật trong văn bản CV đã lược thông tin liên hệ (chính văn bản đã gửi mô hình); kỹ năng gần phải có trong bảng related_skills | Hạ thẳng xuống missing, ghi lý do; yêu cầu mô hình bỏ sót cũng thành missing |
| Lộ trình học (learning_path.py) | Viết lý do, việc cần làm, thời lượng ước tính; chỉ trả mã học liệu | Thứ tự bước do code quyết định; mã phải có trong ngữ cảnh và thuộc đúng kỹ năng của bước; prompt không chứa link | Mã sai bị loại và đếm (dropped_citations, cross_skill_citations); URL mô hình tự viết bị xóa và đếm; kỹ năng mô hình tự thêm bị loại |
| Gợi ý sửa CV (cv_suggestions.py) | Chọn câu gốc, viết câu đề xuất và lý do | Câu gốc phải có trong CV; câu đề xuất không được thêm kỹ năng chưa xác nhận, con số, tên riêng, link hay động từ mạnh hơn câu gốc | Chỉnh sửa vi phạm bị loại, ghi mã lý do; kỹ năng missing không được đưa vào prompt |
| Câu hỏi phỏng vấn (mock_interview.py) | Viết câu chữ cho từng câu hỏi | Kỹ năng và dạng câu hỏi do code chọn; kỹ năng chưa có và chưa được xác nhận chỉ hỏi kiến thức nền; kỹ năng đã xác nhận hỏi dạng proof, không được nêu dự án hay kết quả thay người dùng | Kỹ năng mô hình thêm bị bỏ; kỹ năng mô hình bỏ sót được thay bằng câu hỏi mẫu do code sinh |
| Lấy JD từ link (jd_fetch.py) | Khi trang không có dữ liệu JobPosting: chỉ ra khoảng dòng thuộc mô tả công việc, tiêu đề và tên công ty | Code tự ghép lại đúng các dòng đó từ trang; tiêu đề và tên công ty phải có nguyên văn trên trang | Mô hình không thêm được chữ nào vào JD; tiêu đề, tên công ty không có trên trang bị bỏ |
| Nhận diện vị trí (position_detect.py) | Đề xuất mã vị trí, cờ "khớp rõ" và tên vị trí chép từ JD | Mã phải có trong danh mục và cờ khớp rõ phải bật; tên vị trí phải có nguyên văn trong JD | Không đạt thì coi là vị trí khác; người dùng luôn đổi được vị trí trên giao diện |
| Trả lời câu hỏi thêm (chat_answer.py) | Xét câu hỏi có thuộc phạm vi không, viết câu trả lời, trả mã học liệu đã dùng | Prompt chỉ có hiện trạng kỹ năng, không có nguyên văn CV; mã phải có trong ngữ cảnh | Ngoài phạm vi thì trả câu từ chối cố định; URL tự viết bị xóa; mã lạ bị bỏ |
| Nhận xét câu trả lời (mock_interview.py) | Nhận xét định tính theo ba tiêu chí, điểm mạnh, gợi ý, khung trả lời | Điểm mạnh phải trích nguyên văn từ câu trả lời; khung trả lời không được có con số không có trong câu trả lời | Câu có dạng điểm số hoặc kết luận tuyển dụng và link bị xóa và đếm; điểm mạnh không có trích dẫn bị bỏ |

Về dẫn nguồn, code áp dụng hai quy tắc. Thứ nhất, link trong lộ trình học và trong
phần học liệu tham khảo của phỏng vấn chỉ có thể đến từ kho học liệu: mô hình không
nhìn thấy link nào, code gắn tên, nhà phát hành và URL từ kết quả truy xuất. Khi kho
không có học liệu phù hợp, ứng dụng ghi rõ "chưa có học liệu được kiểm chứng" thay vì
tự tạo nguồn. Thứ hai, gợi ý sửa CV chỉ viết lại nội dung đã có, nên căn cứ của gợi
ý là chính CV và JD người dùng đưa vào; mỗi chỉnh sửa kèm câu gốc trích từ CV và
không gắn link ngoài. Quy tắc thứ hai được ghi ở ADR 0001 mục 4 và còn chờ trao đổi
với giáo viên hướng dẫn.

Các bộ kiểm tra trên là luật tất định nên có giới hạn, đã được ghi trong chú thích
code. Ví dụ, bộ kiểm tra gợi ý sửa CV không phát hiện được con số viết bằng chữ, tên
riêng viết thường hay phóng đại vai trò bằng từ ngoài danh sách cố định. Vì bộ lọc
và bộ đo chỉ số 7 dùng chung luật, ADR 0001 mục 4 quy định báo tỉ lệ vi phạm trước
khi lọc và kiểm tay các trường hợp luật không bắt được.

### 2.5.5. Luồng dữ liệu và xử lý dữ liệu cá nhân

Dữ liệu cá nhân trong ứng dụng gồm nội dung CV và câu trả lời phỏng vấn. Hình 2.5
cho thấy dữ liệu này đi qua những đâu và được lưu ở đâu.

```mermaid
flowchart LR
    U["Người dùng"] -->|"CV: PDF bytes hoặc văn bản;<br/>JD; câu trả lời phỏng vấn"| SS["st.session_state<br/>của phiên"]
    SS --> P["pipeline và generation<br/>xử lý trong bộ nhớ"]
    P -->|"CV đã lược thông tin liên hệ:<br/>phân loại minh chứng, gợi ý sửa CV"| L
    P -->|"CV đầy đủ: bộ luật dự phòng<br/>chạy cục bộ, không gửi đi"| RULE["evidence_rules.py"]
    P -->|"câu hỏi và câu trả lời: nhận xét phỏng vấn"| L
    P -->|"JD; tên kỹ năng và nhãn: trích JD,<br/>lộ trình, câu hỏi phỏng vấn"| L
    L -->|"gọi qua API"| API[("Nhà cung cấp mô hình")]
    L -->|"lời gọi có dữ liệu cá nhân"| MEM["Cache trong bộ nhớ tiến trình<br/>tối đa 256 mục"]
    L -->|"lời gọi không có dữ liệu cá nhân"| DISK[(".cache/llm/ trên đĩa")]
    KB[("Kho học liệu (Chroma hoặc Supabase):<br/>không có dữ liệu người dùng")] --> P
    U -->|"Cuộc trò chuyện mới"| CLR["Xóa session_state<br/>và cache trong bộ nhớ"]
```

*Hình 2.5. Luồng dữ liệu và nơi lưu dữ liệu cá nhân trong ứng dụng.*

Cơ chế tương ứng trong code như sau.

- **CV chỉ nằm trong phiên.** app.py lấy nội dung tệp tải lên dạng bytes và truyền
  thẳng vào pipeline; cv_extractor.py đọc PDF từ bytes trong bộ nhớ. Mã nguồn của ứng
  dụng không ghi CV ra đĩa và không dùng st.cache_data cho CV; st.cache_resource chỉ
  dùng cho tài nguyên chung là danh mục kỹ năng, bảng kỹ năng gần và kho học liệu.
- **Hai tầng cache trong llm.py.** Lời gọi có nội dung cá nhân được đánh dấu
  personal=True (phân loại minh chứng, gợi ý sửa CV, nhận xét câu trả lời). Với cấu
  hình mặc định của ứng dụng (LLM_DISK_CACHE_PERSONAL tắt), các lời gọi này chỉ được
  cache trong bộ nhớ tiến trình, giới hạn 256 mục, mất khi tiến trình khởi động lại.
  Lời gọi không chứa dữ liệu cá nhân (trích kỹ năng JD, lộ trình học, sinh câu hỏi
  phỏng vấn, embedding) được cache trên đĩa. Script đo bật LLM_DISK_CACHE_PERSONAL=1
  để chạy lại cho cùng số liệu; theo chú thích trong config.py, chế độ này chỉ dùng
  với CV persona tự soạn.
- **Giảm dữ liệu gửi đi ở một số prompt.** Prompt lộ trình học và prompt sinh câu hỏi
  phỏng vấn chỉ chứa tên kỹ năng, mức yêu cầu và nhãn minh chứng, không chứa nội dung
  CV. Hai prompt có văn bản CV là phân loại minh chứng và gợi ý sửa CV đều lược
  thông tin liên hệ trước khi gửi, bằng cùng một hàm
  career_rag/extraction/cv_redaction.redact_contact_lines(). Hàm này bỏ khối đầu CV
  trước tiêu đề mục đầu tiên (khi CV có tiêu đề mục), khối dưới tiêu đề kiểu
  "Thông tin cá nhân" hay "Liên hệ", mọi dòng có email hoặc số điện thoại, và mọi
  dòng bắt đầu bằng nhãn liên hệ ("Email:", "SĐT:", "Địa chỉ:"…). Kết quả chỉ ghi số
  dòng đã lược, không giữ nội dung. Câu trích của mô hình được kiểm trên chính văn
  bản đã lược. Bộ luật dự phòng evidence_rules.py vẫn đọc CV đầy đủ, nhưng chạy cục
  bộ và không gửi CV đi. Hàm lược dựa trên quy tắc, nên thông tin liên hệ viết theo
  dạng ngoài quy tắc vẫn có thể lọt vào prompt.
- **Xóa dữ liệu phiên.** Nút "Cuộc trò chuyện mới" ở thanh bên gọi
  ui/common.clear_session(): hàm này xóa toàn bộ st.session_state (CV, JD, kết quả,
  cuộc trò chuyện) và gọi llm.clear_memory_cache().
- **Kho học liệu không chứa dữ liệu người dùng.** Khi KB_BACKEND là "supabase", ứng
  dụng chỉ gửi lên Supabase vector của truy vấn và điều kiện lọc (vị trí, kỹ năng,
  mức độ, ngôn ngữ); truy vấn được dựng từ tên kỹ năng, không chứa nội dung CV.
- **Các chức năng bổ sung.** Câu hỏi thêm trong trang Trò chuyện được gửi tới mô
  hình kèm hiện trạng kỹ năng, nên lời gọi được đánh dấu personal=True như các lời
  gọi có CV. Khi người dùng dán link tin tuyển dụng, máy chủ của ứng dụng tải đúng
  trang đó; trang tin tuyển dụng là nội dung công khai, không phải dữ liệu cá nhân.
  Danh sách kỹ năng thiếu học liệu (kb_gaps.py) chỉ ghi tên kỹ năng, vị trí và kết quả
  web, không ghi nội dung CV hay câu trả lời.
- **Không lộ dữ liệu qua thông báo lỗi.** Lỗi người dùng hiển thị bằng tiếng Việt;
  lỗi khác chỉ hiện tên loại lỗi (errors.to_user_message()). Log chỉ ghi tên loại
  lỗi. Tệp .streamlit/config.toml tắt hiển thị chi tiết lỗi và giới hạn tệp tải lên
  ở 5MB.

Ứng dụng có hiển thị thông báo quyền riêng tư nói rõ nội dung CV và JD được gửi tới
nhà cung cấp mô hình qua API. Việc nhà cung cấp dùng dữ liệu gửi qua API như thế
nào phụ thuộc điều khoản và tier sử dụng, như đã nêu ở mục 2.1 [6], [7]; code của
ứng dụng không kiểm soát được phần này.

### 2.5.6. Các chức năng bổ sung sau thiết kế ban đầu

Trong quá trình làm, ứng dụng có thêm một số chức năng ngoài luồng chính ở mục 2.5.3.
Các chức năng này không đổi khâu phân tích và sinh nội dung, mà gọi lại đúng các hàm
đã mô tả; chúng chỉ thêm đường vào (link, hội thoại) hoặc thêm lớp bảo vệ. Mục này mô
tả từng chức năng theo code hiện tại.

**Trang Trò chuyện và máy trạng thái điều hướng.** Ngoài trang "Từng bước" (biểu
mẫu bốn bước), ứng dụng có trang "Trò chuyện" (views/chat.py) và đặt trang này làm
mặc định. Điều hướng trong trang không do mô hình quyết định mà do một máy trạng thái
trong career_rag/ui/chat_flow.py, module thuần Python, không phụ thuộc Streamlit nên
kiểm thử được. Hình 2.6 trình bày các trạng thái.

```mermaid
flowchart LR
    S1["Chờ CV<br/>(PDF hoặc văn bản)"] -->|"Có CV"| S2["Chờ JD<br/>(link hoặc văn bản)"]
    S2 -->|"Có JD: phân tích ngay,<br/>vị trí tự nhận diện"| S3["Đã phân tích"]
    S3 -->|"Lệnh: lộ trình, sửa CV"| S3
    S3 -->|"Câu hỏi thêm"| S3
    S3 -->|"Lệnh: phỏng vấn"| S4["Đang phỏng vấn thử"]
    S4 -->|"Câu trả lời"| S4
    S4 -->|"Hết câu hỏi hoặc<br/>lệnh dừng phỏng vấn"| S3
    S3 -->|"Lệnh: đổi JD"| S2
    S3 -->|"Lệnh: đổi CV"| S1
```

*Hình 2.6. Máy trạng thái của trang Trò chuyện (career_rag/ui/chat_flow.py).*

Ở trạng thái "Đã phân tích", tin nhắn của người dùng là lệnh hoặc câu hỏi. Lệnh được
nhận bằng từ khóa trên chữ đã bỏ dấu ("lộ trình", "sửa CV", "phỏng vấn", "đổi JD"…).
Một tin nhắn chỉ được coi là lệnh khi ngắn (không quá 10 từ) và không có dạng câu hỏi
(không có dấu "?" và không mở đầu bằng từ để hỏi như "vì sao", "làm sao", "nên học");
còn lại là câu hỏi thêm. Nhờ vậy "lập lộ trình học" là lệnh, còn "lộ trình của tôi nên
học gì trước?" là câu hỏi. Mỗi lệnh gọi lại đúng hàm mà trang "Từng bước" gọi
(service, learning_path, cv_suggestions, mock_interview), nên kết quả đo ở chương 3
không phụ thuộc người dùng chọn trang nào.

**Tự nhận diện vị trí và vị trí khác.** Trên trang Trò chuyện (và khi người dùng
chọn "Tự nhận diện từ JD" ở trang Từng bước), vị trí được nhận diện bằng
career_rag/extraction/position_detect.py. Mô hình nhận đoạn đầu JD và danh sách mã
vị trí, mỗi mã kèm vài kỹ năng tiêu biểu đọc từ danh mục; danh sách vị trí không viết
cứng trong code. Code chỉ nhận mã khi mã có trong danh mục và mô hình báo khớp rõ.
Không gọi được mô hình thì có đường lui bằng luật: đếm số kỹ năng của từng vị trí xuất
hiện trong JD; vị trí dẫn đầu phải có ít nhất 3 kỹ năng. Riêng kỹ năng chỉ gắn với
một vị trí, vị trí này phải có ít nhất 2 và gấp ít nhất 2 lần vị trí thứ hai, vì kỹ
năng dùng chung (SQL, kỹ năng mềm) không giúp phân biệt vị trí. Không đạt các điều kiện trên thì JD được xử lý theo chế độ "vị trí khác":
kỹ năng chuẩn hóa được trên danh mục thì dùng tên chuẩn, còn lại giữ tên như JD viết
và chỉ hiển thị kèm cảnh báo. Truy xuất học liệu cho vị trí khác không lọc theo vị
trí, chỉ chạy cho kỹ năng có tên chuẩn. Chế độ này không thuộc phạm vi đánh giá định
lượng; kết quả nhận diện luôn chỉ là đề xuất và người dùng đổi được.

**Lấy JD từ link tin tuyển dụng.** Người dùng có thể dán một link thay cho văn bản
JD. career_rag/extraction/jd_fetch.py tải đúng trang đó một lần và không đi theo link
nào khác trên trang, nên đây không phải crawler và không trái với phạm vi "không crawl
tự động trang tuyển dụng". Vì ứng dụng chạy trên máy chủ dùng chung, module có các
lớp bảo vệ trước việc bị lợi dụng để truy cập mạng nội bộ: chỉ nhận http/https ở cổng
mặc định; phân giải tên miền rồi chặn mọi địa chỉ loopback, nội bộ, link-local,
multicast và dành riêng, kể cả IPv6; kiểm tra lại ở mỗi lần chuyển hướng (tối đa 3
lần); giới hạn thời gian 10 giây và dung lượng 2MB. User-Agent ghi đúng tên ứng dụng,
không giả trình duyệt; trang chặn truy cập thì báo lỗi và mời dán văn bản, không tìm
cách vượt. Nội dung được trích theo hai cách. Trang có dữ liệu có cấu trúc JobPosting
theo schema.org thì đọc thẳng tiêu đề, công ty và mô tả, không gọi mô hình. Trang
không có thì code đánh số các dòng văn bản chính của trang, mô hình chỉ ra khoảng dòng
thuộc mô tả công việc, rồi code ghép lại đúng các dòng đó; mô hình chỉ chọn được nội
dung có trên trang chứ không thêm được chữ nào.

**Trả lời câu hỏi thêm.** Sau khi phân tích, người dùng có thể gõ câu hỏi tự do như
"vì sao tôi thiếu Docker?" hay "học SQL ở đâu?". career_rag/generation/chat_answer.py
giữ cách chia việc chung của nhóm generation. Code dựng ngữ cảnh gồm vị trí và từng
kỹ năng JD yêu cầu kèm mức yêu cầu, hiện trạng minh chứng và việc người dùng đã xác
nhận hay chưa, không đưa nguyên văn CV vào prompt. Kỹ năng được nhắc trong câu hỏi
được chuẩn hóa và dùng để truy xuất tối đa 4 học liệu trong kho, mỗi học liệu mang mã
TL như ở lộ trình học. Mô hình trả câu hỏi có thuộc phạm vi hay không, câu trả lời và
các mã đã dùng. Câu hỏi ngoài phạm vi (CV, JD, kỹ năng, học tập, chuẩn bị ứng tuyển
cho vị trí đang xét) nhận một câu từ chối cố định; URL mô hình tự viết bị xóa; link
chỉ được gắn từ kho theo mã.

**Lộ trình theo giai đoạn và củng cố sau phỏng vấn.** Lộ trình học chia bước thành ba
giai đoạn theo luật tất định: "Nền tảng" gồm kỹ năng bắt buộc còn thiếu, "Củng cố"
gồm kỹ năng bắt buộc mới có minh chứng một phần, "Nâng cao / lợi thế" gồm kỹ năng ưu
tiên. Sau phỏng vấn thử, người dùng có thể tích "Đưa … vào lộ trình học" cho kỹ năng
mình thấy trả lời chưa tốt; khi lập lại lộ trình, các kỹ năng này được thêm vào giai
đoạn "Củng cố" kèm ghi chú lý do. Chỉ kỹ năng có trong JD mới được thêm; đây là lựa
chọn của người dùng, mô hình không tự quyết kỹ năng nào cần củng cố.

**Tìm kiếm web và vòng bổ sung kho.** Khi kho không có học liệu cho một kỹ năng, lộ
trình học có thể tìm trên web qua career_rag/rag/web_search.py (nhà cung cấp Tavily).
Chức năng này mặc định tắt và chỉ chạy khi cấu hình bật và có khóa. Nó chỉ tìm cho
kỹ năng mà kho không trả về học liệu nào, tối đa 5 kỹ năng, mỗi kỹ năng 3 kết quả.
Câu truy vấn chỉ gồm tên kỹ năng và tên vị trí. Kết quả bị lọc: chỉ giữ http/https,
bỏ trùng và bỏ các tên miền trong danh sách chặn (trang tuyển dụng, mạng xã hội). Kết
quả web mang mã riêng W1, W2… và tuân theo cùng quy tắc gắn nguồn bằng mã như học
liệu kho. Trên giao diện, chúng được hiển thị tách riêng với nhãn "Nguồn tìm kiếm web,
chưa qua duyệt" và không được tính là nguồn đã kiểm chứng. Song song đó,
career_rag/rag/kb_gaps.py ghi lại kỹ năng không có học liệu trong kho, gộp theo kỹ năng
và vị trí, kèm tối đa 3 kết quả web làm gợi ý. Sinh viên xem danh sách này bằng
scripts/show_kb_gaps.py, tự chọn học liệu tốt, thêm vào data/raw/learning/ rồi nạp lại
kho. Như vậy kết quả web không bao giờ tự vào kho; mọi học liệu trong kho đều qua
người duyệt. Việc ghi danh sách là việc phụ, lỗi ghi tệp không làm hỏng việc lập lộ
trình.

**Cổng mật khẩu chung.** Khi deploy công khai, mỗi lượt dùng tốn hạn mức gọi API.
career_rag/ui/access.py thêm một mật khẩu chung (APP_PASSWORD) để người không có mật
khẩu không dùng được ứng dụng. Đây không phải tài khoản hay phân quyền, vốn nằm ngoài
phạm vi: mọi người có mật khẩu dùng chung một quyền, ứng dụng không biết ai là ai và
không lưu gì theo người dùng. Mật khẩu để trống thì cổng tắt. Mật khẩu được so bằng
hmac.compare_digest để không lộ thông tin qua thời gian so sánh. Nhập sai 5 lần liên
tiếp trong một phiên thì phải chờ 30 giây. Giới hạn này tính theo phiên nên chỉ làm
chậm việc dò thử, không thay được cơ chế xác thực thật; mức này đủ cho bản demo.

### 2.5.7. Những phần chưa làm hoặc còn dự kiến

Các điểm dưới đây là trạng thái thật của code và dữ liệu tại thời điểm viết, ảnh
hưởng tới phạm vi của các mô tả ở trên.

- Chức năng gợi ý hướng phát triển nghề nghiệp theo mốc 1–2 năm (ADR 0001 mục 2)
  chưa có module thực hiện. Dự kiến, chưa chốt: làm một bản gọn ở tuần 8, đọc các
  mốc từ tệp dữ liệu theo ADR 0001 mục 2, đếm số kỹ năng đã đáp ứng trên tổng số kỹ
  năng của mốc (X/Y), và dùng lại build_learning_path() để lập lộ trình tới mốc đó.
- Tìm kiếm web (mục 2.5.6) mặc định tắt và chưa được bật trong lần chạy thử nào có
  ghi kết quả; chất lượng kết quả web chưa được đánh giá.
- Chế độ "vị trí khác" và chức năng trả lời câu hỏi thêm không thuộc phạm vi đánh giá
  định lượng ở chương 3.
- Kho học liệu đã có 147 bản ghi, nhưng chưa có phép đo truy xuất nào (Hit@5 dự kiến
  ở tuần 6). Bảng kỹ năng gần còn rỗng, nên nhãn partial dựa trên kỹ năng gần hiện
  không bao giờ xuất hiện.
- Bộ trích yêu cầu JD bằng luật (đường lui) chưa được đo so với bộ trích bằng mô
  hình; khi có nhãn vàng, có thể dùng nó làm mốc so sánh ở chương 3.
- Ứng dụng chưa được deploy lên Streamlit Community Cloud. Cách đưa kho lên môi
  trường deploy đã được quyết định (kho trên Supabase, ADR 0005) và đã chạy thử trên
  máy với KB_BACKEND=supabase, nhưng chưa chạy trên Streamlit Cloud.
- Các hàm đo ở evaluation/ (chỉ số 3, 4, 6 và chỉ số tự động cho lộ trình học) đã
  có, nhưng chưa có lần đo chính thức nào; RAGAS chưa được tích hợp.

## 2.6. Danh mục tài liệu tham khảo của chương

[1] roadmap.sh, "AI Engineer," https://roadmap.sh/ai-engineer

[2] "Synapse: multi-stage dense retrieval and reranking for resume–job
matching with retrieval-augmented generation," arXiv:2604.02539,
https://arxiv.org/pdf/2604.02539

[3] "Skill-LLM: Repurposing General-Purpose LLMs for Skill Extraction,"
arXiv:2410.12052, https://arxiv.org/pdf/2410.12052

[4] "JobMatchAI: Intelligent Job Matching Using Knowledge Graphs, Semantic
Search and Explainable AI," arXiv:2603.14558,
https://arxiv.org/pdf/2603.14558

[5] "DistilBERT resume NER v1" (model card), HuggingFace,
https://huggingface.co/amosify/distilbert-resume-ner-v1

[6] Google, "Gemini API Additional Terms of Service,"
https://ai.google.dev/gemini/terms

[7] Google, "Gemini API — Data logging and sharing policy,"
https://ai.google.dev/gemini-api/docs/logs-policy

[8] Object Management Group, "OMG Unified Modeling Language (OMG UML),
Version 2.5.1," 2017, https://www.omg.org/spec/UML/2.5.1/
