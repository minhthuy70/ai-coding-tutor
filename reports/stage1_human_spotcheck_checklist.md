# BẢNG KIỂM TRA ĐỐI CHIẾU THỦ CÔNG PHÂN TẦNG (STAGE 1 HUMAN SPOT-CHECK)

> Hướng dẫn: Chọn PDF gốc tương ứng trong `data/01_original_documents/`, đối chiếu trực quan với Markdown sạch trong `data/06_rag_dataset/cleaned/` hoặc file ảnh trong `data/03_parser_outputs/mineru/` để đo tỷ lệ lỗi bố cục 2 cột / bảng / OCR mà script tự động không nhận ra.

## A. Mẫu 20 tài liệu Markdown phân tầng (6 `VI_*`, 6 `EN_*`, 3 `COMMON/PY_*` + tài liệu gắn cờ)
| STT | Tên tệp Markdown | Máy chấm | Lỗi/Cảnh báo máy | Đọc PDF gốc vs MD sạch (Đạt / Lỗi cột / Mất bảng / Lỗi Toán) | Ghi chú |
| :---: | :--- | :---: | :--- | :---: | :--- |
| 1 | `COMMON_01_MIT_Mathematics_for_CS_and_DSA.md` | FAIL | malformed_tables=1, running_headers=9 | [ ] Đạt  [ ] Lỗi | |
| 2 | `EN_PDF_002_Oxford_Python_for_Econometrics_Statistics_Kevin_Sheppard.md` | FAIL | huge_code_blocks=1, prose_wrapped_as_code=124, running_headers=2 | [ ] Đạt  [ ] Lỗi | |
| 3 | `EN_PDF_006_Programming_Computer_Vision_with_Python_Jan_Erik_Solem.md` | PASS | malformed_tables=3 | [ ] Đạt  [ ] Lỗi | |
| 4 | `EN_PDF_068_Python_3.11_c-api.md` | PASS | malformed_tables=1, prose_wrapped_as_code=6, glued_ocr=3, running_headers=8 | [ ] Đạt  [ ] Lỗi | |
| 5 | `EN_PDF_069_Python_3.11_extending.md` | PASS | prose_wrapped_as_code=3, glued_ocr=1, running_headers=2 | [ ] Đạt  [ ] Lỗi | |
| 6 | `VI_PY_06_Python_Lap_Trinh_Huong_Doi_Tuong_OOP.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |
| 7 | `VI_PY_027_Huong_Doi_Tuong_Class_Object_Ke_Thua_CTU.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |
| 8 | `VI_PY_019_Ung_Dung_Tu_Dien_Dem_Tan_Suat_Tu.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |
| 9 | `VI_PDF_049_UTEHY_Giao_Trinh_Lap_Trinh_Python_Co_Ban.md` | PASS | malformed_tables=6 | [ ] Đạt  [ ] Lỗi | |
| 10 | `VI_PDF_011_KGC_May_Hoc_Nang_Cao_Python_Jupyter_Kaggle_Trinh_Tan_Dat.md` | PASS | malformed_tables=2 | [ ] Đạt  [ ] Lỗi | |
| 11 | `VI_PY_09_Python_Lap_Trinh_Giao_Dien_GUI_Tkinter.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |
| 12 | `EN_PDF_061_Cornell_CS1110_Lec20_Polymorphism,_Method_Overriding_and.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |
| 13 | `EN_PDF_138_Python_3.9_howto-urllib2.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |
| 14 | `EN_PDF_195_Python_3.7_whatsnew.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |
| 15 | `EN_PDF_023_MIT_6002_Lec04_Lec4_Stochastic_Programs_Probability_and_Comb.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |
| 16 | `EN_PDF_037_Cornell_CS1110_Lec12_Nested_Lists_and_Multi-dimensional_Data.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |
| 17 | `EN_PDF_145_Python_3.8_c-api.md` | PASS | prose_wrapped_as_code=1, glued_ocr=2, running_headers=4 | [ ] Đạt  [ ] Lỗi | |
| 18 | `PY_06_Official_Collections_and_Data_Structures.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |
| 19 | `PY_08_Official_Data_Model_and_Magic_Methods.md` | PASS | prose_wrapped_as_code=2 | [ ] Đạt  [ ] Lỗi | |
| 20 | `COMMON_03_Microsoft_Security_Engineering.md` | PASS | - | [ ] Đạt  [ ] Lỗi | |

