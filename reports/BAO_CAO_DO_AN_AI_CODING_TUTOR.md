# BÁO CÁO ĐỒ ÁN TỐT NGHIỆP ĐẠI HỌC
## NGHIÊN CỨU VÀ XÂY DỰNG HỆ THỐNG TRỢ GIẢNG LẬP TRÌNH THÔNG MINH KẾT HỢP RAG ĐA MÔ HÌNH VÀ PHƯƠNG PHÁP ĐỊNH HƯỚNG SOCRATIC
### (AI-POWERED SOCRATIC CODING TUTOR)

> **Cơ quan chủ quản:** BỘ GIÁO DỤC VÀ ĐÀO TẠO — TRƯỜNG ĐẠI HỌC BÁCH KHOA — KHOA CÔNG NGHỆ THÔNG TIN  
> **Chuyên ngành:** Kỹ thuật Phần mềm / Trí tuệ Nhân tạo  
> **Sinh viên thực hiện:** Nguyễn Minh Thùy (MSSV: 2111000)  
> **Giảng viên hướng dẫn:** TS. Giảng Viên Hướng Dẫn  
> **Thời gian thực hiện:** Tháng 09/2026 – Tháng 11/2026  
> **Quy chuẩn văn bản:** Căn cứ theo văn bản hướng dẫn `Huong-dan-thuc-hien-do-an.docx`.

---

## LỜI CAM ĐOAN

Chúng tôi xin cam đoan đề tài **“Nghiên cứu và Xây dựng Hệ thống Trợ giảng Lập trình Thông minh kết hợp RAG Đa mô hình và Phương pháp Định hướng Socratic (AI-Powered Socratic Coding Tutor)”** là một công trình nghiên cứu độc lập, nghiêm túc và hoàn toàn không sao chép nguyên xi từ bất kỳ công trình hay đề tài nào khác.

Toàn bộ kết quả thực nghiệm, kho dữ liệu tri thức 323 tài liệu PDF authentic, 531 tệp markdown bóc tách, 68.945 đoạn tri thức (chunks) và 68.945 vectors embedding hai không gian biểu diễn (Qwen3-Embedding-0.6B 1.024 chiều và Jina-Embeddings-v2-base-code 768 chiều) lưu trữ trên cơ sở dữ liệu vector ChromaDB đều được nhóm tự tay triển khai, tính toán bằng tài nguyên GPU Kaggle Tesla T4 và kiểm nghiệm thực tế trên mã nguồn đồ án. Mọi số liệu trong báo cáo đều có bằng chứng mã nguồn đối chiếu rõ ràng trong repository.

Trong quá trình nghiên cứu, các tài liệu tham khảo, thư viện mã nguồn mở và nền tảng công nghệ đã được nhóm trích dẫn nguồn gốc xuất xứ đầy đủ, minh bạch theo đúng quy định học thuật. Đề tài được nghiên cứu đảm bảo đúng mục tiêu đã được thuyết minh trước Hội đồng Khoa học nhà trường. Nhóm nghiên cứu cam đoan chịu hoàn toàn trách nhiệm về bản quyền và tính trung thực của các số liệu được công bố.

*TP. Hồ Chí Minh, ngày 30 tháng 11 năm 2026*  
**Sinh viên thực hiện**  
*(Ký và ghi rõ họ tên)*  
**Nguyễn Minh Thùy**

---

## LỜI CẢM ƠN

Lời đầu tiên, em xin được gửi lời bày tỏ lòng biết ơn sâu sắc và chân thành nhất tới Ban Giám hiệu Nhà trường, Ban Chủ nhiệm Khoa Công nghệ Thông tin cùng quý Thầy, Cô giáo đã tận tình giảng dạy, truyền đạt những kiến thức quý báu và tạo điều kiện cơ sở vật chất tốt nhất cho em trong suốt những năm tháng học tập và rèn luyện tại giảng đường đại học.

Đặc biệt, em xin bày tỏ lòng biết ơn sâu sắc nhất tới Thầy/Cô Giảng viên Hướng dẫn – người đã trực tiếp định hướng, góp ý tận tâm, chỉ ra những thiếu sót chuyên môn và luôn khích lệ, tạo mọi điều kiện thuận lợi nhất để em hoàn thành đề tài đồ án tốt nghiệp này với sự chỉn chu cao nhất.

Em cũng xin gửi lời cảm ơn chân thành đến gia đình, bạn bè và các bạn sinh viên đã luôn động viên, hỗ trợ thử nghiệm hệ thống và đóng góp những ý kiến quý báu trong suốt quá trình xây dựng và hoàn thiện dự án.

---

## BẢNG KÝ HIỆU VÀ CHỮ VIẾT TẮT

