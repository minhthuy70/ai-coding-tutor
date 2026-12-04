# BÁO CÁO KIỂM ĐỊNH GIAI ĐOẠN 2 (STAGE 2 CHUNKING, AST & ROUTING SOTA AUDIT)

> **Thời điểm chạy:** 2026-12-04T16:24:29
> **Phạm vi:** `68945` chunks văn bản/mã nguồn (`all_chunks.json`) + `1955` chunks hình ảnh (`image_chunks.json`) = **`70900` bản ghi**
> **Chỉ số chất lượng tổng hợp (`DQI-S2`):** **`83.2 / 100`** (Kỳ vọng sau đồng bộ Version A & lọc trùng/rác: **`92.47 / 100`**, `+9.27` điểm)

### Bảng Chỉ số Chất lượng 5 Trụ cột (`DQI-S2`)
| Trụ cột đánh giá | Trọng số | Điểm | Chi tiết định lượng |
| :--- | :---: | :---: | :--- |
| 1. Toàn vẹn Schema & Không trùng thân chunk | 20% | **75.01** | `0` trùng ID; **`17230`** chunks trùng thân khi bóc Context Header (`75.01%` duy nhất) |
| 2. Tuân thủ Token Budget & Chống chunk mồ côi | 20% | **98.58** | `0` vượt trần `>800`; **`982`** chunks chỉ có heading/context mồ côi |
| 3. Toàn vẹn Mã nguồn & Python AST | 25% | **68.25** | AST Python thuần đạt **`39.79%`** (95% CI: `[39.07%, 40.51%]`); `unclosed=37`, `severed=140`, `prose_in_code=4184` |
| 4. Độ khớp Định tuyến Production vs Version A | 20% | **89.81** | **`7024` chunks (`10.19%`)** bị lệch sang `jina_code` do Production nạp theo Version B |
| 5. Kiểm soát Nhiễu kế thừa từ Giai đoạn 1 | 15% | **89.71** | **`7093` chunks** sinh ra từ `102` bản tài liệu Python cũ trùng lặp |

---

## 2.1. RE-AUDIT SCHEMA & TOÀN VẸN DỮ LIỆU (`68.945` + `1.955` CHUNKS)

* **Nguồn tài liệu duy nhất trong `all_chunks.json`:** `531` tệp
* **Trùng `chunk_id` / Thiếu trường metadata / Chunk rỗng:** `0` / `0` / `0`
* **Trùng văn bản toàn phần (`text` y hệt):** `10991` chunks
* **Trùng thân chunk sau khi bóc `> [Ngữ cảnh: ...]`:** **`17230` chunks** *(lỗ hổng bị che bởi Context Header)*
* **Image chunks (`1.955` mục):** Trùng ID=`0`, Text rỗng=`0`, Thiếu URL/Path=`0`

---

## 2.2. PHÂN BỐ ĐỘ DÀI TOKEN & BÓC TÁCH NHÓM CHUNK NGẮN (`< 50` / `< 150` TOKENS)

| Thống kê Token (`cl100k_base`) | Giá trị | Đánh giá |
| :--- | :---: | :--- |
| `min` / `P5` / `P25` / `median` / `mean` / `P95` / `max` | `17` / `41.0` / `85.0` / `194.0` / `280.65` / `651.0` / `739` | `0` chunk vượt `>800` tokens (`optimal 100-600`: `53.03%`) |
| **Chunks `< 150` tokens** | `29397` (`42.64%`) | Tỷ lệ phân mảnh thấp khá cao |
| **Chunks siêu ngắn `< 50` tokens** | `5995` (`8.7%`) | Gồm `982` chunks chỉ là tiêu đề/context mồ côi + `5179` trích đoạn ngắn hợp lệ |
| **Kiểm chứng chéo `tiktoken` (mẫu `2000` chunks)** | `0` lệch > 5 tokens | Độ chính xác trường `token_count` lưu sẵn |

---

## 2.3. TOÀN VẸN MÃ NGUỒN (AST / SEVERED) & ĐỘ NHẠY ĐỊNH TUYẾN (`QWEN3` vs `JINA`)

### Phân loại thực chất các khối mã nguồn (khắc phục lỗi cào bằng 31,94% trước đây)
* **Tổng số fenced code blocks quét được:** `54986` (nằm trong `27524` chunks)
* **Python AST chuẩn (`ast.parse()`):** `7022` | **Python REPL (`>>>`):** `14370` | **Lỗi cú pháp Python thật:** `10627`
* **Ngôn ngữ khác / Shell / SQL / Traceback / Pseudocode:** `17961` | **Văn xuôi bọc nhầm code (`prose_wrapped`):** `4968` khối (trong `4184` chunks)
* **Tỷ lệ Python AST thực chất (`Python chuẩn`):** **`39.79%`** *(kể cả REPL: **`66.81%`**, so với mức đánh đồng toàn bộ code cũ là `12.77%`)*
* **Lỗi cắt ngang & đóng thẻ:** `unclosed_fences=37`, `severed_start=6`, `severed_end=134` *(đã bóc Context Header trước khi quét)*

### Phát hiện Lệch Định tuyến Production (`Version B` vs `Version A`)
| Chiến lược định tuyến | `qwen3_text` (1024d) | `jina_code` (768d) | Nhận xét kiểm định |
| :--- | :---: | :---: | :--- |
| **Version A (Tối ưu theo A/B Benchmark: `code_char_ratio >= 0,50`)** | `54298` | `14647` | Đã chứng minh vượt Version B về `Hit@3/5`, `MRR@5` |
| **Version B (Thực tế đang nạp trong ChromaDB: `ratio >= 0,50 OR code_example`)** | `47274` | `21671` | Lệch **`7024` chunks (`10.19%`)** từ Qwen3 sang Jina |
| **Vùng biên nhạy cảm (`0,40 <= code_char_ratio <= 0,60`)** | `3110` chunks | - | Có `129` chunks dính `prose_wrapped` bị đẩy vào Jina dưới Version B |

---

## 2.4. ĐỘ PHỦ NGÔN NGỮ, SƯ PHẠM & NHIỄU KẾ THỪA TỪ GIAI ĐOẠN 1

* **Phân bố `language`:** {'general': 4252, 'python': 64531, 'math_cs': 162}
* **Phân bố `content_type`:** {'concept': 39330, 'exercise': 1445, 'code_example': 17949, 'debugging_error': 10221}
* **Nhiễu GĐ1 truyền sang GĐ2:** **`7093` chunks** từ `102` tệp Python cũ trùng lặp; `10` tệp gắn nhầm nhãn `VI_*`; `200` ảnh logo lặp + `407` caption tiêu đề trong `image_chunks.json`.

---

## 2.5. DỰ BÁO TÁC ĐỘNG KHI KHẮC PHỤC GIAI ĐOẠN 2 (`BEFORE -> AFTER`)

| Chỉ số | Hiện trạng (`Before`) | Sau lọc trùng/rác & chuẩn Version A (`After`) | Thay đổi |
| :--- | :---: | :---: | :---: |
| **Tổng text/code chunks** | `68945` | `60870` | `-8075` chunks trùng/mồ côi |
| **Định tuyến đồng bộ chuẩn Version A** | `47.291 / 21.654` (Ver B) | `54298 / 14647` (Ver A) | Trả `7024` chunks về `qwen3_text` |
| **Điểm chất lượng tổng hợp `DQI-S2`** | **`83.2 / 100`** | **`92.47 / 100`** | **`+9.27` điểm** |
