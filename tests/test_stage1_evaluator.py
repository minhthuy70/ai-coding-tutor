# -*- coding: utf-8 -*-
"""
Meta-Evaluation Tests for Stage 1 Evaluator (Synthetic Fault Injection & Precision)
===================================================================================
Proves that scripts/preprocessing/evaluate_stage1.py is reliable:
  1. Recall / Sensitivity (Synthetic Fault Injection): Catches 100% of planted defects,
     including blind spots missed by naive parity scripts (odd $$, mojibake, TCVN3,
     missing Vietnamese diacritics, broken LaTeX \\left/\\right & \\begin/\\end,
     table column mismatches, duplicates, missing/corrupt images).
  2. Precision (False-Positive Resistance): Clean real-world edge cases ($PATH in bash,
     HTML tags inside fenced code blocks, \\left./\\right. delimiters, escaped \\$100)
     must pass cleanly.
"""

import sys
import unicodedata
import numpy as np
import pytest
from pathlib import Path
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.preprocessing.evaluate_stage1 import (
    audit_deduplication,
    audit_pdf_source_fidelity,
    compute_dqi_score,
    compute_spotcheck_agreement,
    evaluate_image_resources,
    evaluate_markdown_document,
    wilson_ci,
)


class TestSyntheticFaultInjection:
    """Negative controls: evaluator MUST catch every injected data defect."""

    def test_catches_odd_double_dollar_blind_spot(self):
        # Naive re.sub(r'\$\$[\s\S]*?\$\$', '', text) leaves the last $$ which splits into 2 '$' (even!)
        bad_md = "# Chapter 1\n\n$$a^2 + b^2 = c^2$$\n\nDangling delimiter below:\n\n$$\n"
        res = evaluate_markdown_document(bad_md, "VI_test.md")
        assert res["hard_pass"] is False
        assert res["latex"]["odd_double_dollar"] is True

    def test_catches_unbalanced_left_right_and_begin_end(self):
        bad_md = (
            "# Math\n\n"
            "$$\\left( x + y \\right.$$\n"
            "$$\\left( a + b )$$\n"
            "$$\\begin{aligned} x &= 1 \\end{cases}$$\n"
        )
        res = evaluate_markdown_document(bad_md, "COMMON_math.md")
        assert res["hard_pass"] is False
        assert res["latex"]["unbalanced_left_right"] is True
        assert res["latex"]["env_mismatch_count"] > 0

    def test_catches_empty_display_math(self):
        bad_md = "# Section\n\n$$\n   \n$$\n"
        res = evaluate_markdown_document(bad_md, "EN_math.md")
        assert res["hard_pass"] is False
        assert res["latex"]["empty_display_count"] == 1

    def test_catches_mojibake_and_replacement_char(self):
        bad_md = "# GiÃ¡o trÃ¬nh\n\nTÃ i liá»‡u nÃ y bá»‹ lá»—i mÃ£ hÃ³a \ufffd.\n"
        res = evaluate_markdown_document(bad_md, "VI_broken.md")
        assert res["hard_pass"] is False
        assert res["vietnamese_encoding"]["replacement_chars"] == 1
        assert res["vietnamese_encoding"]["mojibake_hits"] > 0

    def test_catches_tcvn3_artifacts_under_valid_nfc(self):
        # Valid NFC string containing TCVN3 legacy artifacts
        bad_md = "# Ch­¬ng 1\n\nGi¶i thuËt t×m kiÕm nhÞ ph©n µ ¶ trong cÊu tróc d÷ liÖu.\n"
        assert unicodedata.is_normalized("NFC", bad_md)
        res = evaluate_markdown_document(bad_md, "VI_tcvn3.md")
        assert res["hard_pass"] is False
        assert res["vietnamese_encoding"]["tcvn3_hits"] > 0

    def test_catches_vietnamese_diacritic_loss(self):
        bad_md = (
            "# Bai giang Python\n\n"
            + ("Lap trinh huong doi tuong va cau truc du lieu giai thuat trong ngon ngu Python " * 6)
        )
        res = evaluate_markdown_document(bad_md, "VI_no_accent.md")
        assert res["vietnamese_encoding"]["low_diacritic_flag"] is True
        assert any(w.startswith("low_vi_diacritic=") for w in res["warnings"])

    def test_catches_non_nfc_and_hidden_chars(self):
        nfd_text = unicodedata.normalize("NFD", "Tiếng Việt có dấu\u200b và ký tự ẩn.\n")
        res = evaluate_markdown_document(nfd_text, "VI_nfd.md")
        assert res["hard_pass"] is False
        assert res["is_nfc"] is False
        assert res["zw_chars"] == 1

    def test_catches_malformed_table_and_unclosed_code_fence(self):
        bad_md = (
            "# Data\n\n"
            "| Col A | Col B | Col C |\n"
            "| --- | --- | --- |\n"
            "| 1 | 2 |\n\n"
            "```python\n"
            "def foo():\n"
            "    return 1\n"
        )
        res = evaluate_markdown_document(bad_md, "PY_bad.md")
        assert res["hard_pass"] is False
        assert res["unclosed_fences"] == 1
        assert res["tables"]["malformed_tables"] == 1

    def test_catches_exact_and_near_duplicate_documents(self):
        base = " ".join(f"token_{i} algorithm recursion stack queue" for i in range(60))
        exact_copy = base
        near_copy = base.replace("token_59 algorithm recursion stack queue", "token_99 different tail")
        distinct = " ".join(f"completely unrelated topic {i}" for i in range(60))

        dedup = audit_deduplication(
            [
                ("doc1.md", base),
                ("doc1_copy.md", exact_copy),
                ("doc1_near.md", near_copy),
                ("doc2.md", distinct),
            ],
            jaccard_threshold=0.85,
        )
        assert dedup["passed"] is False
        assert len(dedup["exact_duplicate_groups"]) == 1
        assert len(dedup["near_duplicate_pairs"]) >= 1

    def test_catches_missing_corrupt_and_url_mismatch_images(self, tmp_path: Path):
        valid_rel = "data/03_parser_outputs/mineru/book1/images/ok.png"
        zero_rel = "data/03_parser_outputs/mineru/book1/images/zero.png"
        corrupt_rel = "data/03_parser_outputs/mineru/book1/images/bad.png"
        missing_rel = "data/03_parser_outputs/mineru/book1/images/missing.png"

        for rel in (valid_rel, zero_rel, corrupt_rel):
            (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)

        Image.new("RGB", (400, 250), color="white").save(tmp_path / valid_rel)
        (tmp_path / zero_rel).write_bytes(b"")
        (tmp_path / corrupt_rel).write_bytes(b"not-a-real-image")

        items = [
            {
                "id": "img_ok_empty_cap",
                "text": "Short",
                "metadata": {
                    "image_path": valid_rel,
                    "relative_url": "/static/mineru/book1/images/ok.png",
                    "caption": "",
                    "width": 100,  # intentional dimension mismatch vs 400x250
                    "height": 100,
                },
            },
            {
                "id": "img_zero",
                "text": "Valid length description " * 6,
                "metadata": {
                    "image_path": zero_rel,
                    "relative_url": "/static/wrong_prefix/zero.png",
                    "caption": "Zero byte",
                    "width": 10,
                    "height": 10,
                },
            },
            {
                "id": "img_corrupt",
                "text": "Valid length description " * 6,
                "metadata": {
                    "image_path": corrupt_rel,
                    "relative_url": "/static/mineru/book1/images/bad.png",
                    "caption": "Corrupt",
                    "width": 10,
                    "height": 10,
                },
            },
            {
                "id": "img_missing",
                "text": "Valid length description " * 6,
                "metadata": {
                    "image_path": missing_rel,
                    "relative_url": "/static/mineru/book1/images/missing.png",
                    "caption": "Missing",
                    "width": 10,
                    "height": 10,
                },
            },
        ]

        res = evaluate_image_resources(items, root_dir=tmp_path)
        assert res["integrity_passed"] is False
        assert res["missing_files_count"] == 1
        assert res["corrupt_files_count"] == 2
        assert res["url_mismatches_count"] == 1
        assert res["dimension_mismatches_count"] == 1
        assert res["empty_caption_count"] == 1
        assert res["empty_caption_large_diagrams_count"] == 1
        assert res["short_text_under_100_count"] == 1

    def test_catches_prose_wrapped_as_code(self):
        bad_md = (
            "# Spec\n\n"
            "```python\n"
            "The name used to uniquely identify the module in the import system.\n"
            "For a directly executed module, this will be set to main.\n"
            "This attribute must be set to the fully qualified name of the module.\n"
            "```\n"
        )
        res = evaluate_markdown_document(bad_md, "EN_PY_broken.md")
        assert res["prose_wrapped_as_code_count"] == 1
        assert any(w.startswith("prose_wrapped_as_code=") for w in res["warnings"])

    def test_catches_glued_ocr_and_mislabeled_vi_prefix(self):
        bad_md = (
            "# Introduction\n\n"
            + ("This chapter explains the fundamentals of object oriented design and algorithmic thinking in detail. " * 4)
            + "\nHere is a broken glued word: thisisalonggluedocrwordwithoutspaces.\n"
        )
        res = evaluate_markdown_document(bad_md, "VI_PDF_english_book.md")
        assert res["vietnamese_encoding"]["mislabeled_vi_prefix"] is True
        assert res["vietnamese_encoding"]["glued_ocr_words_count"] >= 1
        assert "mislabeled_vi_prefix" in res["warnings"]

    def test_clusters_duplicate_python_versions_correctly(self):
        body = " ".join(f"python standard library module example token_{i}" for i in range(60))
        dedup = audit_deduplication(
            [
                ("EN_PDF_101_Python_3.10_howto.md", body),
                ("EN_PDF_073_Python_3.11_howto.md", body),
                ("EN_PDF_126_Python_3.9_howto.md", body + " minor tail"),
            ],
            jaccard_threshold=0.85,
        )
        assert len(dedup["duplicate_clusters"]) == 1
        cluster = dedup["duplicate_clusters"][0]
        assert cluster["size"] == 3
        assert cluster["recommended_keep"] == "EN_PDF_073_Python_3.11_howto.md"
        assert len(cluster["recommended_prune"]) == 2

    def test_image_dhash_and_entropy_separate_logos_from_diagrams(self, tmp_path: Path):
        img_dir = tmp_path / "data/03_parser_outputs/mineru/b1/images"
        img_dir.mkdir(parents=True, exist_ok=True)
        items = []

        # 3 identical solid low-entropy banner/logo images
        for k in range(3):
            p = img_dir / f"logo_{k}.png"
            Image.new("RGB", (400, 300), color=(240, 240, 240)).save(p)
            items.append({
                "id": f"logo_{k}",
                "text": "Header " * 20,
                "metadata": {
                    "image_path": f"data/03_parser_outputs/mineru/b1/images/logo_{k}.png",
                    "relative_url": f"/static/mineru/b1/images/logo_{k}.png",
                    "caption": "",
                    "width": 400,
                    "height": 300,
                },
            })

        # 1 rich noisy diagram missing caption
        rng = np.random.default_rng(7)
        arr = rng.integers(0, 255, size=(300, 400, 3), dtype=np.uint8)
        diag_p = img_dir / "diagram.png"
        Image.fromarray(arr).save(diag_p)
        items.append({
            "id": "real_diagram",
            "text": "Binary Search Tree traversal diagram " * 5,
            "metadata": {
                "image_path": "data/03_parser_outputs/mineru/b1/images/diagram.png",
                "relative_url": "/static/mineru/b1/images/diagram.png",
                "caption": "",
                "width": 400,
                "height": 300,
            },
        })

        res = evaluate_image_resources(items, root_dir=tmp_path)
        assert res["repeated_perceptual_logo_count"] == 3
        assert res["low_entropy_blank_count"] == 3
        assert res["empty_caption_true_diagram_vlm_targets"] == 1
        assert res["empty_caption_low_value_or_repeated"] == 3


