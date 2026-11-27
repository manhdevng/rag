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
không tự host embedding model hay reranker cỡ lớn, mà gọi các mô hình này qua
API.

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

Trong code của đồ án, career_rag/extraction/jd_parser.py vẫn đúng như mô tả
ở trên: chỉ tách cấu trúc thô của JD thành các mục required, preferred,
other_sections và untitled, dựa trên nhận diện tiêu đề bằng quy tắc (dòng
kết thúc bằng dấu ":", markdown heading bắt đầu bằng "#", hoặc dòng toàn chữ
hoa từ hai từ trở lên) và phân loại tiêu đề bằng một danh sách từ khóa cố
định (_REQUIRED_KEYWORDS, _PREFERRED_KEYWORDS). Đây là bước tách cấu trúc
văn bản, không phải trích xuất thực thể kỹ năng, và module không gọi LLM.
Hạn chế đã biết của jd_parser.py cùng bản chất với hạn chế của hướng
rule-based nêu trên: một JD không có tiêu đề hoặc gạch đầu dòng rõ ràng sẽ
rơi toàn bộ vào untitled, và một tiêu đề không khớp danh sách từ khóa
_REQUIRED_KEYWORDS/_PREFERRED_KEYWORDS sẽ được giữ nguyên tên trong
other_sections thay vì được phân loại đúng.

Việc trích xuất kỹ năng theo đúng nghĩa (nhận diện tên kỹ năng trong văn
bản) được đồ án triển khai riêng ở career_rag/extraction/skill_extractor.py,
theo hướng thứ ba đã nêu — dùng mô hình ngôn ngữ tổng quát qua prompt, không
huấn luyện thêm [3]. Hàm extract_skills(text) trong module này gọi tới
extract_skills_structured(text) ở career_rag/llm.py, dùng cơ chế Structured
Output của LangChain (model.with_structured_output(SkillList), với
SkillList là một schema Pydantic chỉ gồm một trường skills: list[str]) để ép
mô hình trả về đúng JSON theo schema đã khai báo, thay vì trả văn bản tự do
rồi phải tự viết logic phân tích cú pháp (parse) kết quả. Lựa chọn kỹ thuật
này nhằm hai mục đích đã ghi trong code: tránh trường hợp mô hình trả JSON
sai định dạng, và giảm rủi ro mô hình trả lời thêm nội dung ngoài schema đã
khai báo. roadmap.sh liệt kê Structured Output/Function Calling như một kỹ
thuật tiêu chuẩn khi tích hợp mô hình ngôn ngữ vào một pipeline xử lý có cấu
trúc đầu ra xác định [1].

Phạm vi của extract_skills() chỉ dừng ở việc trích ra danh sách tên kỹ năng
thô được nhắc tới trong một đoạn văn bản cho trước, giữ nguyên thứ tự mô
hình trả về. Hàm này chưa chuẩn hóa hay gộp các cách gọi khác nhau của cùng
một kỹ năng (ví dụ "JS" và "JavaScript"), và chưa thực hiện so khớp giữa kỹ
năng trích từ CV với kỹ năng trích từ JD; theo đúng chú thích trong code,
hai việc đó thuộc về career_rag/matching/, module hiện vẫn chưa được viết.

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

Mô tả trên phản ánh hướng tiếp cận được ghi nhận trong tài liệu, dùng để đối
chiếu khi thiết kế career_rag/matching/ và career_rag/rag/ ở các tuần sau.
Tại thời điểm viết, hai package này trong code của đồ án chỉ có file
__init__.py rỗng, chưa có logic truy xuất, xếp hạng lại hay sinh văn bản nào
được cài đặt. Phần mô tả trong mục này không phải là mô tả hệ thống đã làm,
mà là cơ sở lý thuyết tham khảo cho thiết kế chưa triển khai.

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

## 2.5. Thiết kế hệ thống thật đã triển khai tới hiện tại

Phần này mô tả đúng những gì đã có trong career_rag/ tại thời điểm viết, dựa
trên việc đọc trực tiếp mã nguồn, không theo thiết kế dự kiến.

**Lớp cấu hình (career_rag/config.py).** Module đọc biến môi trường từ file
.env bằng python-dotenv. Biến LLM_PROVIDER (mặc định "google") chọn nhà cung
cấp mô hình sinh nội dung giữa "google" và "openai". Embedding được chốt
luôn dùng Google API (EMBEDDING_PROVIDER = "google", model
"models/gemini-embedding-001") bất kể LLM_PROVIDER đang là gì, do code ghi
nhận model embedding cũ "models/text-embedding-004" đã ngừng được Google hỗ
trợ. Model chat mặc định cho mỗi nhà cung cấp là "gemini-2.5-flash" (Google)
và "gpt-4o-mini" (OpenAI). Module định nghĩa các đường dẫn thư mục dữ liệu
theo đúng quy ước (DATA_DIR, RAW_CV_DIR, RAW_JD_DIR, PROCESSED_DIR,
GOLD_DIR, CHROMA_DIR) và thư mục cache riêng cho lời gọi mô hình
(LLM_CACHE_DIR). Hai hàm require_api_key() và require_embedding_key() kiểm
tra khóa API cần thiết đã có trong .env chưa, báo lỗi rõ ràng bằng tiếng
Việt nếu thiếu hoặc nếu LLM_PROVIDER không hợp lệ.

