# BÁO CÁO KIỂM ĐỊNH GIAI ĐOẠN 2 (STAGE 2 RESEARCH-GRADE SOTA AUDIT)

> **Thời điểm chạy:** 2026-12-04T19:05:53
> **Phạm vi:** `68945` chunks văn bản/mã nguồn (`all_chunks.json`) + `1955` chunks hình ảnh (`image_chunks.json`) = **`70900` bản ghi**
> **Chỉ số chất lượng tổng hợp (`DQI-S2`):** **`83.57 / 100`** (95% Bootstrap CI: `[83.46, 83.69]` | Dự báo sau khắc phục: **`92.83 / 100`**, `+9.26` điểm)

### Bảng Chỉ số Chất lượng 5 Trụ cột (`DQI-S2`)
| Trụ cột đánh giá | Trọng số | Điểm | Chi tiết định lượng |
| :--- | :---: | :---: | :--- |
| 1. Toàn vẹn Schema & Không trùng thân chunk | 20% | **75.01** | `0` trùng ID; **`17230`** trùng thân y hệt + **`8034`** chunks trùng xấp xỉ MinHash (`>=0,85`) |
| 2. Tuân thủ Token Budget & Chống chunk mồ côi | 20% | **98.58** | `0` vượt trần `>800`; **`982`** chunks mồ côi; loãng Context `>=40%`: `8171` (`11.85%`) |
| 3. Toàn vẹn Mã nguồn & Python AST | 25% | **69.73** | AST Python thuần **`42.65%`** (95% CI: `[41.9%, 43.41%]`); `unclosed_latex=12`, `severed_table=19` |
| 4. Độ khớp Định tuyến Production vs Version A | 20% | **89.81** | **`7024` chunks (`10.19%`)** lệch Version A; ChromaDB đẩy sang Jina: **`4735`** |
| 5. Kiểm soát Nhiễu kế thừa từ Giai đoạn 1 | 15% | **89.71** | **`7093` chunks** từ `102` sách Python trùng; **`49416`** chunks từ tệp dính running headers |

---

## 2.1. RE-AUDIT SCHEMA & TOÀN VẸN DỮ LIỆU (`68.945` + `1.955` CHUNKS)

* **Nguồn tài liệu duy nhất trong `all_chunks.json`:** `531` tệp
* **Trùng `chunk_id` / Thiếu trường metadata / Chunk rỗng:** `0` / `0` / `0`
* **`section_path` rỗng hoặc chung chung (`unknown`/`root`):** `0` chunks
* **Trùng văn bản toàn phần (`text` y hệt):** `10991` chunks
* **Trùng thân sau khi bóc `> [Ngữ cảnh: ...]`:** **`17230` chunks** (`75.01%` duy nhất)
* **Trùng xấp xỉ MinHash LSH (`Jaccard >= 0,85`, ngoài tập trùng y hệt):** `4319` cụm = **`+8034` chunks dư** *(cùng nguồn overlap: `77` cặp; khác nguồn/phiên bản sách: `9781` cặp)*
* **Image chunks (`1.955` mục):** Trùng ID=`0`, Text rỗng=`0`, Thiếu URL/Path=`0`

---

## 2.2. PHÂN BỐ ĐỘ DÀI TOKEN, LOÃNG CONTEXT HEADER & KIỂM CHỨNG `TIKTOKEN` 100%

| Thống kê Token (`cl100k_base`) | Giá trị | Đánh giá |
| :--- | :---: | :--- |
| `min` / `P5` / `P25` / `median` / `mean` / `P95` / `max` | `17` / `41.0` / `85.0` / `194.0` / `280.65` / `651.0` / `739` | `0` chunk vượt `>800` tokens (`optimal 100-600`: `53.03%`) |
| **Chunks `< 150` tokens** | `29397` (`42.64%`) | Tỷ lệ phân mảnh thấp khá cao |
| **Chunks siêu ngắn `< 50` tokens** | `5995` (`8.7%`) | Gồm `982` chunks chỉ là tiêu đề/context mồ côi + `5179` trích đoạn ngắn hợp lệ |
| **Tỷ trọng Context Header (`>= 40%` tokens)** | `8171` (`11.85%`) | Tỷ lệ token trung bình của Context Header: `18.02%` |
| **Kiểm chứng chéo `tiktoken` (`68945` chunks)** | `0` lệch > 5 tokens | Kiểm tra chính xác trên toàn tập |

---

