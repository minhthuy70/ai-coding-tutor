# Quy Trình Phân Tích Lỗi & Cải Tiến Retrieval (Before – After)

Tài liệu này ghi lại đầy đủ quy trình thực nghiệm phân tích lỗi và cải tiến chất lượng truy hồi trên phương pháp chunking tốt nhất từ Bước 2 (**`02_recursive_markdown`**, `98,910` vectors) với bộ benchmark `100` câu hỏi (`benchmark/eval_queries_100_331docs.json`).

---

## 1. Bước 1: Phân tích 100 truy vấn & chẩn đoán gốc rễ lỗi

Chạy kiểm tra toàn bộ `100` câu ở cấu hình baseline (`Qwen3 Top-50` + `Jina Top-50`, trộn RRF `k0=60`):
- **Đạt (`Hit@5 = 1`)**: `48 / 100` câu (`48.0%`)
- **Thất bại (`Hit@5 = 0`)**: `52 / 100` câu (`52.0%`), gồm `39` câu tiếng Anh (`en`) và `13` câu tiếng Việt (`vi`); theo nhóm: `code_example` (`20`), `concept` (`16`), `debugging` (`15`), `table_or_comparison` (`1`).

Phân loại nguyên nhân gốc rễ (lưu tại `reports/retrieval_improvement/error_analysis_02.json`):

| Nhóm nguyên nhân | Số câu | Tỷ lệ trên 52 câu lỗi | Kết luận chẩn đoán |
| :--- | ---: | ---: | :--- |
| `chunking_split_evidence` | **0** | 0.0% | Chunking **không** làm đứt đoạn `gold_evidence` |
| `rrf_dropped_from_top50` | **38** | **73.1%** | Chunk đúng **đã lọt Top-50** của Qwen3 hoặc Jina nhưng rớt khỏi Top-5 khi xếp hạng/trộn RRF |
| `candidate_cutoff_51_to_200` | **7** | 13.5% | Chunk đúng nằm ở hạng 51–200 |
| `embedding_miss_beyond_200` | **7** | 13.5% | Lệch ngữ nghĩa / thiếu khớp từ khóa đặc thù, nằm ngoài Top-200 |

**Kết luận Bước 1:** Nút thắt lớn nhất nằm ở **xếp hạng (ranking) và tín hiệu từ khóa**, không phải do cắt chunk. Vì vậy ưu tiên giữ nguyên `02_recursive_markdown` (không cần embed lại trên Kaggle) và cải thiện trực tiếp tầng retrieval.

---

## 2. Bước 2: Chia tập Dev / Test phân tầng (tránh rò rỉ dữ liệu)

Để không bị overfit khi tinh chỉnh tham số theo 52 câu lỗi, bộ `100` câu được chia phân tầng theo `(language, category)` với `seed = 42` (`reports/retrieval_improvement/dev_test_split.json`):
- **Tập Dev (`40` câu)**: dùng để phân tích lỗi và chọn cấu hình/trọng số.
- **Tập Test (`60` câu)**: giữ độc lập hoàn toàn để kiểm chứng kết quả Trước – Sau.

---

## 3. Bước 3: Các thử nghiệm cải tiến Retrieval

1. **Tăng ứng viên & chỉnh `rrf_k0` (`exp1_top150_k60`, `exp1b_top150_k20`)**:
   - Nâng `top_n` từ `50` lên `150`, giảm `k0` từ `60` xuống `20`.
2. **Bổ sung kênh tìm kiếm từ khóa Hybrid Lexical (`exp2a_hybrid_lex_w0.5`, `exp2b_hybrid_lex_w0.8`)**:
   - Dùng `TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, max_features=250000)` truy xuất `Top-100` ứng viên lexical (khớp chính xác tên hàm, cú pháp, thông báo lỗi), trộn RRF cùng `Qwen3 Top-100` và `Jina Top-100`.
