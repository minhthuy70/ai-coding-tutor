# KHO LƯU TRỮ DỮ LIỆU THỬ NGHIỆM GIAI ĐOẠN ĐẦU (`archive/old_data`)

Thư mục này lưu trữ **dữ liệu thử nghiệm đa ngôn ngữ ở giai đoạn đầu của dự án** (dùng để đánh giá và lựa chọn bộ parser PDF như MinerU trước khi hệ thống chuyển sang chuẩn hóa **100% Python** tại [`data/`](../../data)).

> ⚠️ **Lưu ý:** Dữ liệu trong thư mục này chỉ dùng để lưu trữ đối chiếu lịch sử benchmark; **không dùng** cho pipeline RAG hay ChromaDB hiện tại.

---

## CẤU TRÚC THƯ MỤC (`01_` ➔ `04_`)

```text
archive/old_data/
├── README.md                    # Tài liệu mô tả cấu trúc kho lưu trữ cũ
├── 01_original_documents/       # 5 tài liệu PDF thử nghiệm đa ngôn ngữ (20.84 MB)
│   ├── DOC01_C++23_Working_Draft.pdf
│   ├── DOC02_Python_Tutorial.pdf
│   ├── DOC03_The_Java_Language_Java_SE_26_Edition.pdf
│   ├── DOC04_Mathematics_for_Computer_Science.pdf
│   └── DOC05_Security_Engineering_Explained.pdf
├── 02_ground_truth/             # Ground truth & manifest theo từng DOC01..DOC05 (16 tệp)
├── 03_benchmark/                # Cấu hình, kết quả CSV & phương pháp benchmark parser (9 tệp)
└── 04_reports/                  # Báo cáo tổng hợp, so sánh parser & quyết định chọn MinerU (5 tệp)
```

| Thư mục | Nội dung | Số tệp | Dung lượng |
| :--- | :--- | :---: | :---: |
| [`01_original_documents/`](01_original_documents) | 5 tài liệu mẫu ban đầu (C++23, Python, Java SE 26, Math for CS, Security) | **5** | 20.84 MB |
| [`02_ground_truth/`](02_ground_truth) | `GROUND_TRUTH_PAGE_TEMPLATE.md` và `page_manifest.csv` / `synthetic_page_manifest.csv` cho `DOC01`–`DOC05` | **16** | 0.03 MB |
| [`03_benchmark/`](03_benchmark) | `benchmark_config.json`, `benchmark_results.csv`, `processing_times.csv`, `resource_usage.csv`, `synthetic_*` | **9** | 0.07 MB |
| [`04_reports/`](04_reports) | `benchmark_summary.md`/`.json`, `parser_comparison.md`, `final_selection.md`, `synthetic_pdf_benchmark.xlsx` | **5** | 0.06 MB |
| **Tổng cộng** | **Toàn bộ dữ liệu lưu trữ giai đoạn 1** | **35** | **21.00 MB** |