## 2.3. TOÀN VẸN MÃ NGUỒN (AST / SEVERED / SUB-CAUSES) & ĐỐI SOÁT CHROMADB

### Phân loại thực chất các khối mã nguồn & Nguyên nhân lỗi cú pháp Python
* **Tổng số fenced code blocks quét được:** `54986` (nằm trong `27524` chunks)
* **Python AST chuẩn (`ast.parse()`):** `7021` | **Python REPL hợp lệ (`>>>`):** `14370` | **REPL bị cắt cụt (`>>>`):** `1613` | **Lỗi cú pháp Python script:** `9439`
* **Phân rã chi tiết 11 nguyên nhân `python_syntax_err`:** `other_syntax_err=5118`, `mid_line_or_block_truncation=2777`, `unbalanced_brackets=549`, `python2_or_legacy_syntax=489`, `template_placeholder=247`, `file_header_prefix=111`, `pdf_wrapped_comment=93`, `mixed_output_section=30`, `dedent_valid_python=11`, `prose_label_prefixed_code=7`, `pdb_or_debugger_session=7`
* **Ngôn ngữ khác / Shell / SQL / Traceback / Pseudocode:** `17537` | **Văn xuôi bọc nhầm code (`prose_wrapped`):** `4968` khối (trong `4184` chunks)
* **Tỷ lệ Python AST thực chất (`Python chuẩn`):** **`42.65%`** *(kể cả REPL & REPL truncated: **`65.93%`**, so với mức đánh đồng toàn bộ code cũ là `12.77%`)*
* **Lỗi cắt ngang & Rách cấu trúc phi-code:** `unclosed_fences=37`, `severed_start=7`, `severed_end=57`, **`unclosed_latex=12`**, **`severed_table=19`**, **`unresolved_anaphora=91`**
* **Kiểm toán Liên-Chunk kề nhau (`68414` cặp cùng nguồn):** Overlap `>=3` từ: `74` cặp (`0.11%`, trung bình `19.42` từ, P95 `43.75` từ); Cắt ngang ranh giới code: `2074` cặp (**khôi phục pass `ast.parse()` ngay khi ghép ranh giới: `61` cặp**); Rách LaTeX liên-chunk: `0` cặp.

### Đối soát trực tiếp `chroma.sqlite3` (Read-Only), Whitespace-Normalized Hash & HNSW trên đĩa
| Chiến lược định tuyến | `qwen3_text` (1024d) | `jina_code` (768d) | Nhận xét kiểm định |
| :--- | :---: | :---: | :--- |
| **Version A (Tối ưu theo A/B Benchmark: `code_char_ratio >= 0,50`)** | `54298` | `14647` | Đã chứng minh vượt Version B về `Hit@3/5`, `MRR@5` |
| **Heuristic Version B (`ratio >= 0,50 OR code_example`)** | `47274` | `21671` | Chênh với Version A: `7024` chunks (`10.19%`) |
| **ChromaDB SQLite thực tế (`qwen3_text` / `jina_code`)** | `47291` | `21654` | **LỆCH ID JSON↔DB (`missing=21995`, `orphan=21995`)**; đối chiếu `chroma:document` hash: **`0` khớp exact, `581` khớp sau chuẩn hóa khoảng trắng** (`truly_diff=21414`); shared ID khớp text `46950` (`text_mismatch=0`, `source_mismatch=0`); HNSW đĩa: `healthy=True` (`266.09 MB`, `3` segments); lệch toàn cục vs Ver A: **`4735` đẩy sang Jina** (khác heuristic B `494` chunks); `book_images=1955` (`missing=0`, `content_mismatch=0`) |

**Đường cong độ nhạy ngưỡng `code_char_ratio` (`0,20 -> 0,70`):**
| Ngưỡng `code_char_ratio` | `qwen3_text` | `jina_code` | % vào `jina_code` | Chunks dính `prose_wrapped` lọt vào Jina |
| :---: | :---: | :---: | :---: | :---: |
| `>= 0.20` | `47995` | `20950` | `30.39%` | `4163` |
| `>= 0.30` | `50519` | `18426` | `26.73%` | `4135` |
| `>= 0.40` | `52555` | `16390` | `23.77%` | `4085` |
| `>= 0.50` | `54298` | `14647` | `21.24%` | `3989` |
| `>= 0.60` | `55662` | `13283` | `19.27%` | `3840` |
| `>= 0.70` | `56973` | `11972` | `17.36%` | `3580` |