class TestFalsePositiveResistance:
    """Precision controls: valid technical constructs must NOT trigger false alarms."""

    def test_clean_vietnamese_code_math_and_tables_pass(self):
        clean_md = (
            "# Chương 1: Độ phức tạp thuật toán\n\n"
            "Trong ngôn ngữ Python, ta dùng vòng lặp và câu lệnh điều kiện chuẩn xác, "
            "giá sản phẩm là \\$100 hoặc xem biến môi trường `$PATH` trong Shell.\n\n"
            "Công thức hệ số phân nhánh:\n\n"
            "$$T(n) = \\left\\{ \\begin{aligned} &O(1), && n \\le 1 \\\\ &2T(n/2) + n, && n > 1 \\end{aligned} \\right.$$\n\n"
            "Và độ phức tạp $O(n \\log n)$ là tối ưu.\n\n"
            "```bash\n"
            "export PATH=$HOME/.local/bin:$PATH\n"
            "echo $$ # current shell PID\n"
            "```\n\n"
            "```html\n"
            "<div class=\"card\"><span>Minh họa HTML hợp lệ trong code block</span></div>\n"
            "```\n\n"
            "| Thuật toán | Trung bình | Xấu nhất |\n"
            "| :--- | :---: | :---: |\n"
            "| QuickSort | $O(n \\log n)$ | $O(n^2)$ |\n"
            "| MergeSort | $O(n \\log n)$ | $O(n \\log n)$ |\n"
        )
        res = evaluate_markdown_document(clean_md, "VI_clean_sample.md")
        assert res["hard_pass"] is True
        assert res["html_artifacts"] == 0
        assert res["latex"]["passed"] is True
        assert res["tables"]["table_count"] == 1
        assert res["tables"]["malformed_tables"] == 0
        assert res["vietnamese_encoding"]["passed"] is True

    def test_adjacent_display_math_and_european_names_do_not_false_positive(self):
        en_md = (
            "# Kurt Gödel and Erwin Schrödinger\n\n"
            "Execution latency is 10 µs on Microsoft® Windows.\n\n"
            "$$a = 1$$\n\n"
            "$$b = 2$$\n"
        )
        res = evaluate_markdown_document(en_md, "EN_theory.md")
        assert res["hard_pass"] is True
        assert res["latex"]["empty_display_count"] == 0
        assert res["vietnamese_encoding"]["tcvn3_hits"] == 0

    def test_valid_code_and_camelcase_identifiers_do_not_false_positive(self):
        clean_md = (
            "# Valid Python & Identifiers\n\n"
            "Trong dự án có `myVeryLongCamelCaseVariableNameHere` và liên kết "
            "[Python Docs](https://docs.python.org/3/library/veryverylongidentifierpathhere.html).\n\n"
            "```python\n"
            "def binary_search(arr, target):\n"
            "    left, right = 0, len(arr) - 1\n"
            "    return -1\n"
            "```\n"
        )
        res = evaluate_markdown_document(clean_md, "VI_clean_code.md")
        assert res["hard_pass"] is True
        assert res["prose_wrapped_as_code_count"] == 0
        assert res["vietnamese_encoding"]["glued_ocr_words_count"] == 0


