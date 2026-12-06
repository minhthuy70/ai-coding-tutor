# So sánh 7 Phương pháp Chunking trên 331 Tài liệu Chính thống

| STT | Phương pháp Chunking | File dữ liệu | Tổng Chunks | Token TB | P95 | Max | Chunks có Code (%) | Gãy khối Code (%) | Chunk < 30 tok (%) | Dung lượng |
|:---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | **Fixed-size (500 tok, 50 overlap)** | `01_fixed_size.json` | 38,345 | 498.08 | 500 | 503 | 56.27% | **21.41%** | 0.0% | 86.68 MB |
| 2 | **Recursive / Markdown Header** | `02_recursive_markdown.json` | 98,910 | 173.62 | 609 | 640 | 25.93% | **5.51%** | 19.42% | 93.02 MB |
| 3 | **Semantic (TF-cosine breakpoint)** | `03_semantic.json` | 68,953 | 248.97 | 618 | 640 | 49.64% | **4.97%** | 0.94% | 85.58 MB |
| 4 | **Parent-Child (1200 -> 250 tok)** | `04_parent_child.json` | 136,598 | 125.63 | 249 | 252 | 26.71% | **9.44%** | 15.99% | 111.97 MB |
| 5 | **Adaptive Child (density-aware)** | `05_adaptive_child.json` | 112,538 | 152.62 | 463 | 1,200 | 25.65% | **3.92%** | 17.8% | 105.11 MB |
| 6 | **AST-Aware & Contextual** | `06_ast_aware_contextual.json` | 71,675 | 263.43 | 718 | 2,070 | 35.52% | **0.0%** | 4.31% | 97.58 MB |
| 7 | **JSON-Structured (MinerU blocks + cleaned)** | `07_json_structured.json` | 90,809 | 207.84 | 623 | 3,455 | 25.36% | **0.0%** | 3.61% | 114.73 MB |

---

# Báo cáo Đánh giá Post-Embedding

| Target | Vectors | Hit@5 | Recall@5 | MRR@10 | nDCG@10 | Evidence Coverage@5 | Doc Hit@5 | Doc MRR@10 | Doc nDCG@10 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `02_recursive_markdown` | 98,910 | 48.0% | 31.36% | 0.3336 | 0.2904 | 42.61% | 58.0% | 0.4093 | 0.4871 |
| `07_json_structured` | 90,809 | 47.0% | 31.57% | 0.3242 | 0.2748 | 40.11% | 54.0% | 0.3856 | 0.4675 |
| `05_adaptive_child` | 112,538 | 45.0% | 31.51% | 0.3101 | 0.2745 | 41.12% | 57.0% | 0.3965 | 0.4744 |
| `03_semantic` | 68,953 | 40.0% | 28.9% | 0.3037 | 0.2729 | 34.72% | 53.0% | 0.3691 | 0.4422 |
| `06_ast_aware_contextual` | 71,675 | 48.0% | 31.29% | 0.2963 | 0.2686 | 40.76% | 59.0% | 0.3793 | 0.4739 |
| `04_parent_child` | 136,598 | 42.0% | 27.49% | 0.2838 | 0.2628 | 36.48% | 57.0% | 0.3712 | 0.4496 |
| `01_fixed_size` | 38,345 | 36.0% | 23.57% | 0.2519 | 0.2202 | 33.19% | 53.0% | 0.3325 | 0.4123 |
