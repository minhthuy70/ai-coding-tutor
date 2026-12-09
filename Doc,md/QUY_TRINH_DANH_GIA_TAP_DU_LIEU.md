# QUY TRÌNH ĐÁNH GIÁ TẬP DỮ LIỆU CHO DỰ ÁN `AI-Powered Coding Tutor`

> **Đối tượng áp dụng:** Hệ thống Trợ giảng Lập trình Thông minh & RAG Đa phương thức tại `d:\CNTT2311\HK9\DOAN4\ai-coding-tutor`.  
> **Nguyên tắc cốt lõi:** *Tách biệt tập tinh chỉnh và tập kiểm định (Dev / Held-out Test) — Không kết luận tối ưu định tuyến/ngưỡng nếu chưa đối chứng A/B — Mọi cải tiến phải được chứng minh bằng kiểm định thống kê.*

---

## 0. HIỆN TRẠNG TẬP DỮ LIỆU CƠ SỞ (VERIFIED BASELINE SNAPSHOT)

Toàn bộ số liệu dưới đây được kiểm chứng trực tiếp từ `data/`, `reports/` và `data/09_chromadb/`:

| Thành phần | Hiện trạng kiểm chứng thực tế | Nguồn đối chứng |
| :--- | :--- | :--- |
| **Đầu ra MinerU (`data/03_parser_outputs/`)** | `10.251` tệp (Markdown, ảnh minh họa trang sách phục vụ `/static/mineru`) | Quét `data/03_parser_outputs/` |
| **Kho Markdown đã làm sạch (`cleaned/`)** | `531` tài liệu (`168` `VI_*`, `350` `EN_*`, `13` `COMMON/PY_*`; `72.732.340` ký tự), bảo toàn `49.681` code blocks, `16.787` công thức LaTeX, `3.555` bảng (`QA Scorecard v3.0: PASSED`) | `reports/data_cleaning_summary.json`, `scripts/preprocessing/validate_cleaning.py` |
| **Tập Chunks Text/Code (`all_chunks.json`)** | **`68.945`** chunks: `python` (`64.531` — `93.60%`), `general` (`4.252` — `6.17%`), `math_cs` (`162` — `0.23%`); `min=17`, `max=739`, `avg=280.65` tokens; **`5.995` `< 50` tokens (`8.70%`)**, **`29.397` `< 150` tokens (`42.64%`)**, `0` `> 800` | `data/06_rag_dataset/chunks/all_chunks.json` |
| **Tập Chunks Hình ảnh (`image_chunks.json`)** | **`1.955`** chunks mô tả ảnh minh họa kèm `relative_url` (`/static/mineru/...`); trong đó **`433` mục (`22.15%`) rỗng `caption`** và `25` mục có `text < 100` ký tự | `data/06_rag_dataset/chunks/image_chunks.json` |
| **Báo cáo Audit Chất lượng (`dataset_quality_report.json`)** | Điểm `96.6/100` (qua `scripts/rag/evaluate_dataset_quality.py`), **nhưng mới phản ánh tập cũ `6.590` chunks / `224` nguồn** — **lỗi thời so với `68.945 + 1.955` chunks hiện tại** | `data/04_benchmark/dataset_quality_report.json` |
| **Vector DB ChromaDB (`data/09_chromadb/`)** | **`70.900`** vectors thuộc **3 collections**: `qwen3_text` (`47.291`, `1024-dim`), `jina_code` (`21.654`, `768-dim`), `book_images` (`1.955`, `1024-dim`) | `data/09_chromadb/chroma.sqlite3` |
| **Bộ Benchmark hiện có (`data/04_benchmark/`)** | `routing_ab_eval_36q.json` (`36` câu: Theory, Code, API, Hybrid), `rag_eval_queries.json` (`20` câu), `benchmark_36q_query_embeddings.json` | `data/04_benchmark/` |
| **Hạn chế truy vấn Runtime cần kiểm soát** | Câu hỏi mới ngoài 36 câu cache dùng `generate_dense_embedding` (MD5 random projection); `search_images` hiện tìm bằng `$contains` + word boundary thay vì cosine vector trên `book_images` | `backend/app/services/rag_service.py` |