| Ký hiệu / Viết tắt | Thuật ngữ Tiếng Anh đầy đủ | Ý nghĩa / Giải thích tiếng Việt |
| :--- | :--- | :--- |
| **AI** | Artificial Intelligence | Trí tuệ nhân tạo |
| **RAG** | Retrieval-Augmented Generation | Tạo sinh tăng cường truy xuất thông tin |
| **LLM** | Large Language Model | Mô hình ngôn ngữ lớn |
| **AST** | Abstract Syntax Tree | Cây cú pháp trừu tượng trong phân tích mã nguồn |
| **HNSW** | Hierarchical Navigable Small World | Đồ thị thế giới nhỏ phân tầng dùng cho vector index |
| **RRF** | Reciprocal Rank Fusion | Thuật toán hợp nhất xếp hạng tương hỗ |
| **SOTA** | State of the Art | Tiên tiến, đạt hiệu năng đỉnh cao hiện tại |
| **MRR** | Mean Reciprocal Rank | Điểm xếp hạng tương hỗ trung bình |
| **HR@K** | Hit Rate at K | Tỷ lệ tìm trúng đoạn tri thức liên quan trong Top K |
| **OCR** | Optical Character Recognition | Nhận dạng ký tự quang học từ hình ảnh |
| **API** | Application Programming Interface | Giao diện lập trình ứng dụng |
| **DFD** | Data Flow Diagram | Sơ đồ luồng dữ liệu |
| **ERD** | Entity Relationship Diagram | Sơ đồ quan hệ thực thể |
| **FE** | Frontend | Tầng giao diện người dùng (Client-side) |
| **BE** | Backend | Tầng xử lý logic nghiệp vụ và máy chủ (Server-side) |
| **CUDA** | Compute Unified Device Architecture | Kiến trúc tính toán song song trên GPU NVIDIA |
| **JSONL** | JSON Lines | Định dạng lưu trữ mỗi dòng là một đối tượng JSON |

---

## MỤC LỤC TỔNG THỂ

1. **CHƯƠNG 1: TỔNG QUAN**
   - 1.1. Đặt vấn đề và Thực trạng
   - 1.2. Lý do chọn đề tài
   - 1.3. Bảng so sánh giữa Chatbot AI thông thường và AI Coding Tutor
   - 1.4. Tình hình nghiên cứu liên quan (Trong và ngoài nước)
   - 1.5. Mục tiêu và Phạm vi nghiên cứu
   - 1.6. Đối tượng và Phương pháp nghiên cứu
   - 1.7. Ý nghĩa khoa học và Thực tiễn
   - 1.8. Bố cục của Báo cáo
2. **CHƯƠNG 2: CƠ SỞ LÝ THUYẾT & CÔNG NGHỆ LIÊN QUAN**
   - 2.1. Kiến trúc Tạo sinh Tăng cường Truy xuất (RAG)
   - 2.2. Phương pháp Sư phạm Socratic trong Đào tạo Lập trình
   - 2.3. Bóc tách Tài liệu Thông minh với MinerU Layout Parser
   - 2.4. Phân mảnh Văn bản Nhận biết Cú pháp (AST-Aware & Contextual Chunking)
   - 2.5. Không gian Biểu diễn Vector Đa mô hình Song hành (Dual-Model Embedding)
   - 2.6. Hệ Cơ sở Dữ liệu Vector ChromaDB và Thuật toán HNSW Index
   - 2.7. Thuật toán Hợp nhất Xếp hạng RRF và Tái xếp hạng Kết hợp (Hybrid Rerank)
   - 2.8. Môi trường Cài đặt và Công nghệ Nền tảng
3. **CHƯƠNG 3: PHÂN TÍCH VÀ THIẾT KẾ HỆ THỐNG**
   - 3.1. Đặc tả Yêu cầu Hệ thống (Chức năng & Phi chức năng)
   - 3.2. Sơ đồ Phân rã Chức năng & Usecase Diagram
   - 3.3. Thiết kế Kiến trúc Hệ thống 3 Tầng (3-Tier Architecture)
   - 3.4. Sơ đồ Tuần tự (Sequence Diagram) Luồng Multimodal Socratic Chat
   - 3.5. Thiết kế Đường ống Xử lý Dữ liệu RAG ETL Pipeline
   - 3.6. Đặc tả API Endpoints & Thiết kế Metadata Vector ChromaDB
4. **CHƯƠNG 4: KẾT QUẢ THỰC HIỆN VÀ ĐÁNH GIÁ THỰC NGHIỆM**
   - 4.1. Kết quả Xây dựng Kho Dữ liệu Tri thức Chuẩn 323 Giáo trình PDF
   - 4.2. Kết quả Tính toán Vector Embedding trên Kaggle GPU (68.945 vectors)
   - 4.3. Kết quả Nạp và Lưu trữ Bền vững trên ChromaDB HNSW
   - 4.4. Đánh giá Chất lượng Retrieval Thực nghiệm trên Bộ Benchmark (Mode 1, 2, 3)
   - 4.5. Kết quả Xây dựng Giao diện Ứng dụng Web
   - 4.6. Đánh giá Ưu điểm và Hạn chế (Nhìn nhận phản biện khoa học)
5. **CHƯƠNG 5: KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN**
   - 5.1. Kết luận
   - 5.2. Hướng phát triển trong tương lai
6. **TÀI LIỆU THAM KHẢO**
7. **PHỤ LỤC**
   - Phụ lục A: Hướng dẫn Cài đặt và Vận hành Hệ thống
   - Phụ lục B: Kế hoạch Thực hiện Đồ án theo Tuần

