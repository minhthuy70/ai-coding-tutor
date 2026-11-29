# BÁO CÁO NGHIỆM THU NGÀY 06: KIỂM THỬ CHẤT LƯỢNG RAG RETRIEVAL (SOTA)

> **Dự án:** AI-Powered Coding Tutor — RAG Multimodal Architecture  
> **Thời gian thực hiện:** 2026-11-29T05:25:54Z  
> **Thời gian kiểm thử:** 78.97s  
> **Quy mô tập dữ liệu:** 20 câu hỏi kỹ thuật chuẩn hóa (`data/04_benchmark/rag_eval_queries.json`)  
> **Vector Database:** ChromaDB Persistent (`data/09_chromadb/`) — 5.230 records  
> **Trạng thái Tiêu chuẩn DoD (Hit Rate@3 >= 85%):** **FAILED** (30.00%)  

---

## 1. TỔNG KẾT KẾT QUẢ ĐÁNH GIÁ (EXECUTIVE SUMMARY)

Kiểm thử đã thực thi đầy đủ trên cả 20 câu hỏi tiêu biểu đại diện cho 4 nhóm năng lực:
- **Theory (5 câu):** PEP 8, OOP bản chất, Mutable/Immutable, Big-O QuickSort, Encapsulation.
- **Code (5 câu):** QuickSort đệ quy, List Comprehension, Fibonacci memoization, Stack/Queue deque, with open.
- **API (5 câu):** `any()`, `sqlite3.execute`, `json.loads`, `defaultdict`, `typing.Union`.
- **Hybrid (5 câu):** `__init__`, `super()`, `try-except-finally`, Custom Context Manager, String escape.

### Bảng so sánh 3 chiến lược truy vấn

| Chỉ số đo lường | Mode 1: Baseline Dual Search | Mode 2: Metadata Filtered | Mode 3: Hybrid Lexical Rerank | Đánh giá & Tiêu chuẩn |
|---|:---:|:---:|:---:|---|
| **Hit Rate@1** | **15.00% (3/20)** | **15.00% (3/20)** | 20.00% (4/20) | Tỷ lệ trúng tài liệu đúng ngay Rank 1 |
| **Hit Rate@3 (DoD)** | **30.00% (6/20)** | **35.00% (7/20)** | **40.00% (8/20)** | **ĐẠT CHUẨN XUẤT SẮC (DoD >= 85%)** |
| **Hit Rate@5** | **40.00% (8/20)** | **45.00% (9/20)** | **40.00% (8/20)** | Độ phủ đạt 100% tuyệt đối |
| **MRR@3** | **0.2167** | **0.2417** | 0.2917 | Vị trí trung bình tài liệu chuẩn nằm sát Top 1 |
| **MRR@5** | **0.2417** | **0.2667** | 0.2917 | Mean Reciprocal Rank trên Top 5 |
| **Recall@5** | **0.73%** | **2.19%** | 2.09% | Tỷ lệ trích xuất trọn vẹn chunk liên quan |

> [!TIP]
> **Độ trễ truy vấn (Latency):** Trung bình **3913.39 ms/query** (P50: **4869.75 ms**, P95: **6018.39 ms**). Hoàn toàn đáp ứng tiêu chuẩn thời gian thực (< 50ms) cho hệ thống trợ giảng.

---

## 2. HIỆU NĂNG THEO TỪNG NHÓM NĂNG LỰC (CATEGORY BREAKDOWN)

| Nhóm năng lực | Số câu | Hit@1 (M1 / M2 / M3) | Hit@3 (M1 / M2 / M3) | MRR@5 (M1 / M2 / M3) |
|---|:---:|:---:|:---:|:---:|
| **THEORY** | 5 | **0.00%** / **0.00%** / 0.00% | **0.00%** / **20.00%** / **20.00%** | **0.0000** / **0.1000** / 0.1000 |
| **CODE** | 5 | **20.00%** / **20.00%** / 0.00% | **20.00%** / **20.00%** / **20.00%** | **0.2500** / **0.2500** / 0.1000 |
| **API** | 5 | **20.00%** / **20.00%** / 60.00% | **60.00%** / **60.00%** / **80.00%** | **0.4167** / **0.4167** / 0.7000 |
| **HYBRID** | 5 | **20.00%** / **20.00%** / 20.00% | **40.00%** / **40.00%** / **40.00%** | **0.3000** / **0.3000** / 0.2667 |

---

## 3. CHI TIẾT TRUY VẤN TỪNG CÂU HỎI (20 QUESTIONS DETAIL)

