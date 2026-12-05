# BÁO CÁO KIỂM ĐỊNH GIAI ĐOẠN 3 (STAGE 3 RESEARCH-GRADE VECTOR SPACE & RUNTIME CONSISTENCY)

> **Thời điểm chạy:** 2026-12-04T20:09:21
> **Phạm vi:** **`70900` vectors** trên 3 ChromaDB collections + Phân tích phổ SVD / Hubness + Đối chứng Active MD5 Hash vs Dormant Lexical Fallback vs Offline Vector thật
> **Chỉ số chất lượng tổng hợp (`DQI-S3`):** **`65.5 / 100`** (Dự báo sau gắn Inference Embedding thật & vá gate: **`99.97 / 100`**, `+34.47` điểm)

### Bảng Chỉ số Chất lượng 5 Trụ cột (`DQI-S3`)
| Trụ cột đánh giá | Trọng số | Điểm | Chi tiết định lượng |
| :--- | :---: | :---: | :--- |
| 1. Toàn vẹn Số lượng, Số chiều & Khớp Collection | 20% | **100.0** | `overlap(qwen3,jina)=0`, `book_images_missing=0`, `cosine` HNSW trên cả 3 collections |
| 2. Toàn vẹn Số học & Chuẩn hóa L2 (`NaN/Inf`) | 20% | **100.0** | Kiểm tra `100%` toàn bộ `70900` vectors |
| 3. HNSW Sanity Self-Query & Isotropy | 20% | **99.85** | Rank-1 `dist < 1e-4` & chỉ số phổ SVD |
| 4. Độ khớp Không gian Vector Runtime vs Offline | 25% | **0.1** | **MD5 Hash Top-5 Overlap: `0.0%`** vs **Lexical `$contains`: `0.0%`**; `cos ≈ -0.0033` |
| 5. Truy vấn Đa phương thức & Hợp đồng Runtime | 15% | **36.67** | `book_images` Keyword Hit: **`91.67%`** vs Dense 1024d: **`100.0%`**; lỗ hổng filter/cache/unaccented |

---

## 3.1. KIỂM ĐỊNH CHỈ MỤC, L2 NORM & PHÂN TÍCH PHỔ SVD (`data/09_chromadb/`)