**Lớp gọi mô hình (career_rag/llm.py).** Theo đúng chú thích đầu file, đây
là điểm gọi duy nhất tới SDK của nhà cung cấp mô hình trong toàn bộ dự án;
các module khác không được gọi trực tiếp SDK của Google hay OpenAI.
get_chat_model() trả về đối tượng chat model của LangChain
(ChatGoogleGenerativeAI hoặc ChatOpenAI) tùy theo LLM_PROVIDER.
get_embedding_model() luôn trả về GoogleGenerativeAIEmbeddings, không phụ
thuộc LLM_PROVIDER. Hàm chat() gọi mô hình một lần cho một prompt, có cơ
chế cache: khóa cache là hash SHA-256 của chuỗi gồm nhà cung cấp, tên model
và nội dung prompt; kết quả được lưu thành file JSON trong LLM_CACHE_DIR và
đọc lại nếu trùng khóa, tránh gọi lại API cho cùng một đầu vào. Hàm
embed_texts() áp dụng cơ chế cache tương tự cho từng văn bản trong một danh
sách, chỉ gửi API các văn bản chưa có trong cache, nhằm tiết kiệm hạn mức
miễn phí.

Module llm.py còn định nghĩa lớp SkillList (kế thừa BaseModel của Pydantic),
chỉ gồm một trường skills: list[str], dùng làm schema cho Structured Output,
và hàm extract_skills_structured(text) gọi model.with_structured_output
(SkillList) để ép mô hình trả JSON đúng theo schema này. Hàm có cùng cơ chế
cache theo hash của (provider, model, text) như chat(), nhưng ghi vào một
namespace cache riêng là "skills", tách biệt với namespace "chat" đã có, nên
hai loại kết quả không ghi đè lẫn nhau dù cùng cơ chế hash. Khác với
cv_extractor.py và jd_parser.py (thuần rule-based, không gọi mạng),
extract_skills_structured() có gọi mạng tới nhà cung cấp mô hình khi chạy
thật và cần khóa API hợp lệ trong .env.

**Lớp trích xuất (career_rag/extraction/).** Gồm ba file: cv_extractor.py,
jd_parser.py và skill_extractor.py. cv_extractor.py dùng PyMuPDF (import dưới
tên fitz) để trích văn bản thô theo từng trang từ file CV dạng PDF.
Hàm extract_pages_from_pdf() nhận đầu vào là đường dẫn file hoặc nội dung
PDF dạng bytes (phục vụ trường hợp Streamlit nhận file upload trong bộ nhớ,
không cần ghi ra đĩa), trả về danh sách văn bản theo từng trang.
extract_text_from_pdf() nối các trang có nội dung bằng dấu xuống dòng kép.
Theo đúng chú thích đầu file, module chỉ xử lý PDF có lớp văn bản sẵn có,
không thực hiện OCR và không xử lý CV dạng ảnh/scan, đúng với giới hạn đã
nêu trong phạm vi đồ án. jd_parser.py tách cấu trúc thô của JD bằng quy tắc,
như đã mô tả ở mục 2.2: nhận diện tiêu đề theo heuristic, phân loại tiêu đề
vào required/preferred bằng danh sách từ khóa cố định, phần còn lại giữ
trong other_sections hoặc untitled. Module không gọi LLM và không chuẩn hóa
hay so khớp kỹ năng. skill_extractor.py cung cấp hàm extract_skills(text):
trả về danh sách rỗng ngay, không gọi mạng, nếu text rỗng hoặc toàn khoảng
trắng; ngược lại gọi extract_skills_structured() ở llm.py như mô tả trên và
trả về list(result.skills) — danh sách tên kỹ năng thô, giữ nguyên thứ tự
mô hình trả về, chưa chuẩn hóa và chưa so khớp với CV hay JD nào khác.
career_rag/extraction/__init__.py đã export thêm extract_skills cùng các
hàm/kiểu đã có từ trước (extract_pages_from_pdf, extract_text_from_pdf,
JDSections, parse_job_description).

**Các module chưa triển khai.** career_rag/matching/, career_rag/rag/ và
career_rag/generation/ hiện chỉ có file __init__.py, không chứa logic xử lý
nào. Ứng dụng Streamlit (app.py) ở thời điểm viết mới chỉ hiển thị tiêu đề
trang, hiển thị nhà cung cấp mô hình đang cấu hình, và một dòng chú thích
rằng các tính năng chính sẽ được thêm dần ở các tuần sau; chưa có giao diện
nào gọi tới extraction/, matching/, rag/ hay generation/. Mô tả này phản ánh
đúng trạng thái Cổng 1 và Giai đoạn 2 đã hoàn thành, không bao gồm phần thiết
kế dự kiến cho các tuần tiếp theo.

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