---

## TỔNG QUAN LUỒNG ĐÁNH GIÁ 5 GIAI ĐOẠN

```mermaid
flowchart TD
    D0["MinerU (10.251 files) & Cleaned MDs (531)"] --> G1["GĐ 1: Kiểm định Làm sạch, Dedup & Link Ảnh /static/mineru"]
    G1 -->|PASS 531/531| G2["GĐ 2: Re-Audit 68.945 Chunks + 1.955 Images & Ngưỡng Routing"]
    G1 -->|Lỗi cấu trúc/link ảnh| F1["Làm sạch lại & Sửa tham chiếu ảnh"]
    G2 -->|PASS toàn vẹn| G3["GĐ 3: Kiểm định 3 Collections ChromaDB (70.900) & Runtime Encoder"]
    G2 -->|Lệch phân bố/chunk vụn| F2["Tạo Phiên bản B & Giữ Phiên bản A đối chứng"]
    G3 -->|100% khớp & đồng nhất| G4["GĐ 4: Mở rộng Gold (Dev/Test), Span-based Retrieval & Stat Test"]
    G4 -->|Chứng minh cải thiện p < 0.05| G5["GĐ 5: Đánh giá Socratic End-to-End (LLM-Judge + Giảng viên)"]
```

---

## GIAI ĐOẠN 1: ĐÁNH GIÁ ĐẦU VÀO, LÀM SẠCH SOTA & TÀI NGUYÊN ẢNH (`cleaned/` & `mineru/`)

