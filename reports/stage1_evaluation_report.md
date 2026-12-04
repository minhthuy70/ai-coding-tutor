# BÁO CÁO KIỂM ĐỊNH GIAI ĐOẠN 1 (STAGE 1 SOTA DEEP AUDIT REPORT)

> **Thời điểm chạy:** 2026-12-04T16:18:55
> **Phạm vi:** `531` tài liệu Markdown sạch, `323` PDF gốc đối chiếu & `1955` mục ảnh đa phương thức
> **Chỉ số chất lượng tổng hợp (`DQI-S1`):** **`91.62 / 100`** (Kỳ vọng sau khắc phục: **`99.86 / 100`**, `+8.24` điểm)

### Bảng Chỉ số Chất lượng 5 Trụ cột (`DQI-S1`) & Khoảng tin cậy 95% Wilson
| Trụ cột đánh giá | Trọng số | Điểm | Ghi chú định lượng |
| :--- | :---: | :---: | :--- |
| 1. Vệ sinh văn bản & Mã hóa tiếng Việt | 25% | **93.6** | `hard_pass`: `492/531` (95% Wilson CI: `[90.12%, 94.58%]`) |
| 2. Toàn vẹn cấu trúc Code & LaTeX AST | 25% | **91.34** | Kiểm tra `14987` công thức (`brace=4`, `arity=0`, `dangling=1`) |
| 3. Độ tinh sạch không trùng lặp ngữ nghĩa | 20% | **80.79** | `102` bản cũ trùng lặp trong `28` cụm |
| 4. Độ trung thực đối chiếu PDF gốc (`PyMuPDF`) | 15% | **99.07** | `323` PDF khớp tên (`truncated=0`, `bloated=3`) |
| 5. Chất lượng ảnh đa phương thức (`dHash` & Entropy) | 15% | **95.81** | `0` ảnh thiếu/hỏng; `200` logo lặp + `413` ảnh ít thông tin |

---

## 1. KẾT QUẢ KIỂM ĐỊNH VĂN BẢN, FONT TIẾNG VIỆT, LATEX AST & BẢNG BIỂU (`531` TÀI LIỆU)

| Hạng mục kiểm định | Kết quả thực tế | Trạng thái |
| :--- | :---: | :---: |
| **Tổng tài liệu kiểm tra** | `531` | - |
| **Đạt chuẩn toàn diện (`hard_pass`)** | `492 / 531` (95% CI: `[90.12%, 94.58%]`) | CẦN RÀ SOÁT |
| **Lỗi UTF-8 / Replacement `U+FFFD` / Mojibake / TCVN3** | `24` tệp | CẢNH BÁO |
| **Cảnh báo mật độ dấu tiếng Việt thấp bất thường (`VI_*`)** | `17` tệp (`10` gắn nhầm nhãn tiếng Anh) | CẦN KIỂM TRA |
| **Lỗi LaTeX sâu & AST (`$$` lẻ, `$` lẻ, rỗng, `\left`/`\right`, `\begin`/`\end`, `{}`/`^_`/`\frac`)** | `9` tệp (trên `14987` công thức) | CẢNH BÁO |
| **Code block chưa đóng thẻ (`unclosed_fences`)** | `11` tệp | FAIL |
| **Cảnh báo văn xuôi bị bọc trong code block (`prose_wrapped_as_code`)** | `85` tệp (`3396` khối) | LỖI CẤU TRÚC |
| **Cảnh báo bảng Markdown lệch số cột** | `37` tệp (`115` bảng) | CẢNH BÁO |
| **Cảnh báo từ dính khoảng trắng OCR (>=24 ký tự thường liền nhau)** | `30` tệp | RÀ SOÁT OCR |
| **Cảnh báo tiêu đề đầu/chân trang lặp lại >= 15 lần (`running_headers`)** | `61` tệp | RÀ SOÁT BOILERPLATE |