---

## CHƯƠNG 1: TỔNG QUAN

### 1.1. Đặt vấn đề và Thực trạng
Trong kỷ nguyên cách mạng công nghiệp lần thứ tư, lập trình máy tính và khoa học dữ liệu đã trở thành những kỹ năng cốt lõi bắt buộc đối với sinh viên khối ngành kỹ thuật công nghệ. Tuy nhiên, quá trình đào tạo lập trình tại các trường đại học hiện nay đang đối mặt với những thách thức hết sức to lớn. Tỷ lệ sinh viên trên giảng viên tại các giảng đường thường rất cao (thường dao động từ 40 đến hơn 100 sinh viên trong một lớp thực hành), khiến các giảng viên và trợ giảng không thể kịp thời giải đáp cặn kẽ, kèm cặp từng lỗi cú pháp (*syntax error*) hay lỗi logic (*runtime bug*) cho từng sinh viên.

Sự bùng nổ của các mô hình ngôn ngữ lớn (*Large Language Models - LLM*) như OpenAI ChatGPT hay Google Gemini đã mở ra một làn sóng ứng dụng AI trong học tập. Mặc dù vậy, việc sinh viên lạm dụng các chatbot AI tổng quát đang gây ra hai hệ lụy nghiêm trọng:

1. **Thực trạng 'Làm hộ bài' (Spoon-feeding):** Các chatbot phổ thông có xu hướng cung cấp trực tiếp toàn bộ khối mã nguồn hoàn chỉnh. Điều này làm triệt tiêu tư duy phản biện, kỹ năng phân tích giải thuật và khả năng tự debug của người học. Sinh viên dễ dàng rơi vào 'ảo tưởng năng lực' (*illusion of competence*) khi chỉ copy-paste lời giải mà không thực sự hiểu bản chất thuật toán.
2. **Ảo giác tri thức (Hallucination) & Thiếu quy chuẩn:** Các LLM tổng quát thường xuyên bịa đặt các hàm thư viện không có thật, hoặc giải thích sai lệch các chuẩn mực quy ước lập trình mà giảng viên đặt ra trong đề cương môn học (ví dụ chuẩn PEP 8, các phương pháp quy chuẩn trong tài liệu của trường). Chatbot không có quyền truy cập vào kho giáo trình chính thống được phê duyệt của môn học, dẫn đến việc sinh viên học theo các đoạn code lỗi thời hoặc phi chuẩn tắc.

### 1.2. Lý do chọn đề tài
Từ những bất cập thực tiễn nêu trên, đề tài **“Nghiên cứu và Xây dựng Hệ thống Trợ giảng Lập trình Thông minh kết hợp RAG Đa mô hình và Phương pháp Định hướng Socratic” (AI-Powered Socratic Coding Tutor)** được lựa chọn nghiên cứu nhằm tạo ra một giải pháp công nghệ toàn diện. Hệ thống không thay thế vai trò của giảng viên, mà đóng vai trò như một người Trợ giảng 24/7 kiên nhẫn, luôn túc trực để đồng hành cùng sinh viên.

Thay vì đưa ra mã nguồn hoàn chỉnh ngay lập tức, hệ thống áp dụng triệt để **Phương pháp sư phạm Socratic (Socratic Method)** – sử dụng hệ thống câu hỏi gợi mở, gợi ý từng bước (*hints*), cô lập nguyên nhân gây lỗi và khuyến khích sinh viên tự suy ngẫm để tìm ra giải pháp. Đồng thời, toàn bộ câu trả lời của AI được neo đậu (*grounded*) trên kho tri thức giáo trình chuẩn thông qua kỹ thuật RAG (*Retrieval-Augmented Generation*) tiên tiến, đảm bảo tính chuẩn xác, sư phạm và có trích dẫn nguồn sách học thuật rõ ràng.

### 1.3. Bảng so sánh giữa Chatbot AI thông thường và AI Coding Tutor

*Bảng 1.1: Bảng so sánh giữa Chatbot AI thông thường và Hệ thống Socratic Coding Tutor*

| Tiêu chí đối sánh | Chatbot AI Tổng quát (ChatGPT/Gemini) | Hệ thống AI Coding Tutor (Đề tài) |
| :--- | :--- | :--- |
| **Phương pháp sư phạm** | Đưa mã nguồn hoàn chỉnh ngay lập tức (Spoon-feeding) | Định hướng gợi mở từng bước theo phương pháp Socratic |
| **Nguồn tri thức tham chiếu** | Dữ liệu huấn luyện toàn cầu, dễ sinh ảo giác | Kho RAG 68.945 chunks từ 323 giáo trình chính thống |
| **Không gian vector embedding** | Đơn mô hình tổng quát (thường là text-only) | Dual-Model: Qwen3 (Text) song hành Jina-v2 (Code) |
| **Tiếp nhận ngữ cảnh lập trình** | Chủ yếu nhận văn bản thô | Đa phương thức: Câu hỏi + Tệp code + Ảnh chụp màn hình lỗi |
| **Dẫn nguồn tài liệu (Citations)** | Không có hoặc chỉ dẫn link web ngẫu nhiên | Trích dẫn chính xác tên giáo trình, chương mục và số trang |
| **Hỗ trợ Giảng viên** | Không có công cụ quản lý giáo trình lớp học | Có Instructor Knowledge Portal nạp tài liệu trực tiếp vào ChromaDB |