## B. Mẫu 20 ảnh đa phương thức (10 có caption + 10 rỗng caption)
| STT | Image ID | Nguồn | Caption hiện tại | Kiểm tra ảnh thực tế (Sơ đồ hữu ích / Ảnh bìa-logo rác / Cần VLM Caption) |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `VI_PDF_050_KGC_Ung_Dung_Hoc_May_Giao_Dich_Chung_Khoan_Python__img_page_3_chart_12` | `VI_PDF_050_KGC_Ung_Dung_Hoc_May_Giao_Dich_Chung_Khoan_Python` | Hình 2. Biểu đồ các khoản đầu tư tối ưu cho chiến lược giao  | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 2 | `VI_PDF_054_28Tech_Tong_Hop_Slide_Bai_Giang_Python__img_page_30_image_6` | `VI_PDF_054_28Tech_Tong_Hop_Slide_Bai_Giang_Python` | ## SUM COLUMNS BY DEFAULT | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 3 | `EN_PDF_033_MIT_6002_Lec14_Lec14_Classification_and_Statistical_Sins__img_page_15_chart_1` | `EN_PDF_033_MIT_6002_Lec14_Lec14_Classification_and_Statistical_Sins` | ## Telling the Truth with Pictures | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 4 | `EN_PDF_036_Cornell_CS1110_Lec11_Lists_Slicing_and_Sequence_Operations__img_page_19_chart_3` | `EN_PDF_036_Cornell_CS1110_Lec11_Lists_Slicing_and_Sequence_Operations` | ' White, Walker' | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 5 | `EN_PDF_003_How_to_Think_Like_a_Computer_Scientist_Learning_with_Python_3__img_page_65_image_3` | `EN_PDF_003_How_to_Think_Like_a_Computer_Scientist_Learning_with_Python_3` | 13. Create a turtle, and assign it to a variable. When you a | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 6 | `VI_PDF_005_KGC_UIT_Python_May_Hoc_Bai04_Mang_NumPy__img_page_13_image_3` | `VI_PDF_005_KGC_UIT_Python_May_Hoc_Bai04_Mang_NumPy` | cleanlab Star 6,115 | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 7 | `EN_PDF_033_MIT_6002_Lec14_Lec14_Classification_and_Statistical_Sins__img_page_17_image_1` | `EN_PDF_033_MIT_6002_Lec14_Lec14_Classification_and_Statistical_Sins` | ## Moral: Ask whether the things being compared are actually | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 8 | `EN_PDF_003_How_to_Think_Like_a_Computer_Scientist_Learning_with_Python_3__img_page_365_image_5` | `EN_PDF_003_How_to_Think_Like_a_Computer_Scientist_Learning_with_Python_3` | Notice that we have simplified the diagram by leaving out th | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 9 | `VI_PDF_027_28Tech_Ly_Thuyet_Xu_Ly_Chuoi_Ky_Tu_String__img_page_6_image_11` | `VI_PDF_027_28Tech_Ly_Thuyet_Xu_Ly_Chuoi_Ky_Tu_String` | ## 7. Hàm split() và join(): | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 10 | `VI_PDF_019_28Tech_Ly_Thuyet_Vong_Lap_For_While_Break_Continue__img_page_1_image_4` | `VI_PDF_019_28Tech_Ly_Thuyet_Vong_Lap_For_While_Break_Continue` | Trong ngôn ngữ lập trình Python có chút khác so với các ngôn | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 11 | `EN_PDF_028_MIT_6002_Lec09_Lec9_Understanding_Experimental_Data_and_Curv__img_page_4_image_12` | `EN_PDF_028_MIT_6002_Lec09_Lec9_Understanding_Experimental_Data_and_Curv` | *(rỗng)* | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 12 | `VI_PDF_002_KGC_UIT_Python_May_Hoc_Bai01_Mo_Dau_Nguyen_Vinh_Tiep__img_page_7_image_14` | `VI_PDF_002_KGC_UIT_Python_May_Hoc_Bai01_Mo_Dau_Nguyen_Vinh_Tiep` | *(rỗng)* | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 13 | `EN_PDF_041_Cornell_CS1110_Lec16_Advanced_Recursion_and_Call_Frame_Tracin__img_page_36_image_6` | `EN_PDF_041_Cornell_CS1110_Lec16_Advanced_Recursion_and_Call_Frame_Tracin` | *(rỗng)* | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 14 | `EN_PDF_003_How_to_Think_Like_a_Computer_Scientist_Learning_with_Python_3__img_page_340_image_12` | `EN_PDF_003_How_to_Think_Like_a_Computer_Scientist_Learning_with_Python_3` | *(rỗng)* | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 15 | `VI_PDF_002_KGC_UIT_Python_May_Hoc_Bai01_Mo_Dau_Nguyen_Vinh_Tiep__img_page_7_image_3` | `VI_PDF_002_KGC_UIT_Python_May_Hoc_Bai01_Mo_Dau_Nguyen_Vinh_Tiep` | *(rỗng)* | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 16 | `EN_PDF_035_Cornell_CS1110_Lec10_Iteration_with_For-Loops_and_Range__img_page_9_image_7` | `EN_PDF_035_Cornell_CS1110_Lec10_Iteration_with_For-Loops_and_Range` | *(rỗng)* | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 17 | `EN_PDF_006_Programming_Computer_Vision_with_Python_Jan_Erik_Solem__img_page_33_image_4` | `EN_PDF_006_Programming_Computer_Vision_with_Python_Jan_Erik_Solem` | *(rỗng)* | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 18 | `COMMON_01_MIT_Mathematics_for_CS_and_DSA__img_page_500_image_15` | `COMMON_01_MIT_Mathematics_for_CS_and_DSA` | *(rỗng)* | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 19 | `EN_PDF_006_Programming_Computer_Vision_with_Python_Jan_Erik_Solem__img_page_79_image_0` | `EN_PDF_006_Programming_Computer_Vision_with_Python_Jan_Erik_Solem` | *(rỗng)* | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |
| 20 | `EN_PDF_006_Programming_Computer_Vision_with_Python_Jan_Erik_Solem__img_page_35_image_12` | `EN_PDF_006_Programming_Computer_Vision_with_Python_Jan_Erik_Solem` | *(rỗng)* | [ ] Hữu ích  [ ] Rác  [ ] Cần VLM |