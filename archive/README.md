# KHO LƯU TRỮ LỊCH SỬ DỰ ÁN (`archive/`)

Thư mục này lưu trữ toàn bộ **tài liệu thiết kế cũ, báo cáo tiến độ giai đoạn đầu, dữ liệu benchmark đa ngôn ngữ và script xuất báo cáo cũ**, tách biệt hoàn toàn khỏi hệ thống sản xuất hiện tại (`backend/`, `frontend/`, `data/`).

---

## CẤU TRÚC THƯ MỤC (`01_` ➔ `04_`)

```text
archive/
├── README.md                           # Tổng quan cấu trúc kho lưu trữ
├── 01_docs_and_reports/                # Tài liệu đặc tả, báo cáo, lộ trình & ghi chú thiết kế cũ
│   ├── reports/                        # Báo cáo trao đổi giảng viên & đặc tả giao diện (.md, .txt, .docx)
│   ├── roadmaps_plans/                 # Lộ trình triển khai, định hướng & kế hoạch tuần
│   ├── dactaUC/                        # Đặc tả Use Cases (dactauc.md & tài liệu UC)
│   ├── guides_notes/                   # Hướng dẫn tích hợp AI & danh sách tính năng ban đầu
│   ├── NANG-CAP/                       # Ghi chú nâng cấp hệ thống
│   ├── lythuyet/                       # Tài liệu lý thuyết nền tảng
│   ├── rules/                          # Quy tắc phát triển cũ
│   └── struc/                          # Tài liệu cấu trúc hệ thống cũ
├── 02_old_data_benchmark/              # Dữ liệu thử nghiệm benchmark parser giai đoạn 1 (DOC01–DOC05)
├── 03_archived_languages_cpp_java/     # Dữ liệu C++ & Java đã lưu trữ khi chuyển sang 100% Python
└── 04_legacy_scripts/                  # Script tiện ích cũ (export_word_doc.py)
```

| Thư mục | Mô tả | Số tệp | Dung lượng |
| :--- | :--- | :---: | :---: |
| [`01_docs_and_reports/`](01_docs_and_reports) | Báo cáo, lộ trình, đặc tả Use Case, hướng dẫn & ghi chú thiết kế cũ | **34** | 2.19 MB |
| [`02_old_data_benchmark/`](02_old_data_benchmark) | Bộ dữ liệu benchmark đa ngôn ngữ giai đoạn 1 (`DOC01`–`DOC05`) | **36** | 21.00 MB |
| [`03_archived_languages_cpp_java/`](03_archived_languages_cpp_java) | Kho tài liệu & parser output C++ / Java cũ | **378** | 155.61 MB |
| [`04_legacy_scripts/`](04_legacy_scripts) | Script xuất tài liệu Word cũ (`export_word_doc.py`) | **1** | 0.11 MB |
| **Tổng cộng** | **Toàn bộ kho lưu trữ lịch sử** | **449** | **178.91 MB** |