### Chi tiết các tài liệu bị gắn cờ (tối đa 25 mục đầu)
| Tệp | Hard Pass | Lỗi LaTeX / Encoding chi tiết | Cảnh báo cấu trúc |
| :--- | :---: | :--- | :--- |
| `COMMON_01_MIT_Mathematics_for_CS_and_DSA.md` | FAIL | U+FFFD=4 | malformed_tables=1, running_headers=9 |
| `EN_PDF_002_Oxford_Python_for_Econometrics_Statistics_Kevin_Sheppard.md` | FAIL | empty_math=2, env_mismatch=2, brace_err=1 | huge_code_blocks=1, prose_wrapped_as_code=124, running_headers=2 |
| `EN_PDF_006_Programming_Computer_Vision_with_Python_Jan_Erik_Solem.md` | PASS | - | malformed_tables=3 |
| `EN_PDF_068_Python_3.11_c-api.md` | PASS | - | malformed_tables=1, prose_wrapped_as_code=6, glued_ocr=3, running_headers=8 |
| `EN_PDF_069_Python_3.11_extending.md` | PASS | - | prose_wrapped_as_code=3, glued_ocr=1, running_headers=2 |
| `EN_PDF_070_Python_3.11_faq.md` | PASS | - | malformed_tables=1, prose_wrapped_as_code=2, glued_ocr=1 |
| `EN_PDF_081_Python_3.11_howto-logging-cookbook.md` | PASS | - | running_headers=2 |
| `EN_PDF_088_Python_3.11_installing.md` | PASS | - | malformed_tables=2, prose_wrapped_as_code=2, glued_ocr=1 |
| `EN_PDF_089_Python_3.11_library.md` | FAIL | U+FFFD=2 | malformed_tables=8, prose_wrapped_as_code=27, glued_ocr=10, running_headers=23 |
| `EN_PDF_090_Python_3.11_reference.md` | PASS | - | malformed_tables=4, prose_wrapped_as_code=2, glued_ocr=1, running_headers=2 |
| `EN_PDF_091_Python_3.11_tutorial.md` | PASS | - | malformed_tables=1, prose_wrapped_as_code=3, glued_ocr=1, running_headers=2 |
| `EN_PDF_092_Python_3.11_using.md` | PASS | - | prose_wrapped_as_code=3, glued_ocr=1 |
| `EN_PDF_094_Python_3.10_c-api.md` | PASS | - | prose_wrapped_as_code=3, glued_ocr=3, running_headers=8 |
| `EN_PDF_095_Python_3.10_distributing.md` | PASS | - | prose_wrapped_as_code=1, glued_ocr=1 |
| `EN_PDF_096_Python_3.10_extending.md` | PASS | - | prose_wrapped_as_code=1, glued_ocr=1, running_headers=2 |
| `EN_PDF_097_Python_3.10_faq.md` | PASS | - | prose_wrapped_as_code=1, glued_ocr=1 |
| `EN_PDF_106_Python_3.10_howto-logging-cookbook.md` | PASS | - | running_headers=2 |
| `EN_PDF_114_Python_3.10_installing.md` | PASS | - | malformed_tables=1, prose_wrapped_as_code=1, glued_ocr=1 |
| `EN_PDF_115_Python_3.10_library.md` | FAIL | odd_$$, U+FFFD=2 | malformed_tables=6, huge_code_blocks=23, prose_wrapped_as_code=634, glued_ocr=6, running_headers=19 |
| `EN_PDF_116_Python_3.10_reference.md` | PASS | - | malformed_tables=2, prose_wrapped_as_code=1, glued_ocr=1, running_headers=2 |
| `EN_PDF_117_Python_3.10_tutorial.md` | PASS | - | prose_wrapped_as_code=1, glued_ocr=1, running_headers=2 |
| `EN_PDF_118_Python_3.10_using.md` | PASS | - | prose_wrapped_as_code=1, glued_ocr=1 |
| `EN_PDF_120_Python_3.9_c-api.md` | PASS | - | prose_wrapped_as_code=2, glued_ocr=2, running_headers=5 |
| `EN_PDF_121_Python_3.9_distributing.md` | PASS | - | prose_wrapped_as_code=1 |
| `EN_PDF_122_Python_3.9_extending.md` | PASS | - | prose_wrapped_as_code=1, running_headers=2 |