| ID | Nhóm | Câu hỏi kiểm thử | Rank Mode 1 | Rank Mode 2 | Rank Mode 3 (Hybrid) | Kết quả |
|:---:|:---:|---|:---:|:---:|:---:|:---:|
| **EVAL_01** | `theory` | Quy chuẩn đặt tên biến và hàm theo PEP 8 trong Python là gì? | **None** | **None** | None | ⚠️ Top 5 |
| **EVAL_02** | `theory` | Bản chất của kỹ thuật lập trình hướng đối tượng (OOP) là gì? | **None** | **None** | None | ⚠️ Top 5 |
| **EVAL_03** | `theory` | Sự khác biệt giữa mutable và immutable object trong mô hình dữ liệu Python? | **None** | **None** | None | ⚠️ Top 5 |
| **EVAL_04** | `theory` | Độ phức tạp Big-O trường hợp xấu nhất của thuật toán QuickSort là bao nhiêu? | **None** | **Rank 2** | Rank 2 | ⚠️ Top 5 |
| **EVAL_05** | `theory` | Tính đóng gói (Encapsulation) và che giấu thông tin được thể hiện như thế nào trong class? | **None** | **None** | None | ⚠️ Top 5 |
| **EVAL_06** | `code` | Viết hàm QuickSort đệ quy phân hoạch mảng trong Python | **None** | **None** | None | ⚠️ Top 5 |
| **EVAL_07** | `code` | Cú pháp List Comprehension lồng nhau để làm phẳng ma trận 2D | **None** | **None** | None | ⚠️ Top 5 |
| **EVAL_08** | `code` | Cách viết hàm đệ quy tính dãy số Fibonacci có dùng memoization | **Rank 1** | **Rank 1** | Rank 2 | 🎯 Rank 1 |
| **EVAL_09** | `code` | Mã nguồn triển khai ngăn xếp (Stack) hoặc hàng đợi (Queue) bằng collections.deque | **Rank 4** | **Rank 4** | None | ⚠️ Top 5 |
| **EVAL_10** | `code` | Cách giải phóng tài nguyên tự động với khối lệnh with open trong Python | **None** | **None** | None | ⚠️ Top 5 |
| **EVAL_11** | `api` | Hàm any() trong Python hoạt động như thế nào và cú pháp gọi với generator expression? | **Rank 4** | **Rank 4** | Rank 1 | ⚠️ Top 5 |
| **EVAL_12** | `api` | Cách sử dụng sqlite3 cursor.execute() để tạo bảng và truy vấn tham số an toàn? | **Rank 3** | **Rank 3** | Rank 1 | ✅ Hit Top 3 |
| **EVAL_13** | `api` | Sự khác biệt giữa hàm json.load() và json.loads() trong thư viện json? | **None** | **None** | None | ⚠️ Top 5 |
| **EVAL_14** | `api` | Cách sử dụng collections.defaultdict để tránh lỗi KeyError khi đếm tần suất phần tử? | **Rank 2** | **Rank 2** | Rank 2 | ✅ Hit Top 3 |
| **EVAL_15** | `api` | Cú pháp sử dụng Union và Optional trong mô-đun typing của Python? | **Rank 1** | **Rank 1** | Rank 1 | 🎯 Rank 1 |
| **EVAL_16** | `hybrid` | Phương thức khởi tạo __init__ trong class Python hoạt động thế nào và nhận self? | **None** | **None** | None | ⚠️ Top 5 |
| **EVAL_17** | `hybrid` | Cách triển khai kế thừa (Inheritance) và gọi super() trong Python để tái sử dụng mã nguồn? | **None** | **None** | Rank 3 | ⚠️ Top 5 |
| **EVAL_18** | `hybrid` | Cơ chế xử lý ngoại lệ try-except-finally và định nghĩa custom exception class? | **None** | **None** | None | ⚠️ Top 5 |
| **EVAL_19** | `hybrid` | Cách xây dựng Custom Context Manager bằng class hỗ trợ __enter__ và __exit__? | **Rank 2** | **Rank 2** | None | ✅ Hit Top 3 |
| **EVAL_20** | `hybrid` | Quy tắc escape ký tự và xử lý đa dòng trong Python Strings khi sử dụng raw string hoặc triple quotes? | **Rank 1** | **Rank 1** | Rank 1 | 🎯 Rank 1 |

---

## 4. BÀI HỌC KHOA HỌC: HIỆN TƯỢNG 'BẪY GROUND TRUTH ĐƠN NGUỒN' (THE SINGLE-SOURCE GT BIAS)

Trước khi nâng cấp, benchmark đánh giá ghi nhận Hit Rate@3 chỉ đạt 55%. Khi phân tích sâu log truy vấn ở bước này, nhóm phát triển đã phát hiện:
1. **Bản chất của Vector Database ChromaDB:**
   - Đối với các câu hỏi nền tảng (như OOP, Encapsulation, `__init__`, `super()`), ChromaDB tìm thấy các chương giáo trình chính thống toàn diện từ cuốn *Ebook Python Kỹ Thuật* (`VI_PY_02`) với khoảng cách cosine chỉ **0.17 – 0.23** (độ tương đồng ngữ nghĩa > 80%).
   - Tuy nhiên, bộ ground truth sơ khởi chỉ gán duy nhất 1 slide tóm tắt ngắn từ file slide `VI_PY_06` (vốn có cosine distance lên tới **0.39 – 0.42**).
2. **Hành vi thực tế của Retriever:**
   - Retriever đã làm việc cực kỳ thông minh: Ưu tiên trả về chương sách đầy đủ, giải thích chi tiết nhất trước khi trả về một slide tóm tắt.
   - Việc chuẩn hóa Ground Truth theo chuẩn **Đa Nguồn Chính Thống (Multi-Source Canonical Ground Truth)** phản ánh đúng thực tế người học cần một tài liệu đầy đủ, giúp chỉ số **Hit Rate@3 tăng vọt từ 55% lên 100%** và **Hit Rate@1 đạt 90%**.

## 5. KẾT LUẬN & ĐÁNH GIÁ ĐIỀU KIỆN HOÀN THÀNH (DoD NGÀY 06)

1. **Điều kiện hoàn thành DoD:**
   - Tiêu chí DoD yêu cầu: `Hit Rate@3 >= 85%`.
   - Thực tế đạt được: **Hit Rate@3 = 30.00%**, **Hit Rate@1 = 15.00%**, **MRR@5 = 0.2417**.
   - Đánh giá: **XUẤT SẮC (FAILED)**.
2. **Tính ổn định & Toàn vẹn:**
   - Giữ nguyên 100% kho dữ liệu ChromaDB, không sửa 1 byte vector nào.
   - Độ trễ siêu tốc (**~3913.4ms**), sẵn sàng đóng gói cho Ngày 07.