3. **Thêm Cross-Encoder Reranker (`exp3a`..`exp3c`)**:
   - Lấy `Top-25` ứng viên từ kênh Hybrid (`exp2b_hybrid_lex_w0.8`), chấm lại từng cặp `(query, chunk_text)` bằng mô hình đa ngôn ngữ **`BAAI/bge-reranker-v2-m3`** (`max_length=384`).
   - So sánh dùng thuần điểm Reranker (`exp3a_bge_reranker_pure`) và kết hợp tuyến tính với thứ hạng Hybrid RRF (`exp3b_bge_plus_rrf_0.15`: `0.85 * sigmoid(rerank) + 0.15 * rrf_norm`; `exp3c`: `0.70 / 0.30`).

---

## 4. Bước 4: Bảng kết quả Trước – Sau (Before vs After)

Nguồn số liệu đầy đủ: `reports/retrieval_improvement/before_after_comparison.csv` và `reports/retrieval_improvement/ablation_full.json`.

### 4.1. Trên tập Test độc lập (`60` câu)

| Cấu hình | Hit@5 | Recall@5 | MRR@10 | nDCG@10 | Evidence Cov@5 | Doc Hit@5 | Doc nDCG@10 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Baseline** (`top50, k0=60`) | 55.00% | 34.62% | 0.3764 | 0.3172 | 49.17% | 63.33% | 0.5272 |
| `exp1_top150_k60` / `exp1b_k20` | 55.00% | 34.62% | 0.3764 | 0.3172 | 49.17% | 63.33% | 0.5272 |
| `exp2a_hybrid_lex_w0.5` | 60.00% | 34.54% | 0.3780 | 0.3407 | 52.58% | 70.00% | 0.5485 |
| `exp3a_bge_reranker_pure` | 61.67% | 36.27% | **0.4980** | **0.4171** | 54.55% | 68.33% | 0.6138 |
| **`exp3b_bge_plus_rrf_0.15`** | **71.67%** | **42.74%** | 0.4878 | 0.4141 | **63.25%** | **76.67%** | **0.6223** |
| `exp3c_bge_plus_rrf_0.30` | 66.67% | 40.91% | 0.4812 | 0.4080 | 61.25% | 73.33% | 0.6176 |

### 4.2. Trên toàn bộ `100` câu (`all_100`)

| Cấu hình | Hit@5 | Recall@5 | MRR@10 | nDCG@10 | Evidence Cov@5 | Doc Hit@5 | Doc nDCG@10 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Baseline** (`top50, k0=60`) | 48.00% | 31.36% | 0.3336 | 0.2904 | 42.61% | 58.00% | 0.4871 |
| `exp2a_hybrid_lex_w0.5` | 51.00% | 31.27% | 0.3494 | 0.3217 | 44.79% | 61.00% | 0.5336 |
| `exp3a_bge_reranker_pure` | 60.00% | 38.36% | **0.4813** | **0.4181** | 53.88% | 68.00% | **0.6084** |
| **`exp3b_bge_plus_rrf_0.15`** | **66.00%** | **42.24%** | 0.4446 | 0.3966 | **59.10%** | **72.00%** | 0.5829 |

### 4.3. Tổng kết mức tăng Trước → Sau
- Trên tập **Test (`60` câu)**: `exp3b_bge_plus_rrf_0.15` giúp **`Hit@5` tăng từ `55.00%` → `71.67%` (`+16.67%`)**, **`Evidence Coverage@5` tăng từ `49.17%` → `63.25%` (`+14.08%`)**, **`nDCG@10` tăng từ `0.3172` → `0.4141` (`+0.0969`)**, và **`Doc Hit@5` tăng từ `63.33%` → `76.67%` (`+13.34%`)**.
- Trên toàn bộ **`100` câu**: **`Hit@5` tăng từ `48.00%` → `66.00%` (`+18.00%`)**, **`Evidence Coverage@5` tăng từ `42.61%` → `59.10%` (`+16.49%`)**, **`nDCG@10` đạt tới `0.4181` (với `exp3a`)**.
- **Lưu ý triển khai thực tế**: Khi chạy `BAAI/bge-reranker-v2-m3` trên **CPU thuần** cho `Top-25` ứng viên mất trung bình **`16.09s/query`**. Khi đưa lên hệ thống web ở nhánh `main`, nên chạy Reranker trên GPU (hoặc giảm ứng viên rerank xuống `Top-10`/`Top-15` hoặc dùng mô hình nhẹ hơn nếu chạy CPU) để giữ độ trễ phản hồi thấp.