---

## 2. KIỂM ĐỊNH CHỐNG TRÙNG LẶP 2 TẦNG (`SHA-256` + `MinHash/Jaccard >= 0.85`)

* **Nhóm trùng tuyệt đối (SHA-256):** `0` nhóm
* **Cặp trùng gần nội dung (Jaccard >= 0.85):** `233` cặp — gom thành **`28` cụm phiên bản trùng lặp** (có thể lọc bỏ `102` bản dư thừa)
* **Cặp bao hàm cao (Containment >= 0.90, Jaccard < 0.85 — ví dụ chương lẻ vs sách gộp):** `107` cặp
* **Cặp giao thoa trung bình / khác định dạng (Jaccard 0.60–0.85 hoặc Containment 0.75–0.90):** `297` cặp

### Cụm phiên bản trùng lặp và đề xuất giữ/lọc (top 15 cụm)
| Cụm | Số bản | Đề xuất GIỮ lại | Các bản trùng đề xuất LỌC BỎ |
| :---: | :---: | :--- | :--- |
| #1 | 8 | `EN_PDF_084_Python_3.11_howto-sockets.md` | `EN_PDF_110_Python_3.10_howto-sockets.md`, `EN_PDF_135_Python_3.9_howto-sockets.md`, `EN_PDF_160_Python_3.8_howto-sockets.md`, `EN_PDF_186_Python_3.7_howto-sockets.md` (+3 bản khác) |
| #2 | 6 | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_096_Python_3.10_extending.md`, `EN_PDF_122_Python_3.9_extending.md`, `EN_PDF_147_Python_3.8_extending.md`, `EN_PDF_172_Python_3.7_extending.md` (+1 bản khác) |
| #3 | 6 | `EN_PDF_070_Python_3.11_faq.md` | `EN_PDF_097_Python_3.10_faq.md`, `EN_PDF_123_Python_3.9_faq.md`, `EN_PDF_148_Python_3.8_faq.md`, `EN_PDF_173_Python_3.7_faq.md` (+1 bản khác) |
| #4 | 6 | `EN_PDF_072_Python_3.11_howto-argparse.md` | `EN_PDF_099_Python_3.10_howto-argparse.md`, `EN_PDF_124_Python_3.9_howto-argparse.md`, `EN_PDF_149_Python_3.8_howto-argparse.md`, `EN_PDF_174_Python_3.7_howto-argparse.md` (+1 bản khác) |
| #5 | 6 | `EN_PDF_073_Python_3.11_howto-curses.md` | `EN_PDF_101_Python_3.10_howto-curses.md`, `EN_PDF_126_Python_3.9_howto-curses.md`, `EN_PDF_151_Python_3.8_howto-curses.md`, `EN_PDF_177_Python_3.7_howto-curses.md` (+1 bản khác) |
| #6 | 6 | `EN_PDF_076_Python_3.11_howto-functional.md` | `EN_PDF_103_Python_3.10_howto-functional.md`, `EN_PDF_128_Python_3.9_howto-functional.md`, `EN_PDF_153_Python_3.8_howto-functional.md`, `EN_PDF_179_Python_3.7_howto-functional.md` (+1 bản khác) |
| #7 | 6 | `EN_PDF_079_Python_3.11_howto-ipaddress.md` | `EN_PDF_105_Python_3.10_howto-ipaddress.md`, `EN_PDF_130_Python_3.9_howto-ipaddress.md`, `EN_PDF_155_Python_3.8_howto-ipaddress.md`, `EN_PDF_181_Python_3.7_howto-ipaddress.md` (+1 bản khác) |
| #8 | 6 | `EN_PDF_083_Python_3.11_howto-regex.md` | `EN_PDF_109_Python_3.10_howto-regex.md`, `EN_PDF_134_Python_3.9_howto-regex.md`, `EN_PDF_159_Python_3.8_howto-regex.md`, `EN_PDF_185_Python_3.7_howto-regex.md` (+1 bản khác) |
| #9 | 6 | `EN_PDF_087_Python_3.11_howto-urllib2.md` | `EN_PDF_113_Python_3.10_howto-urllib2.md`, `EN_PDF_138_Python_3.9_howto-urllib2.md`, `EN_PDF_163_Python_3.8_howto-urllib2.md`, `EN_PDF_189_Python_3.7_howto-urllib2.md` (+1 bản khác) |
| #10 | 6 | `EN_PDF_107_Python_3.10_howto-logging.md` | `EN_PDF_132_Python_3.9_howto-logging.md`, `EN_PDF_157_Python_3.8_howto-logging.md`, `EN_PDF_183_Python_3.7_howto-logging.md`, `EN_PDF_209_Python_3.6_howto-logging.md` (+1 bản khác) |
| #11 | 6 | `EN_PDF_108_Python_3.10_howto-pyporting.md` | `EN_PDF_133_Python_3.9_howto-pyporting.md`, `EN_PDF_158_Python_3.8_howto-pyporting.md`, `EN_PDF_184_Python_3.7_howto-pyporting.md`, `EN_PDF_210_Python_3.6_howto-pyporting.md` (+1 bản khác) |
| #12 | 6 | `EN_PDF_117_Python_3.10_tutorial.md` | `EN_PDF_142_Python_3.9_tutorial.md`, `EN_PDF_167_Python_3.8_tutorial.md`, `EN_PDF_193_Python_3.7_tutorial.md`, `EN_PDF_219_Python_3.6_tutorial.md` (+1 bản khác) |
| #13 | 6 | `EN_PDF_247_Python_3.12.8_howto-instrumentation.md` | `EN_PDF_078_Python_3.11_howto-instrumentation.md`, `EN_PDF_104_Python_3.10_howto-instrumentation.md`, `EN_PDF_129_Python_3.9_howto-instrumentation.md`, `EN_PDF_154_Python_3.8_howto-instrumentation.md` (+1 bản khác) |
| #14 | 5 | `EN_PDF_086_Python_3.11_howto-unicode.md` | `EN_PDF_112_Python_3.10_howto-unicode.md`, `EN_PDF_137_Python_3.9_howto-unicode.md`, `EN_PDF_162_Python_3.8_howto-unicode.md`, `EN_PDF_188_Python_3.7_howto-unicode.md` |
| #15 | 5 | `EN_PDF_100_Python_3.10_howto-clinic.md` | `EN_PDF_125_Python_3.9_howto-clinic.md`, `EN_PDF_150_Python_3.8_howto-clinic.md`, `EN_PDF_175_Python_3.7_howto-clinic.md`, `EN_PDF_201_Python_3.6_howto-clinic.md` |

