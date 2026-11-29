# ĐẦU RA BÓC TÁCH CẤU TRÚC TÀI LIỆU (`03_parser_outputs`)

Thư mục này lưu trữ toàn bộ **kết quả bóc tách bố cục (Markdown, JSON cấu trúc, hình ảnh minh họa & bảng biểu)** được trích xuất qua **MinerU** từ kho tài liệu gốc [`01_original_documents/`](../01_original_documents).

Cấu trúc bên trong `mineru/` được **đồng bộ 1:1** với 6 nhóm (`01_` ➔ `06_`) và phân tách ngôn ngữ `en/` – `vi/` giống hệt [`01_original_documents/`](../01_original_documents).

- **Tổng số tài liệu đã parse:** **531 tài liệu** (khớp 100% với **547 tài liệu gốc** trừ **16 cuốn sách mới** đang chờ parse tại [`02_pending_parse/`](../02_pending_parse)).

---

## CẤU TRÚC ĐỒNG BỘ 1:1 (`03_parser_outputs/mineru/`)

```text
data/03_parser_outputs/
├── README.md                                  # Tài liệu mô tả cấu trúc & đối chiếu đồng bộ
└── mineru/
    ├── _manifest.json
    ├── 01_sach/                               # en: 5, vi: 6   (11/18 đã parse; 7 cuốn mới chờ parse)
    ├── 02_giao_trinh/                         # en: 63, vi: 21 (84/85 đã parse; 1 cuốn mới chờ parse)
    ├── 03_tai_lieu_chuan_docs/                # en: 80, vi: 3  (83/91 đã parse; 8 cuốn mới chờ parse)
    ├── 04_huong_dan_guides/                   # en: 115, vi: 25 (140/140 đã parse 100%)
    ├── 05_bai_tap_contests/                   # vi: 13         (13/13 đã parse 100%)
    └── 06_chuyen_de_song_ngu/                 # en: 100, vi: 100 (200/200 đã parse 100%)
```

| Thư mục con (`mineru/`) | Tiếng Anh (`en/`) | Tiếng Việt (`vi/`) | Đã parse | So với `01_original_documents` |
| :--- | :---: | :---: | :---: | :--- |
| [`mineru/01_sach/`](mineru/01_sach) | 5 | 6 | **11** | 11 / 18 (còn 7 sách mới ở `02_pending_parse`) |
| [`mineru/02_giao_trinh/`](mineru/02_giao_trinh) | 63 | 21 | **84** | 84 / 85 (còn 1 sách mới ở `02_pending_parse`) |
| [`mineru/03_tai_lieu_chuan_docs/`](mineru/03_tai_lieu_chuan_docs) | 80 | 3 | **83** | 83 / 91 (còn 8 tài liệu mới ở `02_pending_parse`) |
| [`mineru/04_huong_dan_guides/`](mineru/04_huong_dan_guides) | 115 | 25 | **140** | **140 / 140 (100% đồng bộ)** |
| [`mineru/05_bai_tap_contests/`](mineru/05_bai_tap_contests) | — | 13 | **13** | **13 / 13 (100% đồng bộ)** |
| [`mineru/06_chuyen_de_song_ngu/`](mineru/06_chuyen_de_song_ngu) | 100 | 100 | **200** | **200 / 200 (100% đồng bộ)** |
| **Tổng cộng** | **363** | **168** | **531** | **531 / 547 (còn 16 sách mới chưa parse)** |

---

## CẤU TRÚC MỖI THƯ MỤC TÀI LIỆU ĐÃ PARSE

Mỗi thư mục con `<TEN_TAI_LIEU>/` bên trong `en/` hoặc `vi/` chứa:
- `<TEN_TAI_LIEU>.md` — Nội dung Markdown đã bóc tách từ MinerU.
- `structured_content.json` / `middle_json.json` — Cấu trúc phân cấp khối văn bản, bảng biểu, code block.
- `images/` — Ảnh trang/bảng/sơ đồ trích xuất (nếu có).
- `_SUCCESS.json` — Cờ xác nhận hoàn tất bóc tách.