class TestCorpusScaleMutation:
    """Corpus-scale fuzz/mutation verification on real clean documents from disk."""

    def test_real_corpus_mutation_detection_rate_100_percent(self):
        cleaned_dir = BASE_DIR / "data" / "06_rag_dataset" / "cleaned"
        if not cleaned_dir.exists():
            pytest.skip("Cleaned corpus directory not available")

        clean_samples = []
        for f in sorted(cleaned_dir.glob("*.md"))[:40]:
            txt = f.read_text(encoding="utf-8")
            if 1000 <= len(txt) <= 40000:
                r = evaluate_markdown_document(txt, f.name)
                if r["hard_pass"] and not r["warnings"]:
                    clean_samples.append((f.name, txt))
            if len(clean_samples) >= 10:
                break

        assert len(clean_samples) >= 5, "Expected clean real corpus files for mutation check"

        mutators = [
            lambda name, t: (name, t + "\n\n$$\n", lambda r: not r["hard_pass"] and r["latex"]["odd_double_dollar"]),
            lambda name, t: (name, unicodedata.normalize("NFD", "Tiếng Việt\n") + t, lambda r: not r["hard_pass"] and not r["is_nfc"]),
            lambda name, t: (name, t + "\n\nBroken char \ufffd here.\n", lambda r: not r["hard_pass"] and r["vietnamese_encoding"]["replacement_chars"] >= 1),
            lambda name, t: (
                name,
                t + "\n\n```python\nThis paragraph is pure prose inside a fence.\nIt should never be classified as real source code.\n```\n",
                lambda r: r["prose_wrapped_as_code_count"] >= 1,
            ),
            lambda name, t: (name, t + "\n\nBroken ocr word: thisisalonggluedocrwordwithoutspaces.\n", lambda r: r["vietnamese_encoding"]["glued_ocr_words_count"] >= 1),
        ]

        for idx, (fname, raw_txt) in enumerate(clean_samples):
            mut_name, mutated_txt, check_fn = mutators[idx % len(mutators)](fname, raw_txt)
            mut_res = evaluate_markdown_document(mutated_txt, mut_name)
            assert check_fn(mut_res), f"Mutation #{idx} missed on {fname}"