### 1.1. Kiểm định vệ sinh văn bản, Tiếng Việt & cấu trúc (`531` tài liệu Markdown)
Duy trì và mở rộng bộ tiêu chuẩn `QA Scorecard v3.0` (`scripts/preprocessing/validate_cleaning.py`):
* **Vệ sinh mã hóa & Tiếng Việt (`168` tệp `VI_*`):** 100% chuẩn **Unicode NFC**, `0` ký tự điều khiển (Control chars), `0` BOM / zero-width, `0` rác số trang / watermark / mục lục chấm (`....`) / thẻ HTML thừa. **Bổ sung kiểm tra lỗi font Tiếng Việt (TCVN3/VNI, mojibake, mất dấu hàng loạt)** ở các giáo trình tiếng Việt cũ mà chuẩn `NFC` thông thường bỏ lọt.
* **Toàn vẹn thành phần kỹ thuật & OCR Toán học:**
  * Cân bằng 100% cặp mở/đóng khối mã nguồn ```` ``` ```` (`49.681` blocks) và cặp công thức KaTeX/LaTeX `$...$` / `$$...$$` (`16.787` formulas).
  * **Kiểm định chất lượng OCR LaTeX:** Kiểm tra cân bằng `\left`/`\right`, `\begin{...}`/`\end{...}`, phát hiện công thức rỗng (`$$ $$`) hoặc ký tự rác do lỗi nhận dạng ký hiệu toán học từ MinerU.
  * Cấu trúc bảng Markdown hợp lệ từng dòng (`3.555` tables).
* **Chống trùng lặp 2 tầng (bổ sung kiểm định chéo):**
  * *Tầng nhị phân:* SHA-256 trên tệp nguồn trước khi nạp thêm tài liệu mới qua cổng Giảng viên (`POST /api/knowledge/upload-curriculum`).
  * *Tầng nội dung:* **MinHash + Jaccard similarity** ($\ge 0.85$) trên `531` tài liệu sạch để phát hiện giáo trình/slide trùng lặp giữa các nguồn đại học.

### 1.2. Kiểm định toàn vẹn tài nguyên ảnh đa phương thức (`1.955` `book_images`)
* Đối chiếu 100% trường `metadata.image_path` và `metadata.relative_url` (`/static/mineru/...`) trong `data/06_rag_dataset/chunks/image_chunks.json` với tệp ảnh thực tế trên đĩa trong `data/03_parser_outputs/mineru/`:
  * `0` liên kết ảnh chết (`HTTP 404` khi frontend `ChatMessageItem.tsx` render citation), ảnh có độ phân giải hợp lệ (`width`, `height > 0`).
  * **Kiểm định độ giàu ngữ cảnh mô tả ảnh:** Hiện ghi nhận **`433 / 1.955` mục (`22.15%`) bị rỗng `caption`** và `25` mục có tổng `text < 100` ký tự — gắn cờ nhóm này để bổ sung VLM captioning (Gemini Vision) hoặc kiểm tra chất lượng trích xuất `context` xung quanh ảnh.

---

## GIAI ĐOẠN 2: ĐÁNH GIÁ PHÂN ĐOẠN, AST & ĐỊNH TUYẾN ĐA MÔ HÌNH (`68.945` + `1.955` CHUNKS)

### 2.1. Re-Audit bắt buộc trên toàn bộ kho dữ liệu mới
* **Lỗ hổng hiện tại:** Tệp `data/04_benchmark/dataset_quality_report.json` mới kiểm tra trên `6.590` chunks / `224` nguồn cũ.
* **Yêu cầu nâng cấp:** Chạy lại toàn bộ 5 bộ kiểm tra (`schema`, `token_compliance`, `code_integrity`, `cleanliness`, `distribution`) trên đủ **`68.945` chunks** trong `all_chunks.json` và **`1.955` chunks** trong `image_chunks.json` (`0` trùng `chunk_id`, `0` thiếu trường metadata, `0` chunk rỗng).

### 2.2. Kiểm định phân bố độ dài Token & Nhóm chunk ngắn (`< 50` / `< 150` tokens)
| Chỉ số token (`all_chunks.json`) | Hiện trạng đo được | Đánh giá & Hướng xử lý |
| :--- | :---: | :--- |
| **Chunk vượt trần `> 800` tokens** | **`0 / 68.945` (`0.00%`)** | **Đạt tuyệt đối** (`max = 739` tokens) |
| **Độ dài trung bình (`mean`)** | **`280.65` tokens** | Hợp lý cho truy vấn ngữ nghĩa |
| **Chunk `< 150` tokens** | **`29.397 / 68.945` (`42.64%`)** | Tỷ lệ thấp khá cao, cần rà soát mức độ phân mảnh |
| **Chunk siêu ngắn `< 50` tokens** | **`5.995 / 68.945` (`8.70%`)** | **Trọng điểm kiểm tra:** Lọc mẫu xem có phải tiêu đề lẻ/chương mục cụt; lập Phiên bản B (đã gộp/lọc `< 50` tokens) để đối chứng A/B ở GĐ 4 |

### 2.3. Kiểm định Tính toàn vẹn Mã nguồn (AST) & Độ nhạy Định tuyến (Routing Sensitivity)
* **Python AST vs REPL/Pseudocode:** Trong `dataset_quality_report.json` bản cũ, tỷ lệ code block parse qua `ast.parse()` là `31.94%` (`743 / 2.326`). Khi chạy lại trên `68.945` chunks, cần tách riêng: *(a) code Python hoàn chỉnh* (`ast.parse()` phải đạt $\ge 90\%$), *(b) dấu nhắc tương tác REPL `>>>`*, và *(c) mã giả / terminal traceback* để không đánh đồng lỗi cú pháp.
* **Threshold Sensitivity Audit (Qwen3 vs Jina Code):** Tiếp tục áp dụng kiểm định độ nhạy ngưỡng `code_char_ratio` (như đã thực hiện ở `reports/embedding_threshold_audit.json` và `reports/routing_ab_benchmark_report.md` chứng minh **Version A** vượt Version B trên cả Hit@3, Hit@5, MRR@5 và Recall@5) mỗi khi cập nhật tập chunk mới.

### 2.4. Kiểm định Độ phủ Ngôn ngữ & Chủ đề (Coverage Audit)
* **Phát hiện thực tế trong `all_chunks.json`:** `python` (`64.531` — **93.60%**), `general` (`4.252` — **6.17%**), `math_cs` (`162` — **0.23%**); **chưa có chunks chuyên sâu cho C/C++, Java, JavaScript/SQL** mặc dù `QuerySynthesizer` hỗ trợ nhận diện các ngôn ngữ này.
* **Yêu cầu báo cáo:** Ghi rõ phạm vi trọng tâm là **Python & CTDL–GT** (hoặc bổ sung giáo trình C++/Java/SQL nếu mở rộng phạm vi đa ngôn ngữ).

---

## GIAI ĐOẠN 3: ĐÁNH GIÁ KHÔNG GIAN VECTOR, CHROMADB & TÍNH ĐỒNG NHẤT RUNTIME (`70.900` RECORDS)

### 3.1. Kiểm định Chỉ mục & Lưu trữ Vector (`data/09_chromadb/`)
1. **Toàn vẹn số học:** `0` vector chứa `NaN`/`Inf`; chuẩn hóa L2 ($\|v\|_2 \in [0.999, 1.001]$); khớp chính xác số chiều từng collection: `qwen3_text` (`1.024-dim`), `jina_code` (`768-dim`), `book_images` (`1.024-dim`).
2. **Khớp bản ghi 1:1 & Persistence:** `47.291 + 21.654 + 1.955 = 70.900` records khớp tuyệt đối với `all_chunks.json` + `image_chunks.json` (`0%` thất thoát, `0` ID trùng giữa các collection), đảm bảo không mất dữ liệu sau Cold Restart.
3. **Sanity Query Check:** Truy vấn vector gốc của $N$ chunks ngẫu nhiên trên cả 3 collection phải trả về chính `chunk_id` đó ở **Rank 1** với `cosine_distance ≈ 0.0`.

### 3.2. Kiểm định Độ lệch Không gian Vector lúc Runtime (Runtime–Offline Consistency Audit)
Đây là điểm kiểm định **sống còn** dựa trên kiến trúc thực tế trong `backend/app/services/rag_service.py` và `backend/app/routers/knowledge.py`:
* **Vấn đề 1 — Lệch không gian Query Embedding:** Dữ liệu trong ChromaDB được nhúng bằng model thật (`Qwen3-0.6B`, `Jina-Code-v2`) trên Kaggle GPU, nhưng câu hỏi mới ngoài 36 câu cache (`benchmark_36q_query_embeddings.json`) và tài liệu upload từ Giảng viên hiện đang dùng `generate_dense_embedding()` (MD5 random projection).
  * **Tiêu chuẩn kiểm định:** Đo riêng hiệu năng retrieval trên **(a) tập 36 câu có vector thật** vs **(b) tập câu hỏi mới dùng runtime hash/lexical fallback**, định lượng mức suy giảm để có lộ trình gắn Inference Embedding thật (ONNX / API / local server).
* **Vấn đề 2 — Truy vấn `book_images`:** Kiểm định so sánh tỷ lệ tìm đúng ảnh minh họa giữa cơ chế hiện tại (`$contains` + word-boundary regex) với **Dense Vector Query 1024-dim** trực tiếp trên collection `book_images`.

---

## GIAI ĐOẠN 4: MỞ RỘNG TẬP VÀNG, BENCHMARK TRUY XUẤT & KIỂM ĐỊNH THỐNG KÊ

### 4.1. Nâng cấp Tập Vàng (`data/04_benchmark/`) chống Thiên kiến & Tách Dev/Test
Khắc phục giới hạn của 2 bộ `rag_eval_queries.json` (`20` câu) và `routing_ab_eval_36q.json` (`36` câu) hiện tại:
1. **Chống Thiên kiến tuần hoàn (`chunk-blind authoring`) & No-Leakage:** Biên soạn thêm câu hỏi trực tiếp từ tài liệu sạch `data/06_rag_dataset/cleaned/` (không nhìn sẵn ranh giới chunk); kiểm tra n-gram overlap (ROUGE-L / Jaccard 3-gram $\le 0.45$) giữa `query` và `evidence` trích dẫn.
2. **Mở rộng quy mô lên `120` câu (5 nhóm + Tập Âm/Xã giao):**
   * `80–90` câu kỹ thuật có đáp án chia đều: *Theory*, *Code/Algorithm*, *Python API*, *Hybrid/Debugging* (kèm mã lỗi Traceback & ảnh OCR giả lập), và ***Book Images Diagram* (`15` câu)** kiểm thử riêng collection `book_images`.
   * `20–30` câu **Chitchat / Out-of-Corpus (`Unanswerable`)**: Dùng để kiểm định **Adaptive RAG Intent Gate** (ví dụ `"alo"`, `"hi thầy ơi"`, `"ok cảm ơn"` phải trả về `sources = []`) và khả năng từ chối ảo giác khi hỏi kiến thức ngoài kho (`Flutter`, `Rust`...).
3. **Tách cứng 2 tập độc lập (phân tầng 30/70):**
   * **`Dev Set` (`36` câu):** Dùng để tinh chỉnh tham số RRF (`k0 = 60`), `min_similarity = 0.40`, `expand_query()`, và các luật `is_chitchat_or_non_technical()`.
   * **`Held-out Test Set` (`84` câu):** Niêm phong độc lập, chỉ chạy khi đánh giá phiên bản cuối để tránh overfitting.

### 4.2. Chấm điểm Phi phụ thuộc `chunk_id` (Bounded Evidence Alignment) & Kiểm định Thống kê
* **Evidence-Span Alignment ($k \le 5$):** Khi so sánh Phiên bản A (`68.945` chunks) vs Phiên bản B (sau lọc `< 50` tokens hoặc bổ sung giáo trình từ Giảng viên), không so khớp `chunk_id` cứng mà chấm **Hit** khi chunk Top-$k$ khớp `source_file` / `section_path` và chứa nguyên văn `evidence` (hoặc token containment $\ge 0.85$). Với câu hỏi cần ghép nhiều đoạn (Multi-chunk), chỉ xét **Bounded Top-$k$ Union Coverage trong phạm vi $k \le 5$** và báo cáo kèm **Context Evidence Density** (`matched_evidence_tokens / total_retrieved_tokens`) để chống tình trạng nhồi ngữ cảnh dài làm tăng Recall giả.
* **So sánh Baseline Matrix trên Held-out Test Set (`84` câu):**
  * *Mode 1:* Online Hash/Keyword Fallback (thực tế khi không có cache vector).
  * *Mode 2:* Dual-Model Dense (`Qwen3 + Jina` thật) + `RRF (k0 = 60)`.
  * *Mode 3:* Tri-Modal (`Qwen3 + Jina + Book Images Vector`) + Metadata Filter + Adaptive RAG Gate.
* **Bộ chỉ số & Kiểm định Thống kê (bắt buộc cho báo cáo):**
  * Đo `Hit Rate@1, @3, @5`, `MRR@5`, `Recall@5`, `NDCG@5`, **Context Evidence Density**, **Cross-Lingual Recall Gap** (chênh lệch hiệu năng khi câu hỏi Tiếng Việt truy xuất `350` tài liệu `EN_*` so với `168` tài liệu `VI_*`, mục tiêu $\le 15\%$), **Intent Gate Accuracy** (trên Chitchat/Out-of-Corpus), và **Latency P50/P95** (tách riêng **Vector Search Latency $\le 200\text{ms}$** vs **End-to-End LLM Latency $\le 15\text{s}$**, thay cho mốc `< 50ms` không thực tế ở báo cáo cũ `rag_evaluation_day6_report.md`).
  * Mọi chỉ số báo cáo kèm **95% Bootstrap CI ($B = 1.000$)**. So sánh giữa 2 chiến lược phải dùng **McNemar's test** (cho `Hit@k`) và **Paired Bootstrap / Wilcoxon signed-rank test** ($p < 0.05$).

---

## GIAI ĐOẠN 5: ĐÁNH GIÁ SOCRATIC END-TO-END & THẨM ĐỊNH GIẢNG VIÊN

### 5.1. Đánh giá tự động có Hiệu chuẩn (Calibrated RAGAS + Socratic Pedagogy)
Ngoài 4 thước đo RAGAS chuẩn (*Context Precision*, *Context Recall*, *Faithfulness*, *Answer Relevancy*), riêng hệ thống trợ giảng Socratic phải đo thêm **3 chỉ số sư phạm & an toàn**:
1. **Socratic Compliance Rate (`No Direct Spoiling`):** Tỷ lệ câu trả lời định hướng gợi mở đúng 4 bước mà **không giải hộ nguyên bài code hoàn chỉnh** ngay ở lượt đầu.
2. **Multimodal OCR Accuracy (`image_extractor.py`):** Độ chính xác trích xuất `code_snippets` và `error_traceback` trên tập ảnh terminal thực tế.
3. **Abstention & Chitchat Precision:** Tỷ lệ trả về `sources = []` cho câu xã giao (`100%`) và không bịa citation cho câu ngoài phạm vi.
* **Chống thiên kiến LLM-Judge:** Cố định model giám khảo ở `temperature = 0`; tách Pointwise Rubric (chuẩn hóa độ dài chống **Verbosity Bias**) và Pairwise hoán vị A–B / B–A (chống **Position Bias**); hiệu chuẩn tương quan người–máy đạt **Spearman $\rho \ge 0.75$**.

### 5.2. Thẩm định thủ công bởi Giảng viên / Chuyên môn (Human Audit)
* **Thiết kế lấy mẫu (`N = 60–90` mẫu):** Áp dụng **Hybrid Stratified Sampling** trên toàn bộ các kịch bản (Lý thuyết Python, DSA, File code lỗi `.py`, Ảnh chụp terminal OCR, Câu hỏi sơ đồ `book_images`, và Câu xã giao).
* **Quy trình chấm mù & Đồng thuận:**
  * $\ge 2$ người chấm độc lập (blind review) theo **thang thứ bậc 1–5** cho 4 tiêu chí: *(1) Độ chính xác học thuật bám giáo trình/PEP 8*, *(2) Tính mạch lạc của chunk trích xuất*, *(3) Mức độ gợi mở Socratic hợp lý*, *(4) Độ khớp hình ảnh minh họa*.
  * Mọi trường hợp lệch $\ge 2$ điểm chuyển qua **Adjudicator** chốt điểm.
  * Sử dụng **Quadratic Weighted Cohen's Kappa ($\kappa_w$)** (phù hợp thang thứ bậc `1–5`), yêu cầu **$\kappa_w \ge 0.75$**.

---

## BẢNG CHECKLIST NGHIỆM THU & LỘ TRÌNH THỰC THI CHO `ai-coding-tutor`

> **Tách bạch Trạng thái Công bố Khoa học:** Bảng dưới đây phân định rõ giữa **`[Đã có]`** (đã có kết quả kiểm chứng trong repo), **`[Cần chạy lại]`** (script đã có hoặc cần chạy lại cho đủ `70.900` records hiện tại) và **`[Lộ trình thực thi]`** (hạng mục mở rộng chuẩn NCKH), bảo đảm tính trung thực tuyệt đối trước Hội đồng.

| Giai đoạn | Hạng mục kiểm định | Công cụ / Nguồn đối chứng | Ngưỡng đạt (DoD) | Trạng thái thực tế (`[Đã có]` / `[Cần chạy]` / `[Lộ trình]`) |
| :---: | :--- | :--- | :---: | :--- |
| **1** | Vệ sinh 531 MDs, code/LaTeX/bảng & font Tiếng Việt | `validate_cleaning.py` + `data_cleaning_summary.json` | `531/531 PASSED`, `0` mojibake/lỗi LaTeX | `[Đã có]` QA v3.0 PASSED — `[Cần bổ sung]` check font VI & OCR LaTeX |
| **1** | Dedup MinHash & kiểm định 1.955 ảnh `/static/mineru` | Script check `image_chunks.json` + đĩa `mineru/` | `0` link ảnh `404`, giảm tỷ lệ rỗng `caption` | `[Đã phát hiện]` `433/1.955` rỗng `caption` — `[Cần chạy]` check `404` & dedup |
| **2** | Re-Audit chất lượng đủ `68.945` + `1.955` chunks | `scripts/rag/evaluate_dataset_quality.py` | `100%` schema, tách riêng REPL AST | `[Cần chạy lại]` Báo cáo cũ mới đo `6.590` chunks / `224` nguồn |
| **2** | Rà soát `5.995` `< 50` tok & định tuyến Version A vs B | `benchmark_routing_ab.py` + `all_chunks.json` | Chứng minh A/B trước khi lọc `< 50` tok | `[Đã có]` A/B 36 câu bản pilot — `[Lộ trình]` lập bản B trên `68.945` |
| **3** | Toàn vẹn 3 collections ChromaDB (`70.900` vectors) | `data/09_chromadb/chroma.sqlite3` | `100%` khớp (`47.291 + 21.654 + 1.955`) | `[Đã có]` Đạt `100%` khớp & persistence |
| **3** | Đo & thu hẹp lệch Vector Runtime & `book_images` | `rag_service.py`, `knowledge.py` | Đồng bộ encoder câu mới & dense ảnh | `[Cần chạy]` Đo gap hash fallback vs Qwen3/Jina thật |
| **4** | Mở rộng Tập Vàng, tách Dev/Test ($k \le 5$, Density) + Stat Test | `scripts/rag/evaluate_retrieval.py` + `120` câu | `Hit@5 >= 80%`, Gap VI/EN $\le 15\%$, $p < 0.05$ | `[Đã có]` `20`/`36` câu — `[Lộ trình]` mở rộng 120 câu & Stat Test |
| **5** | Calibrated Socratic Judge & Human Audit ($\kappa_w$) | `tests/test_day13_*` + Chấm mù GV (`N=60–90`) | Judge $\rho \ge 0.75$, Human $\kappa_w \ge 0.75$ | `[Đã có]` 30/30 E2E pass — `[Lộ trình]` hiệu chuẩn $\rho$ & $\kappa_w$ |

### Thứ tự ưu tiên triển khai thực tế (Execution Order)
1. **Mốc 1 (Kiểm định tĩnh — chạy ngay trên `70.900` records hiện có):** Chạy lại `evaluate_dataset_quality.py` cho đủ `68.945` chunks, chạy script kiểm tra link vật lý `/static/mineru` (`1.955` ảnh, soát `433` ảnh rỗng `caption`), kiểm tra lỗi font trên `168` tệp `VI_*` và OCR LaTeX.
2. **Mốc 2 (Chuẩn hóa Benchmark — chống thiên kiến):** Hợp nhất và mở rộng `data/04_benchmark/` lên `120` câu `chunk-blind` (gồm nhóm *Book Images Diagram* và *Chitchat / Unanswerable*), tách cứng `Dev (36)` / `Held-out Test (84)`.
3. **Mốc 3 (Thực nghiệm A/B & Thẩm định Hội đồng):** Chạy `evaluate_retrieval.py` so sánh *Online Hash/Keyword Fallback* vs *Real Dense RRF* vs *Tri-Modal + Intent Gate* kèm `95% Bootstrap CI` + `McNemar p < 0.05`, sau đó thực hiện `Human Audit` tính $\kappa_w$ và hiệu chuẩn LLM-Judge cho báo cáo Đồ án 4.