| Loại trùng lặp | Tài liệu A | Tài liệu B | Jaccard | Containment |
| :--- | :--- | :--- | :---: | :---: |
| Near-Duplicate | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_096_Python_3.10_extending.md` | 0.8793 | 0.9482 |
| Near-Duplicate | `EN_PDF_070_Python_3.11_faq.md` | `EN_PDF_097_Python_3.10_faq.md` | 0.855 | 0.9325 |
| Near-Duplicate | `EN_PDF_071_Python_3.11_howto-annotations.md` | `EN_PDF_098_Python_3.10_howto-annotations.md` | 0.9276 | 0.9634 |
| Near-Duplicate | `EN_PDF_072_Python_3.11_howto-argparse.md` | `EN_PDF_099_Python_3.10_howto-argparse.md` | 0.9171 | 0.9922 |
| Near-Duplicate | `EN_PDF_073_Python_3.11_howto-curses.md` | `EN_PDF_101_Python_3.10_howto-curses.md` | 0.9761 | 0.9892 |
| Near-Duplicate | `EN_PDF_073_Python_3.11_howto-curses.md` | `EN_PDF_126_Python_3.9_howto-curses.md` | 0.9685 | 0.9852 |
| Near-Duplicate | `EN_PDF_073_Python_3.11_howto-curses.md` | `EN_PDF_151_Python_3.8_howto-curses.md` | 0.9682 | 0.9893 |
| Near-Duplicate | `EN_PDF_073_Python_3.11_howto-curses.md` | `EN_PDF_177_Python_3.7_howto-curses.md` | 0.9671 | 0.9887 |
| Near-Duplicate | `EN_PDF_073_Python_3.11_howto-curses.md` | `EN_PDF_203_Python_3.6_howto-curses.md` | 0.9502 | 0.9785 |
| Near-Duplicate | `EN_PDF_074_Python_3.11_howto-descriptor.md` | `EN_PDF_102_Python_3.10_howto-descriptor.md` | 0.929 | 0.9723 |
| Near-Duplicate | `EN_PDF_076_Python_3.11_howto-functional.md` | `EN_PDF_103_Python_3.10_howto-functional.md` | 0.9833 | 0.9918 |
| Near-Duplicate | `EN_PDF_076_Python_3.11_howto-functional.md` | `EN_PDF_128_Python_3.9_howto-functional.md` | 0.9693 | 0.9848 |
| Near-Duplicate | `EN_PDF_076_Python_3.11_howto-functional.md` | `EN_PDF_153_Python_3.8_howto-functional.md` | 0.9598 | 0.9803 |
| Near-Duplicate | `EN_PDF_076_Python_3.11_howto-functional.md` | `EN_PDF_179_Python_3.7_howto-functional.md` | 0.9606 | 0.9807 |
| Near-Duplicate | `EN_PDF_076_Python_3.11_howto-functional.md` | `EN_PDF_205_Python_3.6_howto-functional.md` | 0.9122 | 0.9573 |
| Subset Containment | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_122_Python_3.9_extending.md` | 0.8464 | 0.9388 |
| Subset Containment | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_147_Python_3.8_extending.md` | 0.8237 | 0.9312 |
| Subset Containment | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_172_Python_3.7_extending.md` | 0.8097 | 0.9273 |
| Subset Containment | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_198_Python_3.6_extending.md` | 0.7723 | 0.9037 |
| Subset Containment | `EN_PDF_070_Python_3.11_faq.md` | `EN_PDF_123_Python_3.9_faq.md` | 0.8127 | 0.9226 |
| Subset Containment | `EN_PDF_072_Python_3.11_howto-argparse.md` | `EN_PDF_124_Python_3.9_howto-argparse.md` | 0.8446 | 0.9486 |
| Subset Containment | `EN_PDF_072_Python_3.11_howto-argparse.md` | `EN_PDF_149_Python_3.8_howto-argparse.md` | 0.8446 | 0.9486 |
| Subset Containment | `EN_PDF_072_Python_3.11_howto-argparse.md` | `EN_PDF_174_Python_3.7_howto-argparse.md` | 0.8434 | 0.9479 |
| Subset Containment | `EN_PDF_072_Python_3.11_howto-argparse.md` | `EN_PDF_200_Python_3.6_howto-argparse.md` | 0.7976 | 0.9128 |
| Subset Containment | `EN_PDF_074_Python_3.11_howto-descriptor.md` | `EN_PDF_127_Python_3.9_howto-descriptor.md` | 0.8495 | 0.9319 |
| Subset Containment | `EN_PDF_075_Python_3.11_howto-enum.md` | `EN_PDF_246_Python_3.12.8_howto-enum.md` | 0.8175 | 0.9141 |
| Subset Containment | `EN_PDF_076_Python_3.11_howto-functional.md` | `EN_PY_076_Functional_Programming_HOWTO_Iterators_Itertools.md` | 0.274 | 0.9354 |
| Subset Containment | `EN_PDF_081_Python_3.11_howto-logging-cookbook.md` | `EN_PDF_131_Python_3.9_howto-logging-cookbook.md` | 0.6794 | 0.9221 |
| Subset Containment | `EN_PDF_081_Python_3.11_howto-logging-cookbook.md` | `EN_PDF_156_Python_3.8_howto-logging-cookbook.md` | 0.6446 | 0.9189 |
| Subset Containment | `EN_PDF_081_Python_3.11_howto-logging-cookbook.md` | `EN_PDF_182_Python_3.7_howto-logging-cookbook.md` | 0.6359 | 0.9112 |
| Cross-Format / Moderate Overlap | `EN_PDF_068_Python_3.11_c-api.md` | `EN_PDF_094_Python_3.10_c-api.md` | 0.7188 | 0.8519 |
| Cross-Format / Moderate Overlap | `EN_PDF_068_Python_3.11_c-api.md` | `EN_PDF_120_Python_3.9_c-api.md` | 0.5977 | 0.7932 |
| Cross-Format / Moderate Overlap | `EN_PDF_068_Python_3.11_c-api.md` | `EN_PDF_145_Python_3.8_c-api.md` | 0.5631 | 0.7755 |
| Cross-Format / Moderate Overlap | `EN_PDF_068_Python_3.11_c-api.md` | `EN_PDF_170_Python_3.7_c-api.md` | 0.5201 | 0.7857 |
| Cross-Format / Moderate Overlap | `EN_PDF_068_Python_3.11_c-api.md` | `EN_PDF_196_Python_3.6_c-api.md` | 0.4742 | 0.7584 |
| Cross-Format / Moderate Overlap | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_088_Python_3.11_installing.md` | 0.3527 | 0.8722 |
| Cross-Format / Moderate Overlap | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_114_Python_3.10_installing.md` | 0.2913 | 0.7886 |
| Cross-Format / Moderate Overlap | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_121_Python_3.9_distributing.md` | 0.2737 | 0.7925 |
| Cross-Format / Moderate Overlap | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_139_Python_3.9_installing.md` | 0.2717 | 0.7754 |
| Cross-Format / Moderate Overlap | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_146_Python_3.8_distributing.md` | 0.2682 | 0.7909 |
| Cross-Format / Moderate Overlap | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_164_Python_3.8_installing.md` | 0.2662 | 0.7731 |
| Cross-Format / Moderate Overlap | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_171_Python_3.7_distributing.md` | 0.2584 | 0.7816 |
| Cross-Format / Moderate Overlap | `EN_PDF_069_Python_3.11_extending.md` | `EN_PDF_190_Python_3.7_installing.md` | 0.2562 | 0.7607 |
| Cross-Format / Moderate Overlap | `EN_PDF_070_Python_3.11_faq.md` | `EN_PDF_148_Python_3.8_faq.md` | 0.7596 | 0.8992 |
| Cross-Format / Moderate Overlap | `EN_PDF_070_Python_3.11_faq.md` | `EN_PDF_173_Python_3.7_faq.md` | 0.7263 | 0.8746 |