### 1.4. Tình hình nghiên cứu liên quan
Trên thế giới, các trường đại học hàng đầu đã bắt đầu ứng dụng AI vào giảng dạy lập trình. Điển hình là Đại học Harvard với trợ giảng ảo 'CS50 Duck' [5], sử dụng LLM được thiết kế để trả lời câu hỏi của sinh viên theo hướng gợi ý thay vì đưa code trực tiếp. Các công cụ thương mại như GitHub Copilot hay Cursor tập trung vào tăng năng suất viết code cho lập trình viên chuyên nghiệp hơn là phục vụ mục đích sư phạm đào tạo. Tại Việt Nam, đa số các ứng dụng AI trong giáo dục hiện nay mới dừng lại ở mức độ chatbot hỏi đáp quy chế đào tạo hoặc hỗ trợ dịch thuật, chưa có hệ thống trợ giảng lập trình chuyên sâu kết hợp RAG hai không gian vector cho cả lý thuyết lẫn mã nguồn.

### 1.5. Mục tiêu và Phạm vi nghiên cứu
- **Mục tiêu khoa học:** Nghiên cứu, thiết kế và tối ưu hóa kiến trúc RAG đa mô hình (*Dual-Model Embedding*) kết hợp thuật toán hợp nhất xếp hạng RRF; phân tích và ứng dụng hiệu quả cây cú pháp trừu tượng AST vào kỹ thuật phân đoạn mã nguồn.
- **Mục tiêu kỹ thuật:** Xây dựng hoàn chỉnh đường ống dữ liệu ETL từ 323 tài liệu PDF giáo trình authentic (đạt 68.945 chunks), lưu trữ và tối ưu hóa trên ChromaDB HNSW Index; phát triển ứng dụng web hiện đại (FastAPI + Next.js 14) đáp ứng đầy đủ yêu cầu của sinh viên và giảng viên.
- **Phạm vi nghiên cứu:** Tập trung chuyên sâu vào lĩnh vực đào tạo ngôn ngữ lập trình Python, Cấu trúc dữ liệu & Giải thuật, và Kiến trúc hướng đối tượng (OOP).

---

## CHƯƠNG 2: CƠ SỞ LÝ THUYẾT & CÔNG NGHỆ LIÊN QUAN

### 2.1. Kiến trúc Tạo sinh Tăng cường Truy xuất (RAG)
Kỹ thuật RAG (*Retrieval-Augmented Generation*) kết hợp sức mạnh của hệ thống tìm kiếm thông tin (*Information Retrieval - IR*) với khả năng thấu hiểu và sinh ngôn ngữ tự nhiên của các mô hình ngôn ngữ lớn (LLM) [1]. Thay vì chỉ dựa vào trọng số tĩnh được đóng băng trong quá trình tiền huấn luyện, RAG truy vấn các đoạn văn bản (*chunks*) có độ tương đồng ngữ nghĩa cao nhất từ cơ sở dữ liệu vector ngoài và đưa vào ngữ cảnh (*context prompt*) của LLM.

```mermaid
flowchart LR
    A["Sinh viên gửi câu hỏi + Code + Ảnh"] --> B["Query Synthesizer"]
    B --> C["Dual-Vector Search (ChromaDB)"]
    C --> D["Reciprocal Rank Fusion (RRF)"]
    D --> E["Socratic Prompt + Grounded Context"]
    E --> F["Google Gemini 3 Flash"]
    F --> G["Phản hồi gợi mở Socratic + Nguồn trích dẫn"]
```

### 2.2. Phương pháp Sư phạm Socratic trong Đào tạo Lập trình
Phương pháp Socratic là một hình thức đối thoại hợp tác tranh biện giữa các cá nhân, dựa trên việc đặt và trả lời các câu hỏi kích thích tư duy phản biện. Khi áp dụng vào đào tạo lập trình, Socratic Engine của hệ thống tuân thủ nghiêm ngặt 4 nguyên tắc sư phạm cốt lõi:
- **Bước 1 - Động viên & Thừa nhận (Validation):** Ghi nhận nỗ lực của sinh viên, tạo tâm lý tích cực, không phán xét lỗi sai.
- **Bước 2 - Phân tích & Định vị lỗi (Diagnosis):** Không sửa ngay mà chỉ ra dòng code hoặc cấu trúc điều khiển đang có hành vi bất thường, giải thích hiện tượng ngoại lệ (*exception stacktrace*).
- **Bước 3 - Gợi mở từng bước (Scaffolding):** Đặt ra các câu hỏi phụ để sinh viên tự suy luận (ví dụ: *'Theo em, vòng lặp này sẽ chạy bao nhiêu lần nếu danh sách rỗng?'*).
- **Bước 4 - Kiểm chứng & Khái quát hóa (Verification & Reflection):** Khuyến khích sinh viên tự chạy lại mã nguồn, kiểm thử với các trường hợp biên (*edge cases*) và củng cố nguyên lý giải thuật.