| Collection | Số lượng | Dim | NaN/Inf/Zero | Ngoài `[0,999;1,001]` | L2 `[min; med; max]` | Isotropy `|cos|` | SVD Part.Ratio / Top-1 Var% / 90%-Dims | Self-Query Exact / Zero-Dist (`P50 ms`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `qwen3_text` | `47291` | `1024` | `0/0/0` | `0` | `[1.0; 1.0; 1.0]` | `0.2431` | `93.4 / 4.29% / 170d` | `95.0%` / `100.0%` (`0.81ms`) |
| `jina_code` | `21654` | `768` | `0/0/0` | `0` | `[0.999639; 1.000005; 1.000372]` | `0.1827` | `64.19 / 4.3% / 98d` | `75.0%` / `100.0%` (`0.74ms`) |
| `book_images` | `1955` | `1024` | `0/0/0` | `0` | `[1.0; 1.0; 1.0]` | `0.28849` | `72.12 / 5.43% / 152d` | `100.0%` / `100.0%` (`0.7ms`) |

* **Đối chiếu ID chéo Collection & JSON:** Trùng ID giữa `qwen3_text` và `jina_code` = `0`; Lệch ID `all_chunks.json` <-> ChromaDB = `21995` (`missing`) / `21995` (`orphan`); `book_images` <-> `image_chunks.json` = `0` / `0`.
  * *Phân tích tiền tố lệch ID JSON <-> Chroma:* JSON missing top prefixes=`{'EN_PDF': 13351, 'VI_PDF': 3891, 'VI_PY': 2858, 'EN_PY': 457, 'PY_05': 371}` vs Chroma orphan top prefixes=`{'EN_PDF': 13351, 'VI_PDF': 3891, 'VI_PY': 2858, 'EN_PY': 457, 'PY_05': 371}`.
  * *Kiểm kê Caption/Text & Hình học đa ngôn ngữ (`qwen3_text`):* `book_images` rỗng caption = **`433/1955`** (`22.15%`); Centroid Cosine `cos(vi, en)=None`, `cos(vi, python)=None`, `cos(en, math_cs)=None`; Fisher Separability=`1.1449`.

### Bảng 3.1b — Độ chính xác HNSW ANN Recall vs Exact Brute-Force & Hiệu chuẩn Ngưỡng Cosine (`ROC-AUC`)
| Collection | HNSW Recall@5 / @10 | Mean Top-1 Dist Err | Signal Top-1 `cos` `[min; med; max]` | Null Hash Top-1 `cos` `[mean; p95; max]` | `ROC-AUC` / `Cohen's d` | Ngưỡng F1 tối ưu (`F1`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `qwen3_text` | `100.0%` / `99.72%` | `0.0` | `[0.5101; 0.7626; 0.856]` | `[0.1089; 0.135; 0.1414]` | `1.0` / `12.566` | **`0.3258`** (`1.0`) |
| `jina_code` | `97.78%` / `97.5%` | `0.00059` | `[0.5219; 0.6829; 0.8205]` | `[0.1243; 0.1453; 0.1475]` | `1.0` / `11.0` | **`0.3347`** (`1.0`) |
| `book_images` | `100.0%` / `99.72%` | `0.0` | `[0.39; 0.558; 0.7962]` | `[0.0786; 0.1034; 0.1162]` | `1.0` / `6.282` | **`0.2531`** (`1.0`) |

---

## 3.2. KIỂM ĐỊNH ĐỘ LỆCH KHÔNG GIAN VECTOR RUNTIME (`RAGService` & `knowledge.py`)

### Vấn đề 1 — Active MD5 Hash vs Dormant Lexical Fallback vs Offline Vector Thật (`36` câu)
* **Độ thẳng hàng hình học (`cos(v_real, v_hash)`):** `Qwen3` trung bình **`-0.0033`** (`max|cos|=0.07794`); `Jina-Code` trung bình **`0.00835`** (`max|cos|=0.05427`) $\rightarrow$ **hai không gian trực giao hoàn toàn (~ngẫu nhiên)**.
* **Sụp đổ Truy hồi Top-`5` (Active MD5 Hash vs Dormant Lexical Fallback):**
  * *Active MD5 Hash (`generate_dense_embedding`):* `Overlap@5 = ` **`0.0%`** (`36/36` câu trắng tay; Hubness tối đa `max_top5_hub=2` lần vs vector thật `2` lần).
  * *Dormant Lexical Branch (`rag_service.py` lines 369-447 đang bị MD5 Hash vô hiệu hóa):* `Overlap@5 = ` **`0.0%`** (95% Bootstrap CI: `[0.0, 0.0]`, trắng tay `36/36` câu).
* **Lỗi công thức Ngưỡng `min_similarity = 0,40`:** `similarity = 1 - cos_dist/2` biến hai vector trực giao (`cos=0,0`, `dist=1,0`) thành **`similarity = 0.5` $\ge 0,40$**. Thực nghiệm cho thấy **`36/36` (`100.0%`)** câu dùng vector hash vẫn vượt cửa `0,40` (`mean top1 sim = 0.5609` so với vector thật `0.8754`).
* **5 Lỗ hổng Hợp đồng Runtime trên `RAGService` & `knowledge.py`:**
  * **Chiếm quyền cache theo chuỗi con (`_match_cached_vector`):** Các từ ngắn `['oop', 'python', 'def', 'for', 'list']` khớp nhầm `q_clean in ref_q` và mượn vector benchmark của câu khác.
  * **Bất đối xứng lọc ngôn ngữ `coll_code`:** `coll_code.query()` không nhận `where=where_filter` (`coll_code_applies_language_where_filter=False`, `live_cpp_query_leaks_python=True`).
  * **Loại mù `math_cs` khi mặc định `language='python'`:** Có **`125` chunks `math_cs`** bị gạt khỏi `where_filter` (`['python', 'general']`) khi câu hỏi toán rời rạc/DSA không nhắc rõ từ khóa `python`.
  * **Tiếng Việt không dấu (`expand_query`):** **`5/5`** truy vấn không dấu (`de quy`, `do phuc tap`, `cay nhi phan`...) trượt Query Expansion.
  * **Lệch log nạp Giảng viên (`instructor_uploaded_log.jsonl`) & Xã giao:** `19/19` dòng log `inst_*` không tồn tại trong ChromaDB; `2/2` câu xã giao vẫn trả về chunk khi gọi `search()`.
  * **Hiệu ứng Tuyết lở MD5 (`1` ký tự / bỏ dấu) & AST `knowledge.py`:** Sửa đổi tối thiểu (bỏ dấu hoặc thêm `?`) khiến `mean|cos|` rơi xuống **`0.10845`** (`max=0.26201`); AST `knowledge.py` (`checked=True`) xác nhận `split_into_chunks_ignores_overlap=True`, `upload_uses_md5_hash=True`.

### Vấn đề 2 — Truy vấn `book_images`: Keyword `$contains` vs Dense Vector `Qwen3 1024-dim`
* **Tỷ lệ câu hỏi tìm được ít nhất 1 ảnh (`36` câu):** Keyword `$contains` đạt **`91.67%`** (`66` ảnh trả về, trong đó **`7` ảnh rỗng caption**) vs Dense Qwen3 1024-dim đạt **`100.0%`** (`72` ảnh, `mean top1 sim = 0.7595`, `empty_caption=17`).
* **Số câu có ảnh trùng nhau giữa Keyword vs Dense:** `0/36` câu.

---

## 3.3. DỰ BÁO CẢI THIỆN KHI KHẮC PHỤC GIAI ĐOẠN 3 (`BEFORE -> AFTER`)

| Hạng mục | Hiện trạng (`Before`) | Giải pháp khắc phục SOTA (`After`) | Tác động dự báo |
| :--- | :---: | :--- | :--- |
| **Query & Upload Embedding** | Hash MD5 ngẫu nhiên (`cos ≈ 0,0`, overlap ~0%) | Gắn Model Inference thật (`Qwen3-0.6B` + `Jina-Code-v2`) | Khôi phục đồng nhất không gian vector `100%` |
| **Ngưỡng `min_similarity`** | `1 - dist/2 >= 0,40` (nhận cả vector trực giao `0,50`) | Dùng trực tiếp `cos_sim = 1 - dist >= 0,30` (hoặc `>= 0,65`) | Chặn tuyệt đối rác trực giao & hỗ trợ abstention |
| **Truy vấn `book_images` & Filter** | Chỉ `$contains` chữ, `coll_code` thiếu `where` | Bổ sung Dense 1024-dim Qwen3 + đồng bộ `where_filter` | Nâng độ phủ sơ đồ ngữ nghĩa & sạch filter đa ngôn ngữ |
| **Điểm tổng hợp `DQI-S3`** | **`65.5 / 100`** | **`99.97 / 100`** | **`+34.47` điểm** |