---

## 2.4. ĐỘ PHỦ TÀI LIỆU -> CHUNK, SƯ PHẠM & NHIỄU KẾ THỪA TỪ GIAI ĐOẠN 1

* **Đối chiếu `531` Markdown Giai đoạn 1 -> Chunks Giai đoạn 2:** Phủ `531/531` tài liệu (`missing=0`, `orphan_sources=0`)
* **Tỷ lệ từ chunk/nguồn (`word_coverage_ratio`):** `P5=0.974` | `Median=1.0` | `P95=1.0` (`truncated <0,80`: `0` tệp; `bloat >1,50`: `0` tệp)
* **Phân bố `language`:** {'general': 4252, 'python': 64531, 'math_cs': 162}
* **Phân bố `content_type`:** {'concept': 39330, 'exercise': 1445, 'code_example': 17949, 'debugging_error': 10221}
* **Nhiễu GĐ1 truyền sang GĐ2:** **`7093` chunks** từ `102` tệp Python cũ trùng lặp; **`49416` chunks** từ tệp còn sót `running_headers`; `10` tệp gắn nhầm nhãn `VI_*`; `200` ảnh logo lặp + `407` caption tiêu đề trong `image_chunks.json`.

### Ma trận Lỗi Phân tầng (`language | content_type`)
| Tầng (`language | content_type`) | Số chunks | Mean tokens | Trùng thân % | Loãng Context % | `prose_in_code` % | Rách LaTeX/Bảng % | Mơ hồ tham chiếu % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `python|concept` | `36302` | 175.7 | 30.37% | 19.79% | 0.06% | 0.04% | 0.06% |
| `python|code_example` | `17411` | 435.6 | 22.76% | 1.1% | 15.42% | 0.05% | 0.31% |
| `python|debugging_error` | `10028` | 407.2 | 21.21% | 4.84% | 14.28% | 0.02% | 0.12% |
| `general|concept` | `2924` | 218.7 | 2.12% | 7.97% | 0.0% | 0.14% | 0.0% |
| `python|exercise` | `790` | 429.4 | 4.81% | 1.39% | 5.95% | 0.13% | 0.25% |
| `general|exercise` | `654` | 233.5 | 0.15% | 4.74% | 0.0% | 0.31% | 0.0% |
| `general|code_example` | `510` | 231.5 | 2.16% | 0.39% | 0.0% | 0.2% | 0.0% |
| `general|debugging_error` | `164` | 202.7 | 0.61% | 14.63% | 0.0% | 0.0% | 0.0% |
| `math_cs|concept` | `104` | 122.4 | 3.85% | 8.65% | 0.0% | 0.0% | 0.0% |
| `math_cs|debugging_error` | `29` | 101.0 | 0.0% | 6.9% | 0.0% | 0.0% | 0.0% |
| `math_cs|code_example` | `28` | 143.7 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `math_cs|exercise` | `1` | 91.0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

### Cầu nối Tập Vàng GĐ2 -> Benchmark (`data/04_benchmark` Oracle Contamination Audit)
| Tập Benchmark | Số câu | Tổng GT IDs | Thiếu ở `all_chunks.json` | Thiếu ở `chroma.sqlite3` | Số câu vướng lệch DB | GT dính trùng thân / 102 sách trùng | GT loãng Context / lệch Ver B |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `rag_eval_queries.json` | 20 | 10196 | `2` | **`3329`** | `19` | `1740` / `1280` | `163` / `2160` |
| `routing_ab_eval_36q.json` | 36 | 43 | `37` | **`37`** | `32` | `0` / `0` | `0` / `0` |

---

## 2.5. DỰ BÁO TÁC ĐỘNG KHI KHẮC PHỤC GIAI ĐOẠN 2 (`BEFORE -> AFTER`)

| Chỉ số | Hiện trạng (`Before`) | Sau lọc trùng/rác & chuẩn Version A (`After`) | Thay đổi |
| :--- | :---: | :---: | :---: |
| **Tổng text/code chunks** | `68945` | `60870` | `-8075` chunks trùng/mồ côi |
| **Định tuyến đồng bộ chuẩn Version A** | `47291 / 21654` (ChromaDB) | `54298 / 14647` (Ver A) | Trả `7024`+ chunks về `qwen3_text` |
| **Điểm chất lượng tổng hợp `DQI-S2`** | **`83.57 / 100`** | **`92.83 / 100`** | **`+9.26` điểm** |
