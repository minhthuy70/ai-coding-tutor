# KHO TÀI LIỆU NGUYÊN BẢN PYTHON CHÍNH THỐNG (`01_original_documents`)

Thư mục này lưu trữ toàn bộ **tài liệu nguyên bản chính thống** phục vụ xây dựng kho tri thức RAG cho hệ thống **AI Coding Tutor (Python Socratic Tutor)**. Toàn bộ kho đã được tái cấu trúc thống nhất theo 6 nhóm chuẩn (`01_` ➔ `06_`), phân tách rõ ngôn ngữ `en/` – `vi/` bên trong từng nhóm, và loại bỏ toàn bộ bản trùng lặp MD5 cũng như các thư mục cache tạm.

- **Tổng quy mô sau tái cấu trúc:** **547 tệp tài liệu** (**452.82 MB**) chia thành **6 thư mục chính**.

---

## 1. CẤU TRÚC THƯ MỤC CHUẨN HÓA

```text
data/01_original_documents/
├── README.md                                  # Tài liệu mô tả cấu trúc & ghi nguồn chính thống
├── catalog_307_authentic_documents.json       # Metadata JSON chi tiết của 307 tài liệu cốt lõi
├── DANH_MUC_307_TAI_LIEU_CHINH_THONG.md       # Bảng kê chi tiết 307 tài liệu
│
├── 01_sach/                                   # Sách chuyên khảo Python (en: 12, vi: 6)
│   ├── en/
│   └── vi/
├── 02_giao_trinh/                             # Giáo trình & Bài giảng Đại học (en: 64, vi: 21)
│   ├── en/
│   └── vi/
├── 03_tai_lieu_chuan_docs/                    # Tài liệu đặc tả kỹ thuật & Official Docs (en: 88, vi: 3)
│   ├── en/
│   └── vi/
├── 04_huong_dan_guides/                       # Hướng dẫn thực hành, HOWTOs, Debugging (en: 115, vi: 25)
│   ├── en/
│   └── vi/
├── 05_bai_tap_contests/                       # Bộ bài tập giải thuật & Đề thi thực hành (vi: 13)
│   └── vi/
└── 06_chuyen_de_song_ngu/                     # Bộ 200 chuyên đề chuẩn hóa song ngữ (en: 100, vi: 100)
    ├── en/
    ├── vi/
    └── catalog_200_authentic_python_docs.json
```

| Thư mục | Mô tả phân loại | Tiếng Anh (`en/`) | Tiếng Việt (`vi/`) | Tổng tệp | Dung lượng |
| :--- | :--- | :---: | :---: | :---: | :---: |
| [`01_sach/`](01_sach) | Sách chuyên khảo kinh điển (*Think Python/Stats/Complexity/DSP/Bayes*, *Python for Everybody*, *GoalKicker*, *Wikibooks*, sách Python Việt) | 12 | 6 | **18** | 44.18 MB |
| [`02_giao_trinh/`](02_giao_trinh) | Giáo trình & bài giảng chính quy (*MIT 6.0001/6.0002*, *MIT Math for CS*, *Cornell CS1110*, *Oxford*, *Cambridge*, *Scipy Lecture Notes*, ĐH Cần Thơ, ĐHQG TP.HCM, ĐH Xây Dựng) | 64 | 21 | **85** | 169.90 MB |
| [`03_tai_lieu_chuan_docs/`](03_tai_lieu_chuan_docs) | Tài liệu chuẩn kỹ thuật (*CPython 3.7–3.12 Official Manuals*, *NumPy Guide/Ref*, *Matplotlib Ref*, *PEP 8*, *Computer Vision*, *ArXiv*, chuyên đề OOP/JSON/SQLite) | 88 | 3 | **91** | 188.25 MB |
| [`04_huong_dan_guides/`](04_huong_dan_guides) | Hướng dẫn thực hành, *PSF HOWTOs*, *Debugging*, *Big-O Cheat Sheet*, *Microsoft SDL*, lab thực hành | 115 | 25 | **140** | 36.73 MB |
| [`05_bai_tap_contests/`](05_bai_tap_contests) | Bộ bài tập lập trình, cấu trúc dữ liệu & đề thi thực hành có lời giải/testcase | — | 13 | **13** | 11.91 MB |
| [`06_chuyen_de_song_ngu/`](06_chuyen_de_song_ngu) | Bộ 200 chuyên đề Markdown chuẩn hóa song ngữ Anh–Việt | 100 | 100 | **200** | 1.85 MB |
| **Tổng cộng** | **Toàn bộ kho tài liệu gốc** | **379** | **168** | **547** | **452.82 MB** |

---

## 2. GHI NGUỒN CHÍNH THỐNG (PROVENANCE & SOURCES)

Mọi tài liệu trong kho đều được tổng hợp từ các nhà xuất bản học thuật, tổ chức mã nguồn mở và trường đại học uy tín, có giấy phép mở phục vụ giáo dục và nghiên cứu:

### A. Tài liệu Chuẩn & Đặc tả Ngôn ngữ Quốc tế (Official Documentation)
| Nguồn / Tổ chức | Tác giả / Đơn vị | Tài liệu tiêu biểu trong kho | Địa chỉ nguồn |
| :--- | :--- | :--- | :--- |
| **Python Software Foundation (PSF)** | Guido van Rossum & Python Core Developers | Python 3.7–3.12 Official Tutorial, Library Reference (2,387 trang), Language Reference, C-API, Extending & Embedding, FAQ, PEP 8, HOWTOs | [docs.python.org](https://docs.python.org/) |
| **NumPy Developers** | NumPy Documentation Team | *NumPy Official User Guide* (721 trang), *NumPy Official Reference Manual* (2,101 trang) | [numpy.org/doc](https://numpy.org/doc/) |
| **Matplotlib / NumFOCUS** | Matplotlib Development Team | *Matplotlib Official Reference Guide* (1,947 trang) | [matplotlib.org](https://matplotlib.org/) |
| **EuroScipy / Inria France** | EuroScipy Scientific Consortium | *Scipy Lecture Notes: Scientific Python Ecosystem* (674 trang) | [scipy-lectures.org](https://scipy-lectures.org/) |

### B. Sách Chuyên khảo & Giáo trình Đại học Quốc tế (Open Textbooks & OCW)
| Nguồn / Trường Đại học | Tác giả | Tài liệu tiêu biểu trong kho | Địa chỉ nguồn |
| :--- | :--- | :--- | :--- |
| **Green Tea Press / O'Reilly Media** | Prof. Allen B. Downey | *Think Python 2e*, *Think Stats 2e*, *Think Complexity 2e*, *Think DSP*, *Think Bayes*, *Think OS* | [greenteapress.com](https://greenteapress.com/) |
| **Massachusetts Institute of Technology (MIT)** | Eric Lehman, F. Thomson Leighton, Albert R. Meyer; MIT EECS | *Mathematics for Computer Science* (920 trang), Bộ bài giảng *MIT 6.0001* & *MIT 6.0002* | [ocw.mit.edu](https://ocw.mit.edu/) |
| **University of Michigan** | Dr. Charles R. Severance | *Python for Everybody: Exploring Data Using Python 3* (247 trang) | [py4e.com](https://www.py4e.com/) |
| **Cornell University** | Cornell CS Faculty | Bộ bài giảng *CS 1110: Introduction to Computing Using Python* | [cs.cornell.edu](https://www.cs.cornell.edu/) |
| **University of Oxford** | Prof. Kevin Sheppard | *Introduction to Python for Econometrics, Statistics and Data Analysis* | [kevinsheppard.com](https://www.kevinsheppard.com/teaching/python/notes/) |
| **Cambridge / UBC** | David Poole & Alan Mackworth | *AIPython: Code for Understanding AI* | [artint.info](https://artint.info/AIPython/) |
| **GoalKicker / Stack Overflow** | Stack Overflow Documentation Community | *Python Notes for Professionals* (856 trang) | [goalkicker.com](https://goalkicker.com/PythonBook/) |
| **DigitalOcean** | Lisa Tagliaferri | *How to Code in Python 3* | [digitalocean.com](https://www.digitalocean.com/community/books/digitalocean-ebook-how-to-code-in-python) |
| **Computer Vision & AI Open Books** | Jan Erik Solem; ArXiv | *Programming Computer Vision with Python*; *Modeling Creativity* | [programmingcomputervision.com](http://programmingcomputervision.com/) |
| **Wikimedia Foundation & FSF** | Wikimedia Contributors; Josh Cogliati | *Wikibooks: Python Programming* (199 trang), *Non-Programmer's Tutorial for Python 3* (126 trang) | [en.wikibooks.org](https://en.wikibooks.org/) |

### C. Giáo trình Đại học & Tài liệu Việt Nam
| Đơn vị / Tác giả | Tài liệu tiêu biểu trong kho | Phạm vi nội dung |
| :--- | :--- | :--- |
| **Đại học Cần Thơ (CTU)** – PGS.TS. Đỗ Thanh Nghị | *Giáo trình Lập trình Python 3* (`VI_PY_03`) | Cú pháp nền tảng, cấu trúc dữ liệu, hướng đối tượng, ứng dụng |
| **Đại học Quốc gia TP.HCM (ĐHQG-HCM)** – TS. Lê Trọng Nhân | *Giáo trình Kỹ thuật Lập trình Python Căn bản* (`VI_PY_04`) | Nhập môn kỹ thuật lập trình đại học |
| **Đại học Xây dựng** – ThS. Nguyễn Đình Quý | *Giáo trình Lập trình Python Dành cho Kỹ thuật* (`VI_PY_02`) | Lập trình Python ứng dụng kỹ thuật & tính toán |
| **Ngô Hoàng Dũng, Lê Hoàng Ân** | *Giáo trình Python từ Cơ bản đến Machine Learning* (`VI_PY_05`) | Nền tảng Python đến ứng dụng Học máy |
| **Võ Duy Tuấn** | *Python Rất Là Cơ Bản* (`VI_PY_Python_Rat_La_Co_Ban`) | Nhập môn Python tiếng Việt |
| **Bộ môn CNTT & Cộng đồng Tin học Việt Nam** | Các chuyên đề OOP, File/JSON, SQLite, Tkinter, Big-O, Bộ đề thi & bài tập thực hành (`04_huong_dan_guides/vi/`, `05_bai_tap_contests/vi/`) | Thực hành giải thuật, cấu trúc dữ liệu & bài tập phòng lab |

---

## 3. GHI CHÚ VẬN HÀNH PIPELINE

- **Tài liệu đã parse & nạp ChromaDB:** Các lô tài liệu cốt lõi và chuyên đề song ngữ đã được bóc tách và nạp vào Vector Database tại [`data/09_chromadb/`](../09_chromadb) (đạt **68,945 chunks**).
- **Tài liệu chưa parse:** Toàn bộ các đầu sách bổ sung chưa qua bước parse (đã lọc trùng MD5) được gom sẵn tại [`data/02_pending_parse/`](../02_pending_parse) (16 cuốn sách PDF mới).
- **Mục lục tra cứu chi tiết:** [DANH_MUC_307_TAI_LIEU_CHINH_THONG.md](DANH_MUC_307_TAI_LIEU_CHINH_THONG.md) và [catalog_307_authentic_documents.json](catalog_307_authentic_documents.json).