---

## 3. KIỂM ĐỊNH TOÀN VẸN TÀI NGUYÊN ẢNH ĐA PHƯƠNG THỨC (`1.955` MỤC)

| Tiêu chí kiểm định ảnh | Kết quả | Đánh giá |
| :--- | :---: | :--- |
| **Tổng bản ghi `image_chunks.json`** | `1955` | - |
| **Tệp ảnh thiếu trên đĩa (HTTP 404)** | `0` | PASS |
| **Tệp ảnh hỏng / 0 byte / lỗi Pillow** | `0` | PASS |
| **Lệch `relative_url` `/static/mineru/`** | `0` | PASS |
| **Lệch kích thước pixel (`width`/`height` vs metadata)** | `0` | PASS |
| **Đường dẫn ảnh lặp giữa nhiều chunk** | `0` | Thông tin |
| **Ảnh trùng thị giác (dHash cụm >= 3 — logo/banner lặp lại)** | `200` | Nên loại khỏi kho RAG |
| **Ảnh ít thông tin / nền trống (Entropy < 1.5 bits)** | `413` | Ảnh trang trí / hộp trống |
| **Mục rỗng `caption`** | `433` (`22.15%`) | Trong đó **`228` sơ đồ lớn giàu thông tin** nên ưu tiên sinh VLM caption, còn lại `205` ảnh nhỏ/logo lặp/entropy thấp |
| **Caption nhiễu dù không rỗng (`## Heading` / `<15` ký tự rác)** | `407` heading + `42` chuỗi ngắn | Tổng **`272` sơ đồ lớn** bị gắn caption nhiễu (chỉ `661` mục có tiền tố `Figure/Hình/Table...` chuẩn) |
| **Mục có tổng `text < 100` ký tự** | `25` | Cần làm giàu ngữ cảnh |

