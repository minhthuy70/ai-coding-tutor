# DATA DIRECTORY — TỔNG QUAN KHO DỮ LIỆU RAG ĐA PHƯƠNG THỨC

Thư mục `data/` quản lý toàn bộ vòng đời dữ liệu từ tài liệu gốc, bóc tách cấu trúc, làm sạch, phân đoạn ngữ cảnh, nhúng vector đến cơ sở dữ liệu Vector Database.

---

## 🗺️ SƠ ĐỒ VÒNG ĐỜI DỮ LIỆU (DATA PIPELINE)

```mermaid
flowchart LR
    A["01_original_documents\n(547 Tài liệu gốc 01–06)"] --> B["03_parser_outputs\n(531 MinerU Markdown & Ảnh)"]
    A -. "16 sách mới chờ parse" .-> P["02_pending_parse\n(16 PDF chưa parse)"]
    B --> C["06_rag_dataset/cleaned\n(531 Clean Markdown NFC)"]
    C --> D["06_rag_dataset/chunks\n(68,945 Chunks)"]
    D --> E["08_rag_dataset\n(47,291 Qwen3 + 21,654 Jina)"]
    E --> F["09_chromadb\n(Vector DB HNSW 68,945 Records)"]
```

---

## 📂 CẤU TRÚC CHI TIẾT CÁC THƯ MỤC

| Thư mục | Mục đích sử dụng | Quy mô hiện tại | Định dạng dữ liệu |
| :--- | :--- | :---: | :--- |
| **`01_original_documents/`** | Kho sách, giáo trình, docs, hướng dẫn, bài tập & chuyên đề song ngữ chính thống (`01_`–`06_`, `en/`–`vi/`). | **547 tệp** (452.82 MB) | `.pdf`, `.rst`, `.md`, `.html` |
| **`02_pending_parse/`** | Khu vực gom 16 cuốn sách mới bổ sung đang chờ chạy MinerU parser. | **16 tệp** (107.80 MB) | `.pdf` |
| **`03_parser_outputs/mineru/`** | Đầu ra bóc tách layout từ MinerU đồng bộ 1:1 theo `01_`–`06_`, `en/`–`vi/`. | **531 tài liệu** | `.md`, `.json`, `images/` |
| **`04_benchmark/`** | Bộ câu hỏi kiểm thử truy vấn RAG, ground truth và benchmark queries. | **6 tệp** | `.json` |
| **`06_rag_dataset/`** | Dữ liệu trung gian RAG đã làm sạch (`cleaned/`) và chia đoạn (`chunks/all_chunks.json`). | **531 `.md` / 68,945 chunks** | `.md`, `.json` |
| **`08_rag_dataset/`** | Kho lưu trữ các vector nhúng sinh ra từ Kaggle GPU (`qwen3_text` & `jina_code`). | **68,945 vectors** | `.jsonl`, `.tar.gz` |
| **`09_chromadb/`** | Cơ sở dữ liệu vector ChromaDB PersistentClient phục vụ truy vấn trực tiếp. | **68,945 records** | `.sqlite3`, `.bin` |

---

## 🚀 QUY TẮC BẢO QUẢN & GIT LFS

- Các tệp dữ liệu lớn (> 50 MB) như `data/06_rag_dataset/chunks/all_chunks.json`, `data/08_rag_dataset/embeddings/*/*.jsonl`, `data/09_chromadb/chroma.sqlite3` và `*.bin` được theo dõi an toàn qua **Git LFS** (Large File Storage).
- Chi tiết cấu trúc & ghi nguồn tài liệu gốc xem tại [01_original_documents/README.md](01_original_documents/README.md).