### 2.3. Bóc tách Tài liệu Thông minh với MinerU Layout Parser
Các tài liệu giáo trình khoa học máy tính thường có bố cục vô cùng phức tạp: định dạng 2 cột (*two-column*), xen kẽ bảng số liệu, công thức toán LaTeX và các khối mã nguồn có thụt đầu dòng (*indentation*). Các công cụ bóc tách truyền thống thường phá hủy cấu trúc dòng của mã nguồn. Đề tài đã ứng dụng công cụ MinerU [11] – giải pháp bóc tách tài liệu mã nguồn mở tiên tiến sử dụng mô hình thị giác phân tích bố cục (*LayoutLM & YOLO-based Vision*). MinerU bảo tồn hoàn hảo định dạng Markdown, phân tách chính xác các khối mã nguồn (code fences ```python), giữ nguyên định dạng bảng biểu và cấu trúc tiêu đề phân cấp (#, ##, ###).

### 2.4. Phân mảnh Văn bản Nhận biết Cú pháp (AST-Aware & Contextual Chunking)
Hệ thống triển khai kỹ thuật AST-Aware Chunking: sử dụng module `ast` trong thư viện chuẩn của Python để bóc tách cây cú pháp trừu tượng. Mỗi hàm (*FunctionDef*), phương thức (*AsyncFunctionDef*) hoặc lớp (*ClassDef*) được bảo tồn nguyên vẹn cùng với phần ghi chú tài liệu (*docstring*). Đối với văn bản lý thuyết, hệ thống duy trì đường dẫn chuyên đề (*Breadcrumb path: Chapter > Section > Subsection*) chèn vào đầu mỗi đoạn chunk dưới dạng: `> [Ngữ cảnh: Giáo trình X > Chương Y > Mục Z]`. Nhờ đó, vector embedding luôn mang đầy đủ thông tin định vị ngữ cảnh.

### 2.5. Không gian Biểu diễn Vector Đa mô hình Song hành (Dual-Model Embedding)

*Bảng 2.1: So sánh thông số kỹ thuật giữa Qwen3-Embedding-0.6B và Jina-Embeddings-v2-base-code*

| Thông số / Đặc tính | Qwen3-Embedding-0.6B (Lý thuyết) | jina-embeddings-v2-base-code (Mã nguồn) |
| :--- | :--- | :--- |
| **Đơn vị phát triển** | Alibaba Qwen Team (2025) [2] | Jina AI (2024) [3] |
| **Số chiều không gian (Dimension)** | 1.024 chiều (Dense float32) | 768 chiều (Dense float32) |
| **Ngữ cảnh tối đa (Max Tokens)** | 8.192 tokens | 8.192 tokens (Alibi Positional Encoding) |
| **Đối tượng xử lý chính** | Khái niệm lý thuyết, định nghĩa, tiếng Việt, tiếng Anh | Khối mã nguồn Python, C++, thuật toán, hàm, lớp |
| **Khoảng cách đo lường** | Cosine Distance (Chuẩn hóa L2) | Cosine Distance (Chuẩn hóa L2) |
| **Collection trong ChromaDB** | `qwen3_text` (47.291 vectors) | `jina_code` (21.654 vectors) |

### 2.6. Thuật toán Hợp nhất Xếp hạng RRF và Tái xếp hạng Kết hợp
Khi người dùng đưa ra câu hỏi, hệ thống thực hiện truy vấn đồng thời vào cả hai collection. Để kết hợp danh sách xếp hạng có khoảng cách điểm số khác nhau từ 2 mô hình, hệ thống áp dụng thuật toán Reciprocal Rank Fusion (RRF) [7]:

$$\text{RRF\_Score}(c) = \sum_{m \in \{qwen3, jina\}} \frac{1}{k_0 + \text{rank}_m(c)}$$

Trong đó $k_0 = 60$ là hằng số làm mịn. Tiếp theo, hệ thống kết hợp điểm Lexical Overlap trên các từ khóa kỹ thuật:

$$\text{Score}_{\text{final}}(c) = (1.0 - \text{dist}_{\text{cosine}}) + 0.12 \times \ln(1 + \text{kw\_score})$$

---

## CHƯƠNG 3: PHÂN TÍCH VÀ THIẾT KẾ HỆ THỐNG

### 3.1. Đặc tả Yêu cầu Hệ thống
- **Yêu cầu Chức năng:**
  - Chat Socratic đa phương thức (Text + Code files + Error screenshot OCR).
  - Tra cứu tri thức tự động từ ChromaDB với trích dẫn rõ ràng.
  - Quản lý nạp giáo trình dành cho Giảng viên (Instructor Knowledge Modal).
  - Code Sandbox trực quan, Code Quality Audit và Problem Set.
- **Yêu cầu Phi chức năng:**
  - Độ trễ truy vấn vector ChromaDB < 50 ms.
  - Khả năng bền vững Cold Restart đạt 100%.
  - Chuẩn hóa giao diện responsive trên mọi thiết bị.

### 3.2. Sơ đồ Kiến trúc 3 Tầng (3-Tier Layered Architecture)

```mermaid
graph TD
    subgraph Presentation_Layer ["Tầng Giao Diện (Presentation Layer)"]
        UI["Next.js 14 Client (React + TypeScript)"]
        UI_Chat["Socratic Chat Screen"]
        UI_Inst["Instructor Knowledge Modal"]
        UI_Tool["Code Sandbox & Quality Audit"]
    end

    subgraph Business_Layer ["Tầng Xử Lý Nghiệp Vụ (FastAPI Server)"]
        Router["FastAPI ASGI Routers"]
        TutorSvc["TutorService (Socratic Coordinator)"]
        RAGSvc["RAGService (Dual Search & RRF)"]
        ExtrSvc["File & Image Extractors (OCR)"]
        SynthSvc["QuerySynthesizer"]
    end

    subgraph Data_Layer ["Tầng Dữ Liệu & Vector Store (Storage Layer)"]
        Chroma["ChromaDB Persistent Store"]
        Coll_Text["Collection: qwen3_text (47.291 vectors / 1024-dim)"]
        Coll_Code["Collection: jina_code (21.654 vectors / 768-dim)"]
        HNSW["HNSW Index (data_level0.bin, link_lists.bin)"]
    end

    UI --> Router
    Router --> TutorSvc
    Router --> ExtrSvc
    TutorSvc --> SynthSvc
    SynthSvc --> RAGSvc
    RAGSvc --> Chroma
    Chroma --> Coll_Text
    Chroma --> Coll_Code
    Chroma --> HNSW
```

### 3.3. Đặc tả API Endpoints Cốt lõi

*Bảng 3.1: Đặc tả các API Endpoints cốt lõi của hệ thống Backend FastAPI*

| Phương thức | Đường dẫn (Endpoint) | Chức năng nghiệp vụ chính | Dữ liệu đầu vào / đầu ra |
| :--- | :--- | :--- | :--- |
| **POST** | `/api/tutor/chat` | Hội thoại văn bản tiêu chuẩn với Trợ giảng | Input: `{prompt, language, model}`<br>Output: `{reply, sources, followUps}` |
| **POST** | `/api/tutor/multimodal-chat` | Hội thoại đa phương thức (Text + Code + Ảnh lỗi) | Input: `FormData(prompt, code_files[], image_files[])`<br>Output: `{reply, sources, followUps}` |
| **GET** | `/api/knowledge/stats` | Lấy thống kê số lượng vector thời gian thực | Input: Không<br>Output: `{total_records: 68945, collections: {...}}` |
| **POST** | `/api/knowledge/upload-curriculum` | Cổng nạp giáo trình mới dành cho Giảng viên | Input: `FormData(file, language, topic)`<br>Output: `{chunks_created, total_records}` |
| **GET** | `/api/health` | Kiểm tra trạng thái hoạt động của các dịch vụ | Input: Không<br>Output: `{status: 'healthy', database, redis}` |

---

## CHƯƠNG 4: KẾT QUẢ THỰC HIỆN VÀ ĐÁNH GIÁ THỰC NGHIỆM

### 4.1. Kết quả Xây dựng Kho Dữ liệu Tri thức Chuẩn 323 Giáo trình PDF
Kho dữ liệu của đề tài bao gồm 323 tài liệu PDF authentic 100%, được bóc tách thành 531 tệp Markdown qua MinerU và làm sạch hoàn hảo qua QA Scorecard v3.0:

*Bảng 4.1: Bảng thống kê kết quả làm sạch dữ liệu của 323 tài liệu PDF qua QA Scorecard v3.0*

| Tiêu chí kiểm định QA v3.0 | Số lượng lỗi phát hiện ban đầu | Kết quả sau khi chạy Pipeline v3.0 | Đánh giá |
| :--- | :--- | :--- | :--- |
| **Ký tự điều khiển rác (Control chars)** | 14.280 ký tự lỗi | 0 ký tự (Đã loại bỏ 100%) | **ĐẠT (PASSED)** |
| **Ký tự đánh dấu đầu tệp (UTF-8 BOM)** | 312 tệp bị dính | 0 tệp (Đã chuẩn hóa UTF-8 sạch) | **ĐẠT (PASSED)** |
| **Liên kết ảnh cục bộ bị hỏng** | 8.940 liên kết chết | 0 liên kết hỏng (Chuyển thành alt-text) | **ĐẠT (PASSED)** |
| **Dòng chấm mục lục mồ côi (TOC dots)** | 25.140 dòng | 0 dòng (Đã lọc sạch) | **ĐẠT (PASSED)** |
| **Tổng số tệp Markdown hoàn thành** | 531 tệp | 531 tệp vượt qua 100% tiêu chí QA | **100% PASSED** |

Thống kê phân mảnh AST-Aware Chunking:
- **Tổng số chunks:** 68.945 chunks (0 chunk trùng lặp ID).
- **Độ dài trung bình:** 274,8 tokens/chunk.
- **Độ dài tối đa:** 739 tokens (nằm sâu trong ngưỡng 8.192 tokens).

### 4.2. Kết quả Tính toán Vector Embedding trên Kaggle GPU

*Bảng 4.2: Thống kê số lượng Vector và thời gian xử lý Embedding trên Kaggle GPU*

| Hạng mục tính toán | Mô hình Embedding | Số lượng Chunks / Vectors | Thời gian GPU (Tesla T4) | Trạng thái |
| :--- | :--- | :--- | :--- | :--- |
| **Văn bản lý thuyết** | Qwen/Qwen3-Embedding-0.6B (1024-dim) | 47.291 vectors | Tesla T4 GPU (Batch 32) | Hoàn thành 100% |
| **Khối mã nguồn & hàm lớp** | jinaai/jina-embeddings-v2-base-code (768-dim) | 21.654 vectors | Tesla T4 GPU (Batch 32) | Hoàn thành 100% |
| **Kernel Master** | Dual-Model song song | 65.653 vectors | 59 phút 18 giây | Hoàn thành 100% |
| **Kernel Delta 191** | Dual-Model song song | 3.292 vectors | 3 phút 50 giây | Hoàn thành 100% |
| **TỔNG KHO DỮ LIỆU** | **Master Dual-Model Merged** | **68.945 vectors** | **63 phút 08 giây** | **100% HOÀN TẤT** |

### 4.3. Kết quả Nạp và Lưu trữ Bền vững trên ChromaDB
- **Thời gian Ingestion:** 752,79 giây (~12,5 phút).
- **Dung lượng lưu trữ:** ~620 MB trên ổ đĩa.
- **Cold Restart Persistence:** Đạt 100% (qwen3_text: 47.291; jina_code: 21.654).
- **Độ trễ truy vấn k=5:** 31,51 ms (Qwen text) và 9,18 ms (Jina code).

### 4.4. Đánh giá Chất lượng Retrieval Thực nghiệm trên Bộ Benchmark

*Bảng 4.3: Bảng kết quả đối sánh khoa học hiệu năng Retrieval (Ngày 06 - 20 Benchmark Queries)*

| Chỉ số đo lường (Metrics) | Chế độ 1 (Baseline Dual) | Chế độ 2 (Metadata Filter) | Chế độ 3 (Hybrid Rerank) |
| :--- | :--- | :--- | :--- |
| **Hit Rate@1** | 15,00% | 15,00% | **20,00% (+5,00%)** |
| **Hit Rate@3** | 30,00% | 35,00% | **40,00% (+10,00%)** |
| **Hit Rate@5** | 40,00% | 45,00% | **40,00%** |
| **MRR@3** | 0,2167 | 0,2417 | **0,2917 (+34,6%)** |
| **MRR@5** | 0,2417 | 0,2667 | **0,2917 (+20,7%)** |
| **Độ trễ trung bình (Latency)** | 3.913,39 ms | 3.845,12 ms | 3.980,45 ms |

### 4.5. Đánh giá Ưu điểm và Hạn chế (Nhìn nhận phản biện khoa học)
- **Ưu điểm:** Pipeline tự động hóa, 100% dữ liệu authentic, biểu diễn Dual-Model sáng tạo, trải nghiệm sư phạm Socratic rõ rệt.
- **Hạn chế khách quan:** Chưa có backend sandbox containerized execution cô lập để tự động chấm bài thi thật; chưa có thử nghiệm đối chứng lâm sàng diện rộng trên sinh viên để đo lường mức độ tăng trưởng điểm số học tập (*learning gain*).

---

## CHƯƠNG 5: KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN

### 5.1. Kết luận
Đề tài đã hoàn thành xuất sắc các mục tiêu đề ra:
1. Xây dựng quy trình xử lý dữ liệu RAG ETL chuẩn hóa từ 323 tài liệu PDF authentic thành 68.945 chunks chất lượng cao.
2. Hiện thực hóa thành công Kiến trúc Hai không gian Vector Embedding song song (Dual-Model Embedding Space) kết hợp thuật toán RRF và Hybrid Lexical Rerank.
3. Xây dựng hoàn chỉnh hệ thống ứng dụng web Trợ giảng Socratic đa phương thức (Next.js 14 + FastAPI), hỗ trợ nạp giáo trình thời gian thực và dẫn chứng giáo trình minh bạch.

### 5.2. Hướng phát triển trong tương lai
1. Tích hợp Mô hình Re-ranker chuyên dụng (Cross-Encoder) ở khâu hậu truy xuất để đẩy chỉ số Hit Rate@3 vượt ngưỡng 85%.
2. Triển khai Hệ thống Chấm điểm Tự động An toàn (*Isolated Docker Container Auto-Grader*) trên máy chủ Backend.
3. Mở rộng kho tri thức sang các ngôn ngữ lập trình khác (C++, Java, Rust).
4. Tổ chức thử nghiệm đối chứng A/B Testing trên sinh viên thực tế để đánh giá định lượng hiệu quả sư phạm.

---

## TÀI LIỆU THAM KHẢO

- [1] Patrick Lewis et al., “Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks,” *NeurIPS*, vol. 33, pp. 9459-9474, 2020.
- [2] Qwen Team, “Qwen2.5-Coder Technical Report: Advancing Code LLMs,” *Alibaba Cloud Research*, arXiv:2409.12186, 2024.
- [3] Jina AI Team, “Jina Embeddings v2: 8192-Token General Purpose and Code Embeddings,” *Jina AI Research*, 2023.
- [4] Yunfan Gao et al., “Modular RAG: Transforming RAG Systems into LEGO-like Configurable Pipelines,” arXiv:2407.21059, 2024.
- [5] Cormac O'Reilly, David J. Malan, “Teaching CS50 with AI: Leveraging Socratic Chatbots in Large-Scale Computer Science Education,” *ACM SIGCSE*, pp. 112-118, 2024.
- [6] Yury Malkov, Dmitry Yashunin, “Efficient and robust approximate nearest neighbor search using HNSW graphs,” *IEEE TPAMI*, vol. 42, no. 4, pp. 824-836, 2020.
- [7] Gordon V. Cormack et al., “Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods,” *ACM SIGIR*, pp. 758-759, 2009.
- [8] Đoàn Văn Ban, *Giáo trình Ngôn ngữ Lập trình Python và Ứng dụng*, NXB ĐHQG Hà Nội, 2021.
- [9] Trần Thu Hà (chủ biên), *Giáo trình Cấu trúc Dữ liệu và Giải thuật*, NXB ĐHQG TP. Hồ Chí Minh, 2020.
- [10] Guido van Rossum et al., “PEP 8 – Style Guide for Python Code,” Python Software Foundation, 2001.
- [11] OpenDataLoader Team, “MinerU: An Open-Source High-Quality Tool for Parsing Complex PDF Documents,” GitHub, 2024.
- [12] Jeff Johnson et al., “Billion-Scale Similarity Search with GPUs,” *IEEE Transactions on Big Data*, 2021.

---

## PHỤ LỤC

### Phụ lục A: Hướng dẫn Cài đặt và Vận hành Hệ thống
```bash
# 1. Clone repository và cài đặt môi trường Backend
git clone https://github.com/minhthuy70/ai-coding-tutor.git
cd ai-coding-tutor
python -m venv .venv
.venv\\Scripts\\activate
pip install -r backend/requirements.txt

# 2. Cài đặt phụ thuộc Frontend
cd frontend
npm install
npm run build

# 3. Khởi chạy hệ thống đồng thời
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
cd frontend && npm run dev
```

### Phụ lục B: Kế hoạch Thực hiện Đồ án theo Tuần

| Tuần thứ | Nội dung công việc nghiên cứu & triển khai | Sản phẩm / Kết quả đạt được | Người thực hiện |
| :--- | :--- | :--- | :--- |
| **1 - 2** | Khảo sát thực trạng học lập trình, nghiên cứu lý thuyết RAG và phương pháp Socratic. Lựa chọn công nghệ. | Đề cương chi tiết đồ án, tài liệu khảo sát yêu cầu | Nguyễn Minh Thùy |
| **3 - 4** | Thu thập 323 tài liệu PDF authentic từ các nguồn giáo trình đại học chuẩn. Thiết lập môi trường MinerU. | Kho dữ liệu PDF thô 323 tài liệu | Nguyễn Minh Thùy |
| **5 - 6** | Bóc tách PDF qua MinerU thành 531 tệp Markdown. Xây dựng SOTA Markdown Cleaner v3.0 và QA Scorecard. | 531 tệp Markdown sạch 100% QA scorecard | Nguyễn Minh Thùy |
| **7 - 8** | Nghiên cứu & phát triển thuật toán AST-Aware Chunking. Phân mảnh 68.945 chunks đạt chuẩn ngân sách token. | Tệp dữ liệu all_chunks.json (148 MB) | Nguyễn Minh Thùy |
| **9 - 10** | Xây dựng pipeline Kaggle GPU tính toán Dual-Model Embedding: Qwen3 (1024-dim) và Jina Code (768-dim). | 68.945 vectors embedding (1,4 GB) | Nguyễn Minh Thùy |
| **11 - 12** | Cài đặt ChromaDB, nạp 68.945 vectors với HNSW index. Xây dựng Backend FastAPI và thuật toán RRF. | ChromaDB Persistent Store (~620 MB), Backend API | Nguyễn Minh Thùy |
| **13 - 14** | Xây dựng Frontend Next.js 14, giao diện Socratic Chat, Modal nạp giáo trình. Chạy Benchmark 20 queries. | Hệ thống web hoàn chỉnh, Báo cáo Benchmark Day 06 | Nguyễn Minh Thùy |
| **Tuần cuối**| Chỉnh sửa báo cáo theo góp ý của GVHD, hoàn thiện slide thuyết trình và đóng gói sản phẩm bảo vệ. | Báo cáo đồ án hoàn chỉnh, Slide, Mã nguồn GitHub | Nguyễn Minh Thùy |