---

## 4. ĐỐI CHIẾU ĐỘ TRUNG THỰC VỚI PDF GỐC (`PyMuPDF SOURCE FIDELITY`)

* **Số PDF gốc khớp tên tệp 1:1:** `323 / 339` tệp (`32598` trang PDF gốc)
* **Tỷ lệ bảo toàn số từ (`md_words / pdf_words`):** Trung bình **`1.0037`**, Trung vị **`0.9548`**
* **PDF scan được MinerU OCR cứu thành công (`pdf_words < 50` nhưng Markdown >= 200 từ):** `14` tệp
* **Tệp nghi thiếu hụt nội dung nặng (`ratio < 0,45`):** `0` tệp
* **Tệp nghi phình lặp nội dung (`ratio > 2,20`):** `3` tệp

| Dạng bất thường | Tệp | Số trang PDF | Từ PDF gốc | Từ Markdown sạch | Tỷ lệ |
| :--- | :--- | :---: | :---: | :---: | :---: |
| Nghi phình lặp (>2.2) | `EN_PDF_032_MIT_6002_Lec13_Lec13_Classification_Algorithms_in_Python.md` | 34 | 942 | 2426 | 2.5754 |
| Nghi phình lặp (>2.2) | `VI_PDF_001_CTU_Ngon_Ngu_Lap_Trinh_Python_Do_Thanh_Nghi.md` | 140 | 2567 | 6681 | 2.6026 |
| Nghi phình lặp (>2.2) | `VI_PY_03_CTU_Giao_Trinh_Python3_DoThanhNghi.md` | 141 | 2568 | 6420 | 2.5 |

---

## 5. DỰ BÁO TÁC ĐỘNG KHI KHẮC PHỤC CÁC LỖI GIAI ĐOẠN 1 (`BEFORE -> AFTER`)

| Chỉ số kho tri thức | Hiện trạng (`Before`) | Sau làm sạch & lọc (`After`) | Thay đổi |
| :--- | :---: | :---: | :---: |
| **Số tài liệu văn bản sạch** | `531` | `429` | `-102` bản cũ trùng lặp |
| **Số ảnh minh họa giữ lại** | `1955` | `1750` | `-205` ảnh logo/ít thông tin (còn đúng `228` mục cần VLM caption) |
| **Điểm chất lượng tổng hợp `DQI-S1`** | **`91.62 / 100`** | **`99.86 / 100`** | **`+8.24` điểm** |