class TestResearchGradeExtensions:
    """Tests for LaTeX AST parser, PyMuPDF PDF-to-MD fidelity, Statistical Agreement, Wilson CI & DQI monotonicity."""

    def test_latex_ast_catches_brace_arity_and_dangling_while_allowing_valid_sets(self):
        bad_brace = "$$\\frac{a+b}{c$$\n"
        res_brace = evaluate_markdown_document(bad_brace, "EN_math.md")
        assert res_brace["hard_pass"] is False
        assert res_brace["latex"]["brace_error_formulas"] == 1

        bad_arity = "Inline broken $$\\frac{x}$$ and dangling $x^$ here.\n"
        res_arity = evaluate_markdown_document(bad_arity, "EN_math2.md")
        assert res_arity["hard_pass"] is False
        assert res_arity["latex"]["arity_error_formulas"] == 1
        assert res_arity["latex"]["dangling_script_formulas"] == 1

        valid_math = "Sets $\\{1, 2, 3\\}$, shorthand $\\frac12$ and $$\\left\\{ \\frac{a+b}{c} \\right\\}$$.\n"
        res_valid = evaluate_markdown_document(valid_math, "EN_math_ok.md")
        assert res_valid["hard_pass"] is True
        assert res_valid["latex"]["brace_error_formulas"] == 0
        assert res_valid["latex"]["arity_error_formulas"] == 0
        assert res_valid["latex"]["dangling_script_formulas"] == 0

    def test_pymupdf_detects_silent_pdf_truncation(self, tmp_path: Path):
        import pymupdf

        pdf_dir = tmp_path / "pdfs"
        md_dir = tmp_path / "mds"
        pdf_dir.mkdir()
        md_dir.mkdir()

        # Create real 3-page PDF (~450 words wrapped inside page box)
        doc = pymupdf.open()
        para = " ".join(f"algorithm recursion pointer matrix vector word_{i}" for i in range(25))
        for _ in range(3):
            page = doc.new_page()
            page.insert_textbox(pymupdf.Rect(50, 50, 550, 780), para)
        doc.save(str(pdf_dir / "DOC_001.pdf"))
        doc.close()

        # Truncated Markdown only kept ~15 words (< 0.45 ratio)
        md_file = md_dir / "DOC_001.md"
        md_file.write_text("# Truncated Output\n\nalgorithm recursion pointer matrix.\n", encoding="utf-8")

        fid = audit_pdf_source_fidelity([md_file], pdf_root=pdf_dir)
        assert fid["available"] is True
        assert fid["matched_pdfs"] == 1
        assert fid["truncated_docs_count"] == 1

    def test_statistical_agreement_wilson_ci_and_dqi_monotonic_sensitivity(self):
        # Statistical agreement check
        human = [True, True, True, False, False, False, True, False]
        machine = [True, True, False, False, False, False, True, True]
        agree = compute_spotcheck_agreement(human, machine)
        assert 0.0 <= agree["cohens_kappa"] <= 1.0
        assert agree["tp_defect"] == 3
        assert agree["fp_false_alarm"] == 1
        assert agree["fn_missed_defect"] == 1

        lo, hi = wilson_ci(494, 531)
        assert 0.90 < lo < (494 / 531) < hi < 0.96

        # Monotonicity: injecting 0% -> 25% -> 50% -> 100% defect rate strictly lowers DQI-S1
        dedup_clean = {"total_redundant_version_docs": 0}
        pdf_clean = {"available": True, "matched_pdfs": 100, "truncated_docs_count": 0, "bloated_docs_count": 0}
        img_clean = {"total_images": 100, "missing_files_count": 0, "corrupt_files_count": 0, "url_mismatches_count": 0, "empty_caption_low_value_or_repeated": 0}

        scores = []
        for bad_docs in (0, 25, 50, 100):
            s11_sim = {
                "total_documents": 100,
                "encoding_failures_count": bad_docs,
                "mislabeled_vi_prefix_count": 0,
                "latex_deep_failures_count": bad_docs,
                "unclosed_fence_docs_count": 0,
                "prose_wrapped_docs_count": bad_docs,
            }
            scores.append(compute_dqi_score(s11_sim, dedup_clean, pdf_clean, img_clean)["overall_dqi_s1"])

        assert scores[0] > scores[1] > scores[2] > scores[3]

    def test_stage1_blind_spot_closures(self, tmp_path: Path):
        # 1. Per-formula \left/\right mismatch even when global document left==right counts cancel out!
        cancelling_lr = "$$\\left( a + b$$ and $$c + d \\right)$$\n"
        r_lr = evaluate_markdown_document(cancelling_lr, "EN_lr.md")
        assert r_lr["hard_pass"] is False
        assert r_lr["latex"]["per_formula_lr_errors"] == 2

        # 2. Running header/footer boilerplate repeated >= 15 times
        repeated_hdr = "# Book\n\n" + "".join(
            f"Copyright 2024 University Lecture Notes All Rights Reserved\n\nUnique paragraph content {i}.\n\n"
            for i in range(16)
        )
        r_hdr = evaluate_markdown_document(repeated_hdr, "EN_hdr.md")
        assert r_hdr["repeated_boilerplate_count"] == 1
        assert any(w.startswith("running_headers=") for w in r_hdr["warnings"])

        # 3. Alphabet reference literal 'abcdefghijklmnopqrstuvwxyz' must NOT trigger glued_ocr false positive
        alpha_doc = "# String module\n\nThe constant contains abcdefghijklmnopqrstuvwxyz in Python.\n"
        r_alpha = evaluate_markdown_document(alpha_doc, "EN_str.md")
        assert r_alpha["vietnamese_encoding"]["glued_ocr_words_count"] == 0

        # 4. Cross-format moderate overlap (Jaccard ~0.78) caught by 21-band LSH
        shared = [f"chuong {i} cau truc du lieu giai thuat python" for i in range(60)]
        doc_a = " ".join(shared + [f"extra_pdf_{i}" for i in range(55)])
        doc_b = " ".join(shared + [f"extra_py_{i}" for i in range(55)])
        dedup = audit_deduplication([("VI_PDF_001.md", doc_a), ("VI_PY_03.md", doc_b)], jaccard_threshold=0.85)
        assert len(dedup["moderate_overlap_pairs"]) == 1

        # 5. Image heading-as-caption semantic noise classification
        img_dir = tmp_path / "data/03_parser_outputs/mineru/b2/images"
        img_dir.mkdir(parents=True, exist_ok=True)
        rng = np.random.default_rng(11)
        Image.fromarray(rng.integers(0, 255, size=(300, 400, 3), dtype=np.uint8)).save(img_dir / "fig.png")
        noisy_imgs = [
            {
                "id": "noisy_head",
                "text": "Context " * 20,
                "metadata": {
                    "image_path": "data/03_parser_outputs/mineru/b2/images/fig.png",
                    "relative_url": "/static/mineru/b2/images/fig.png",
                    "caption": "## 7. Hàm split() và join():",
                    "width": 400,
                    "height": 300,
                },
            }
        ]
        img_res = evaluate_image_resources(noisy_imgs, root_dir=tmp_path)
        assert img_res["heading_as_caption_count"] == 1
        assert img_res["noisy_caption_large_diagrams_count"] == 1
        assert img_res["authentic_figure_caption_count"] == 0
