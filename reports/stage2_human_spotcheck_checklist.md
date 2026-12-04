# BẢNG KIỂM TRA ĐỐI CHIẾU THỦ CÔNG PHÂN TẦNG GIAI ĐOẠN 2 (STAGE 2 SPOT-CHECK)

> Kiểm tra trực tiếp 20 chunks thuộc 4 vùng dễ lỗi nhất: siêu ngắn (`<50`), lỗi `ast.parse()`, cắt cụt hàm/lớp (`severed`), và vùng biên định tuyến (`0,40–0,60`).

| STT | Nhóm | Chunk ID | Tokens | Nguồn | Chi tiết máy gắn cờ | Đánh giá thủ công (Hợp lệ / Rác-Cắt cụt / Lệch routing) |
| :---: | :--- | :--- | :---: | :--- | :--- | :---: |
| 1 | `lt_50_tokens` | `COMMON_01_MIT_Mathematics_for_CS_and_DSA_c0001` | 43 | `COMMON_01_MIT_Mathematics_for_CS_and_DSA.md` | `short_snippet` | [ ] Đạt  [ ] Lỗi |
| 2 | `lt_50_tokens` | `COMMON_01_MIT_Mathematics_for_CS_and_DSA_c0299` | 44 | `COMMON_01_MIT_Mathematics_for_CS_and_DSA.md` | `short_snippet` | [ ] Đạt  [ ] Lỗi |
| 3 | `lt_50_tokens` | `COMMON_01_MIT_Mathematics_for_CS_and_DSA_c0332` | 43 | `COMMON_01_MIT_Mathematics_for_CS_and_DSA.md` | `short_snippet` | [ ] Đạt  [ ] Lỗi |
| 4 | `lt_50_tokens` | `COMMON_01_MIT_Mathematics_for_CS_and_DSA_c0365` | 44 | `COMMON_01_MIT_Mathematics_for_CS_and_DSA.md` | `short_snippet` | [ ] Đạt  [ ] Lỗi |
| 5 | `lt_50_tokens` | `COMMON_01_MIT_Mathematics_for_CS_and_DSA_c0378` | 43 | `COMMON_01_MIT_Mathematics_for_CS_and_DSA.md` | `heading_orphan` | [ ] Đạt  [ ] Lỗi |
| 6 | `python_ast_errors` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c1907` | 617 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `python_syntax_err=1` | [ ] Đạt  [ ] Lỗi |
| 7 | `python_ast_errors` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c1908` | 248 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `python_syntax_err=1` | [ ] Đạt  [ ] Lỗi |
| 8 | `python_ast_errors` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c1911` | 595 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `python_syntax_err=1` | [ ] Đạt  [ ] Lỗi |
| 9 | `python_ast_errors` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c1912` | 315 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `python_syntax_err=1` | [ ] Đạt  [ ] Lỗi |
| 10 | `python_ast_errors` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c1914` | 378 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `python_syntax_err=1` | [ ] Đạt  [ ] Lỗi |
| 11 | `severed_code` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c2181` | 366 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `severed_start=False,severed_end=True` | [ ] Đạt  [ ] Lỗi |
| 12 | `severed_code` | `EN_PDF_002_Oxford_Python_for_Econometrics_Statistics_Kevin_Sheppard_c2940` | 30 | `EN_PDF_002_Oxford_Python_for_Econometrics_Statistics_Kevin_Sheppard.md` | `severed_start=False,severed_end=True` | [ ] Đạt  [ ] Lỗi |
| 13 | `severed_code` | `EN_PDF_002_Oxford_Python_for_Econometrics_Statistics_Kevin_Sheppard_c2945` | 34 | `EN_PDF_002_Oxford_Python_for_Econometrics_Statistics_Kevin_Sheppard.md` | `severed_start=False,severed_end=True` | [ ] Đạt  [ ] Lỗi |
| 14 | `severed_code` | `EN_PDF_002_Oxford_Python_for_Econometrics_Statistics_Kevin_Sheppard_c2946` | 43 | `EN_PDF_002_Oxford_Python_for_Econometrics_Statistics_Kevin_Sheppard.md` | `severed_start=False,severed_end=True` | [ ] Đạt  [ ] Lỗi |
| 15 | `severed_code` | `EN_PDF_004_Cambridge_AIPython_Code_for_Understanding_AI_Poole_Mackworth_c3861` | 151 | `EN_PDF_004_Cambridge_AIPython_Code_for_Understanding_AI_Poole_Mackworth.md` | `severed_start=False,severed_end=True` | [ ] Đạt  [ ] Lỗi |
| 16 | `routing_boundary` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c1975` | 50 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `ratio=0.4062,ctype=code_example` | [ ] Đạt  [ ] Lỗi |
| 17 | `routing_boundary` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c2041` | 488 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `ratio=0.4678,ctype=code_example` | [ ] Đạt  [ ] Lỗi |
| 18 | `routing_boundary` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c2042` | 193 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `ratio=0.5214,ctype=code_example` | [ ] Đạt  [ ] Lỗi |
| 19 | `routing_boundary` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c2074` | 174 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `ratio=0.4772,ctype=code_example` | [ ] Đạt  [ ] Lỗi |
| 20 | `routing_boundary` | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri_c2086` | 620 | `EN_PDF_001_DigitalOcean_How_to_Code_in_Python_3_Lisa_Tagliaferri.md` | `ratio=0.4777,ctype=code_example` | [ ] Đạt  [ ] Lỗi |