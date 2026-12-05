# -*- coding: utf-8 -*-
"""
Meta-Evaluation Tests for Stage 2 Evaluator (Chunk, AST & Routing Audit)
========================================================================
Verifies that scripts/evaluation/evaluate_stage2.py is accurate and free of legacy blind spots:
  1. Synthetic Fault Injection (Recall):
     - Duplicate chunk IDs, missing metadata, empty text, >800 token violation
     - Severed function hidden behind '> [Ngữ cảnh: ...]' Context Header (fixes deep_audit_chunks.py bug)
     - Duplicate chunk bodies hidden behind differing '> [Ngữ cảnh: ...]' headers
     - Heading-only orphan chunks inflated to 40+ tokens by Context Header
     - Genuine Python SyntaxError vs valid Python AST vs Python REPL (>>>) vs C++/Shell/Prose-in-code
     - Version A vs Version B routing drift detection & Stage 1 leakage attribution
  2. False-Positive Resistance (Precision):
     - Clean Python REPL (>>>), valid AST Python functions, C++ snippets, and bash commands
       must NOT be miscounted as Python AST SyntaxError.
  3. Research-Grade Verification:
     - Monotonic DQI-S2 sensitivity under 0% -> 25% -> 50% -> 100% chunk corruption
     - Real-corpus chunk mutation test against sample slices of data/06_rag_dataset/chunks/all_chunks.json
"""

import json
import sys
from pathlib import Path

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.evaluation.evaluate_stage2 import (
    classify_code_block,
    classify_python_syntax_err_cause,
    compute_dqi_stage2,
    detect_non_code_structural_splits,
    detect_severed_code_in_body,
    evaluate_single_chunk,
    evaluate_stage2_corpus,
)


def _make_chunk(cid: str, text: str, **meta_overrides):
    meta = {
        "chunk_id": cid,
        "source": "PY_01.md",
        "source_file": "PY_01.md",
        "topic": "Functions",
        "section_title": "Functions",
        "section_path": "Functions",
        "content_type": "concept",
        "language": "python",
        "token_count": 30,
        "has_code": False,
    }
    meta.update(meta_overrides)
    return {
        "id": cid,
        "chunk_id": cid,
        "text": text,
        "source": meta["source"],
        "language": meta["language"],
        "topic": meta["topic"],
        "section_title": meta["section_title"],
        "has_code": meta["has_code"],
        "token_count": meta["token_count"],
        "metadata": meta,
    }


def _make_img(iid: str, valid: bool = True):
    return {
        "id": iid,
        "text": "Diagram description text",
        "metadata": {
            "image_path": "data/03_parser_outputs/mineru/b/images/a.png" if valid else "",
            "relative_url": "/static/mineru/b/images/a.png" if valid else "",
        },
    }


class TestStage2FaultInjection:
    def test_catches_severed_function_hidden_behind_context_header(self):
        # Context Header lines[0] masked severed_start in legacy deep_audit_chunks.py!
        sev_start_chunk = _make_chunk(
            "c_sev_s",
            "> [Ngữ cảnh: Chapter 4 > Algorithms]\n\n    return left + right\n",
            has_code=True,
        )
        sev_end_chunk = _make_chunk(
            "c_sev_e",
            "> [Ngữ cảnh: Chapter 4 > Algorithms]\n\n```python\ndef binary_search(arr, target):\n```",
            has_code=True,
        )
        res_s = evaluate_single_chunk(sev_start_chunk, compute_exact_tokens=True)
        res_e = evaluate_single_chunk(sev_end_chunk, compute_exact_tokens=True)
        assert res_s["severed_start"] is True
        assert res_e["severed_end"] is True

    def test_catches_duplicate_bodies_behind_context_headers_and_orphan_headings(self):
        c1 = _make_chunk(
            "c1",
            "> [Ngữ cảnh: Python 3.11 > Tutorial]\n\n## Lists\n\nLists are mutable sequences in Python.",
            token_count=20,
        )
        c2 = _make_chunk(
            "c2",
            "> [Ngữ cảnh: Python 3.10 > Tutorial]\n\n## Lists\n\nLists are mutable sequences in Python.",
            token_count=20,
        )
        orphan = _make_chunk(
            "c_orphan",
            "> [Ngữ cảnh: Chapter 5 > Subsections > Very Long Title Section Name]\n\n## Introduction to Trees",
            token_count=25,
        )
        report = evaluate_stage2_corpus([c1, c2, orphan], [_make_img("img1")])
        s21 = report["stage_2_1_schema_and_integrity"]
        s22 = report["stage_2_2_token_distribution"]
        assert s21["exact_full_duplicate_chunks"] == 0  # Context headers differed!
        assert s21["context_stripped_duplicate_body_chunks"] == 1  # Body hash caught it!
        assert s22["heading_only_orphan_chunks"] == 1

    def test_catches_schema_violations_and_token_overflow(self):
        bad_id_1 = _make_chunk("dup_id", "Hello world content", token_count=10)
        bad_id_2 = _make_chunk("dup_id", "Other text", token_count=10)
        bad_id_2.pop("metadata")
        bad_id_2.pop("section_title")
        overflow = _make_chunk("over", "word " * 900, token_count=900)
        report = evaluate_stage2_corpus([bad_id_1, bad_id_2, overflow], [_make_img("bad_img", valid=False)])
        s21 = report["stage_2_1_schema_and_integrity"]
        assert s21["schema_passed"] is False
        assert s21["duplicate_chunk_ids"] == 1
        assert s21["missing_required_metadata_chunks"] == 1
        assert s21["image_missing_url_or_path"] == 1
        assert report["stage_2_2_token_distribution"]["exceed_800_count"] == 1

    def test_catches_version_b_routing_drift_and_stage1_leakage(self):
        # Chunk with small code snippet (<50% chars) tagged code_example -> Version A puts in Qwen3, Version B pushes to Jina!
        drift_chunk = _make_chunk(
            "c_drift",
            "> [Ngữ cảnh: Loops]\n\n" + ("Explanation of iteration concepts and edge cases in Python. " * 10) + "\n```python\nfor i in range(5):\n    print(i)\n```\n",
            source="EN_PDF_101_Python_3.10_howto-curses.md",
            content_type="code_example",
            token_count=120,
            has_code=True,
        )
        fake_s1 = {
            "stage_1_1_dedup": {
                "duplicate_clusters": [{"recommended_prune": ["EN_PDF_101_Python_3.10_howto-curses.md"]}]
            },
            "stage_1_1_markdown": {"mislabeled_vi_prefix_count": 10, "flagged_docs_sample": []},
            "stage_1_2_images": {"repeated_perceptual_logo_count": 200, "heading_as_caption_count": 407},
        }
        report = evaluate_stage2_corpus([drift_chunk], [_make_img("im1")], stage1_report=fake_s1)
        assert report["stage_2_3_routing_audit"]["version_a_jina_code"] == 0
        assert report["stage_2_3_routing_audit"]["version_b_jina_code"] == 1
        assert report["stage_2_3_routing_audit"]["version_b_drift_chunks_count"] == 1
        assert report["stage_1_to_2_leakage"]["chunks_from_102_redundant_python_docs"] == 1


class TestStage2CodeClassificationAndPrecision:
    def test_code_taxonomy_distinguishes_python_repl_cpp_prose_and_errors(self):
        assert classify_code_block("def add(a, b):\n    return a + b", "python") == "python_ast_valid"
        assert classify_code_block(">>> x = [1, 2]\n>>> sum(x)\n3", "python") == "python_repl_valid"
        assert classify_code_block(">>> for u, v in b:\n...    ", "python") == "python_repl_truncated"
        assert classify_code_block("#include <iostream>\nstd::cout << 1;", "cpp") == "other_lang_shell"
        assert classify_code_block("def broken(a:\n    return", "python") == "python_syntax_err"
        prose = (
            "This module defines how iterators behave across standard containers.\n"
            "When the collection is exhausted the iterator raises StopIteration cleanly."
        )
        assert classify_code_block(prose, "python") == "prose_wrapped"

    def test_prose_ending_with_colon_does_not_trigger_severed_end(self):
        # Real corpus regression case (EN_PDF_002_..._c2940)
        prose_colon = "## while\n\nwhile begins a while loop, and should have the structure while logical :"
        prose_after_code = "```python\nx = 1\n```\n\nNow notice the syntax for while logical :"
        genuine_closed_sev = "```python\ndef incomplete(a, b):\n```"
        genuine_unclosed_sev = "```python\nfor item in items:\n"
        genuine_indented_sev = "    elif x > 10:"

        assert detect_severed_code_in_body(prose_colon) == (False, False)
        assert detect_severed_code_in_body(prose_after_code) == (False, False)
        assert detect_severed_code_in_body(genuine_closed_sev) == (False, True)
        assert detect_severed_code_in_body(genuine_unclosed_sev) == (False, True)
        assert detect_severed_code_in_body(genuine_indented_sev) == (True, True)

    def test_short_valid_math_and_unlabeled_non_python_precision(self):
        math_chunk = _make_chunk("m1", "> [Ngữ cảnh: Asymptotics]\n\nTime complexity is $$O(n \\log n)$$.", language="math_cs")
        res_m = evaluate_single_chunk(math_chunk, compute_exact_tokens=True)
        assert res_m["heading_only_orphan"] is False

        assert classify_code_block("#include <stdio.h>\nint main() { return 0; }", "") == "other_lang_shell"
        assert classify_code_block("$ pip install fastapi uvicorn", "") == "other_lang_shell"
        assert classify_code_block('Traceback (most recent call last):\n  File "a.py", line 1', "") == "other_lang_shell"

    def test_python_syntax_err_cause_subtaxonomy(self):
        assert classify_python_syntax_err_cause("File: /home/sammy/.python_history\nx = 1\nquit(") == "file_header_prefix"
        assert classify_python_syntax_err_cause("coral reefs.py\nx = ['a', 'b']") == "file_header_prefix"
        assert classify_python_syntax_err_cause("print('hi')\nOutput\nhi") == "mixed_output_section"
        assert classify_python_syntax_err_cause("(Pdb) list\n-> x = 1") == "pdb_or_debugger_session"
        assert classify_python_syntax_err_cause("for [iterating variable] in [sequence]:\n    [do something]") == "template_placeholder"
        assert classify_python_syntax_err_cause("code block:\n\nmy_list = []\nx = 1") == "prose_label_prefixed_code"
        assert classify_python_syntax_err_cause("print 'legacy python 2 output'") == "python2_or_legacy_syntax"
        assert classify_python_syntax_err_cause("    def clean_indented(x):\n        return x + 1") == "dedent_valid_python"
        assert classify_python_syntax_err_cause("# Define parser option\nparser variable wraps here\nx = 1") == "pdf_wrapped_comment"
        assert classify_python_syntax_err_cause('print("hello")]') == "unbalanced_brackets"
        assert classify_python_syntax_err_cause("for i in range(5):", unclosed=False) == "mid_line_or_block_truncation"
        assert classify_python_syntax_err_cause("def foo(x):\n    return x", unclosed=True) == "mid_line_or_block_truncation"
        assert classify_python_syntax_err_cause("x = @@@ invalid token") == "other_syntax_err"

    def test_non_code_structural_splits_and_precision(self):
        assert detect_non_code_structural_splits("Consider equation:\n$$\nx = a + b") == (True, False, False)
        assert detect_non_code_structural_splits("\\begin{align}\nx = 1") == (True, False, False)
        assert detect_non_code_structural_splits("$$\nx = 1\n$$") == (False, False, False)

        severed_tbl = "| row1 | val1 |\n| row2 | val2 |\n"
        clean_tbl = "| ColA | ColB |\n| :--- | :--- |\n| row1 | val1 |"
        assert detect_non_code_structural_splits(severed_tbl)[1] is True
        assert detect_non_code_structural_splits(clean_tbl)[1] is False

        assert detect_non_code_structural_splits("As shown above, recursion requires a base case.")[2] is True
        assert detect_non_code_structural_splits("Đoạn code trên minh họa vòng lặp for trong Python.")[2] is True
        assert detect_non_code_structural_splits("Recursion requires a well-defined base case.")[2] is False

    def test_minhash_chunk_near_duplicate_detection(self):
        base = (
            "Binary search operates on sorted random access sequences by repeatedly dividing the active search interval "
            "exactly in half and comparing the middle element against the target value until either the key is found "
            "or the interval becomes empty resulting in optimal logarithmic time complexity "
        )
        c1 = _make_chunk("nd_1", "> [Ngữ cảnh: Doc A]\n\n" + base + "for Python 3.10.", source="BOOK_A.md")
        c2 = _make_chunk("nd_2", "> [Ngữ cảnh: Doc B]\n\n" + base + "for Python 3.11!", source="BOOK_B.md")
        rep = evaluate_stage2_corpus([c1, c2], [_make_img("im1")], enable_chunk_minhash=True)
        assert rep["stage_2_1_schema_and_integrity"]["context_stripped_duplicate_body_chunks"] == 0
        nd = rep["stage_2_1_schema_and_integrity"]["minhash_near_duplicates"]
        assert nd["near_dup_clusters_count"] == 1
        assert nd["near_dup_extra_chunks_beyond_exact"] == 1
        assert nd["cross_source_near_dup_pairs"] == 1

    def test_context_header_dilution_and_generic_section_path(self):
        diluted = _make_chunk(
            "c_dil",
            "> [Ngữ cảnh: Book > Part II > Chapter 9 > Deeply Nested Section Architecture Overview]\n\nShort note.",
            section_path="unknown",
        )
        normal = _make_chunk(
            "c_norm",
            "> [Ngữ cảnh: Loops]\n\n" + ("Detailed explanation of Python iteration protocols and generators. " * 6),
            section_path="Control Flow > Loops",
        )
        rep = evaluate_stage2_corpus([diluted, normal], [_make_img("im1")])
        assert rep["stage_2_1_schema_and_integrity"]["generic_or_empty_section_path_chunks"] == 1
        assert rep["stage_2_2_token_distribution"]["context_diluted_gt40_count"] == 1

    def test_routing_sensitivity_curve_monotonicity(self):
        c_low = _make_chunk("r_low", "Intro " * 40 + "\n```python\nx = 1\n```\n", content_type="concept")
        c_mid = _make_chunk("r_mid", "Intro " * 5 + "\n```python\n" + ("x = 1\n" * 15) + "```\n", content_type="concept")
        rep = evaluate_stage2_corpus([c_low, c_mid], [_make_img("im1")])
        curve = rep["stage_2_3_routing_audit"]["routing_sensitivity_curve"]
        jina_counts = [pt["jina_code"] for pt in curve]
        assert jina_counts == sorted(jina_counts, reverse=True)
        assert len(curve) == 6

    def test_chromadb_sqlite_read_only_reconciliation_and_content_sync(self, tmp_path: Path):
        import sqlite3

        c1_txt = "Pure prose explanation of binary trees and traversal algorithms."
        c2_txt = "Concept intro " * 8 + "\n```python\nx = 1\n```"
        c3_json_txt = "> [Ngữ cảnh: Ref]\n\n# Heading Two\n\nParagraph text."
        c3_db_ws_txt = "> [Ngữ cảnh: Ref]  # Heading Two  Paragraph text."

        for seg_id in ("s_q", "s_j", "s_i"):
            seg_dir = tmp_path / seg_id
            seg_dir.mkdir()
            for fname in ("data_level0.bin", "header.bin", "index_metadata.pickle", "length.bin", "link_lists.bin"):
                (seg_dir / fname).write_bytes(b"idx")

        db_path = tmp_path / "chroma.sqlite3"
        conn = sqlite3.connect(db_path)
        conn.executescript(
            """
            CREATE TABLE collections (id TEXT PRIMARY KEY, name TEXT);
            CREATE TABLE segments (id TEXT PRIMARY KEY, collection TEXT, scope TEXT);
            CREATE TABLE embeddings (id INTEGER PRIMARY KEY, embedding_id TEXT, segment_id TEXT);
            CREATE TABLE embedding_metadata (id INTEGER, key TEXT, string_value TEXT);
            INSERT INTO collections VALUES ('c_q', 'qwen3_text'), ('c_j', 'jina_code'), ('c_i', 'book_images');
            INSERT INTO segments VALUES ('s_q', 'c_q', 'VECTOR'), ('s_j', 'c_j', 'VECTOR'), ('s_i', 'c_i', 'VECTOR');
            INSERT INTO embeddings VALUES (1, 'txt_only', 's_q'), (2, 'drift_code_ex', 's_j'), (3, 'old_c001', 's_q'), (4, 'im1', 's_i');
            """
        )
        conn.executemany(
            "INSERT INTO embedding_metadata VALUES (?, ?, ?)",
            [
                (1, "chroma:document", c1_txt),
                (1, "source", "PY_01.md"),
                (2, "chroma:document", c2_txt),
                (2, "source", "PY_01.md"),
                (3, "chroma:document", c3_db_ws_txt),
                (4, "chroma:document", "Diagram description text"),
            ],
        )
        conn.commit()
        conn.close()

        c1 = _make_chunk("txt_only", c1_txt, content_type="concept")
        c2 = _make_chunk("drift_code_ex", c2_txt, content_type="code_example", has_code=True)
        c3 = _make_chunk("new_c099", c3_json_txt, content_type="concept")
        rep = evaluate_stage2_corpus([c1, c2, c3], [_make_img("im1")], chroma_sqlite_path=db_path)
        rec = rep["stage_2_3_routing_audit"]["chromadb_sqlite_reconciliation"]
        assert rec["chromadb_qwen3_text_count"] == 2
        assert rec["chromadb_jina_code_count"] == 1
        assert rec["chromadb_book_images_count"] == 1
        assert rec["hnsw_segments_healthy"] is True
        assert rec["hnsw_vector_segments_count"] == 3
        assert rec["missing_text_in_chroma"] == 1
        assert rec["orphan_text_in_chroma"] == 1
        assert rec["shared_id_exact_content_matches"] == 2
        assert rec["shared_id_source_mismatches"] == 0
        assert rec["desynced_shifted_id_same_text_count"] == 0
        assert rec["desynced_ws_normalized_same_text_count"] == 1
        assert rec["desynced_different_content_count"] == 0
        assert rec["image_content_mismatches_in_chroma"] == 0
        assert rec["actual_db_vs_ver_a_pushed_to_jina"] == 1
        assert rec["heuristic_b_vs_actual_db_diff_count"] == 0

    def test_metamorphic_context_header_and_permutation_invariance(self):
        import random

        c1 = _make_chunk("m_1", "> [Ngữ cảnh: Chap 1]\n\n```python\ndef sq(n):\n    return n * n\n```", has_code=True, content_type="code_example")
        c2 = _make_chunk("m_2", "> [Ngữ cảnh: Chap 2]\n\n```python\ndef sq(n):\n    return n * n\n```", has_code=True, content_type="code_example")
        c3 = _make_chunk("m_3", "> [Ngữ cảnh: Chap 3]\n\nBinary trees have at most two children per node.\n$$\nh = \\log_2 n", language="math_cs")

        rep_orig = evaluate_stage2_corpus([c1, c2, c3], [_make_img("im1")])
        shuffled = [json.loads(json.dumps(x)) for x in (c3, c1, c2)]
        shuffled[1]["text"] = "> [Ngữ cảnh: Completely Different Book > Sub]\n\n" + shuffled[1]["text"].split("\n\n", 1)[1]
        rep_perm = evaluate_stage2_corpus(shuffled, [_make_img("im1")])

        assert rep_orig["dqi_s2"]["overall_dqi_s2"] == rep_perm["dqi_s2"]["overall_dqi_s2"]
        assert rep_orig["stage_2_1_schema_and_integrity"]["context_stripped_duplicate_body_chunks"] == rep_perm["stage_2_1_schema_and_integrity"]["context_stripped_duplicate_body_chunks"]
        assert rep_orig["stage_2_3_code_integrity"]["block_taxonomy"] == rep_perm["stage_2_3_code_integrity"]["block_taxonomy"]
        assert rep_orig["stage_2_3_code_integrity"]["unclosed_latex_chunks"] == rep_perm["stage_2_3_code_integrity"]["unclosed_latex_chunks"]
        _ = random

    def test_doc_to_chunk_coverage_and_running_header_leakage(self, tmp_path: Path):
        cleaned = tmp_path / "cleaned"
        cleaned.mkdir()
        (cleaned / "DOC_OK.md").write_text("alpha beta gamma delta " * 20, encoding="utf-8")
        (cleaned / "DOC_TRUNC.md").write_text(("boilerplate header line here\n" * 16) + ("content word " * 80), encoding="utf-8")
        (cleaned / "DOC_MISSING.md").write_text("completely missing doc content here", encoding="utf-8")

        c_ok = _make_chunk("c_ok", "alpha beta gamma delta " * 20, source="DOC_OK.md")
        c_tr = _make_chunk("c_tr", "content word " * 10, source="DOC_TRUNC.md")
        rep = evaluate_stage2_corpus([c_ok, c_tr], [_make_img("im1")], cleaned_dir=cleaned)
        cov = rep["stage_2_4_coverage_matrix"]["doc_to_chunk_coverage"]
        assert cov["total_stage1_md_docs"] == 3
        assert cov["covered_docs_count"] == 2
        assert cov["missing_stage1_docs_count"] == 1
        assert cov["truncated_docs_lt_080_count"] == 1
        assert rep["stage_1_to_2_leakage"]["chunks_from_running_header_docs"] == 1

    def test_dqi_stage2_monotonic_sensitivity(self):
        schema_ok = {"total_text_chunks": 100, "duplicate_chunk_ids": 0, "missing_required_metadata_chunks": 0, "empty_text_chunks": 0, "context_stripped_duplicate_body_chunks": 0}
        tok_ok = {"exceed_800_count": 0, "heading_only_orphan_chunks": 0}
        scores = []
        for bad in (0, 25, 50, 100):
            code_sim = {
                "python_strict_ast_valid_rate_pct": 100.0 - bad,
                "unclosed_fence_chunks": 0,
                "severed_start_chunks": bad,
                "severed_end_chunks": 0,
                "prose_wrapped_in_code_chunks": 0,
            }
            rout_sim = {"version_b_drift_chunks_count": bad}
            leak_sim = {"chunks_from_102_redundant_python_docs": bad}
            scores.append(compute_dqi_stage2(schema_ok, tok_ok, code_sim, rout_sim, leak_sim)["overall_dqi_s2"])
        assert scores[0] > scores[1] > scores[2] > scores[3]


class TestTier3ResearchGradeValidation:
    def test_adjacent_chunk_stitching_and_word_overlap(self):
        c1 = _make_chunk(
            "adj_1",
            "> [Ngữ cảnh: Functions]\n\n"
            "Explanation about helper functions alpha beta gamma delta epsilon zeta.\n\n"
            "```python\ndef compute_total(a, b):\n```",
            source="BOOK.md",
            has_code=True,
        )
        c2 = _make_chunk(
            "adj_2",
            "> [Ngữ cảnh: Functions]\n\n"
            "```python\n    return a + b\n```\n\nalpha beta gamma delta epsilon zeta extra tail",
            source="BOOK.md",
            has_code=True,
        )
        c3 = _make_chunk(
            "adj_3",
            "> [Ngữ cảnh: Functions]\n\nalpha beta gamma delta epsilon zeta extra tail followed by more discussion.",
            source="BOOK.md",
        )
        rep = evaluate_stage2_corpus([c1, c2, c3], [_make_img("im1")], enable_chunk_minhash=False)
        adj = rep["stage_2_3_code_integrity"]["adjacent_chunk_continuity"]
        assert adj["same_source_adjacent_pairs"] == 2
        assert adj["cross_boundary_severed_code_pairs"] == 1
        assert adj["stitch_recoverable_ast_pairs"] == 1
        assert adj["pairs_with_word_overlap_ge3"] == 1
        assert adj["mean_overlap_words"] == 8.0

    def test_benchmark_oracle_contamination_audit(self, tmp_path: Path):
        import sqlite3

        bm_dir = tmp_path / "bm"
        bm_dir.mkdir()
        (bm_dir / "rag_eval_queries.json").write_text(
            json.dumps([
                {"id": "Q1", "ground_truth_chunks": ["c_clean", "c_missing_db"]},
                {"id": "Q2", "ground_truth_chunks": ["c_red102"]},
            ]),
            encoding="utf-8",
        )
        db_path = tmp_path / "chroma.sqlite3"
        conn = sqlite3.connect(db_path)
        conn.executescript(
            """
            CREATE TABLE collections (id TEXT PRIMARY KEY, name TEXT);
            CREATE TABLE segments (id TEXT PRIMARY KEY, collection TEXT, scope TEXT);
            CREATE TABLE embeddings (id INTEGER PRIMARY KEY, embedding_id TEXT, segment_id TEXT);
            CREATE TABLE embedding_metadata (id INTEGER, key TEXT, string_value TEXT);
            INSERT INTO collections VALUES ('c_q', 'qwen3_text'), ('c_i', 'book_images');
            INSERT INTO segments VALUES ('s_q', 'c_q', 'VECTOR'), ('s_i', 'c_i', 'VECTOR');
            INSERT INTO embeddings VALUES (1, 'c_clean', 's_q'), (2, 'c_red102', 's_q'), (3, 'im1', 's_i');
            """
        )
        conn.commit()
        conn.close()

        fake_s1 = {"stage_1_1_dedup": {"duplicate_clusters": [{"recommended_prune": ["OLD_DUP.md"]}]}}
        chunks = [
            _make_chunk("c_clean", "Clean Python theory chunk.", source="NEW.md"),
            _make_chunk("c_missing_db", "Desynced chunk missing from Chroma.", source="NEW.md"),
            _make_chunk("c_red102", "Legacy redundant doc chunk.", source="OLD_DUP.md"),
        ]
        rep = evaluate_stage2_corpus(
            chunks, [_make_img("im1")], stage1_report=fake_s1, chroma_sqlite_path=db_path, benchmark_dir=bm_dir
        )
        bm = rep["stage_2_4_coverage_matrix"]["benchmark_oracle_contamination"]["rag_eval_queries.json"]
        assert bm["total_queries"] == 2
        assert bm["total_ground_truth_refs"] == 3
        assert bm["gt_missing_from_all_chunks"] == 0
        assert bm["gt_missing_from_chromadb"] == 1
        assert bm["queries_hitting_desynced_chroma"] == 1
        assert bm["gt_from_102_redundant_docs"] == 1

    def test_golden_ambiguous_calibration_f1_ge_095(self):
        # Curated 16-case Golden Ambiguous Micro-Benchmark testing AST/REPL/Prose & Severed precision/recall
        code_cases = [
            ("def ok(x):\n    return x * 2", "python", "python_ast_valid"),
            ("async def fetch():\n    return 1", "", "python_ast_valid"),
            (">>> [i*2 for i in range(4)]\n[0, 2, 4, 6]", "python", "python_repl_valid"),
            (">>> while True:\n...    ", "python", "python_repl_truncated"),
            ("if total > 0:\n    total +=", "python", "python_syntax_err"),
            ("File: /app/main.py\nx = 1\nquit(", "python", "python_syntax_err"),
            ("#include <vector>\nstd::vector<int> v;", "", "other_lang_shell"),
            ("$ pytest -v tests/", "", "other_lang_shell"),
            ('Traceback (most recent call last):\n  File "x.py", line 2', "", "other_lang_shell"),
            ("This section discusses dynamic programming over weighted graphs and decision trees.\nWhen all overlapping subproblems are memoized cleanly the recurrence evaluates efficiently.", "python", "prose_wrapped"),
        ]
        tp = sum(1 for code, lang, exp in code_cases if classify_code_block(code, lang) == exp)
        assert tp / len(code_cases) >= 0.95

        sev_cases = [
            ("```python\ndef broken_fn(a):\n```", True),
            ("```python\nfor i in range(10):\n", True),
            ("while begins a loop, and has syntax while logical :", False),
            ("```python\nx = 1\n```\n\nAs noted for while logical :", False),
            ("```python\ndef complete():\n    return 42\n```", False),
        ]
        tp_sev = sum(1 for txt, exp in sev_cases if detect_severed_code_in_body(txt)[1] is exp)
        assert tp_sev / len(sev_cases) == 1.0

    def test_adversarial_unicode_and_markup_fuzzing_zero_crashes(self):
        import random

        rng = random.Random(42)
        fragments = [
            "```python\n", "~~~\n", "    return a\n", "def foo(x):\n", "$$\n", "\\begin{align}\n",
            "| col1 | col2 |\n", "\x00", "<!-- page: 12 -->\n", "> [Ngữ cảnh: X]\n", "Tiếng Việt dấu nặng\n",
            "print('a\n", ">>> x = \n", "# comment wrap\n", "<div>bad</div>",
        ]
        fuzz_chunks = []
        for i in range(80):
            body = "".join(rng.choices(fragments, k=rng.randint(1, 8)))
            fuzz_chunks.append(_make_chunk(f"fuzz_{i}", body))
        rep = evaluate_stage2_corpus(fuzz_chunks, [_make_img("im1")], enable_chunk_minhash=True)
        assert rep["stage_2_1_schema_and_integrity"]["total_text_chunks"] == 80
        assert 0.0 <= rep["dqi_s2"]["overall_dqi_s2"] <= 100.0
        assert len(rep["dqi_s2"]["bootstrap_ci_95"]) == 2


class TestStage2RealCorpusMutation:
    def test_real_chunk_mutation_detection_100_percent(self):
        chunks_file = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "all_chunks.json"
        if not chunks_file.exists():
            pytest.skip("all_chunks.json not present")

        # Stratified seek-sampling across 0%, 25%, 50%, 75% byte offsets so MIT, EN Python & VI chunks are all tested!
        fsize = chunks_file.stat().st_size
        sample_chunks = []
        with open(chunks_file, "r", encoding="utf-8") as f:
            for frac in (0.0, 0.25, 0.50, 0.75):
                f.seek(int(fsize * frac))
                buf = f.read(600_000)
                first_obj = buf.find('\n  {\n    "id":')
                if first_obj < 0:
                    first_obj = buf.find("{")
                last_obj = buf.rfind("\n  },")
                if 0 <= first_obj < last_obj:
                    parsed = json.loads("[" + buf[first_obj : last_obj + 4].rstrip(",") + "]")
                    sample_chunks.extend(parsed[:40])

        clean_code_chunks = []
        for ch in sample_chunks:
            r = evaluate_single_chunk(ch)
            if r["unclosed_fences"] == 0 and not r["severed_start"] and not r["severed_end"] and r["block_cats"].get("python_ast_valid", 0) >= 1:
                clean_code_chunks.append(ch)
            if len(clean_code_chunks) >= 6:
                break

        if len(clean_code_chunks) < 2:
            clean_code_chunks = [c for c in sample_chunks if not evaluate_single_chunk(c)["severed_end"]][:6]

        assert len(clean_code_chunks) >= 2
        for idx, ch in enumerate(clean_code_chunks):
            # Mutator 1: Unclosed severed Python fence at tail
            mut1 = json.loads(json.dumps(ch))
            mut1["text"] = mut1["text"] + "\n\n```python\ndef broken_cut_func(x):\n"
            res1 = evaluate_single_chunk(mut1)
            assert res1["unclosed_fences"] == 1
            assert res1["severed_end"] is True
            assert res1["syntax_err_causes"].get("mid_line_or_block_truncation", 0) >= 1

            # Mutator 2: Severed start hidden behind Context Header
            mut2 = json.loads(json.dumps(ch))
            mut2["text"] = "> [Ngữ cảnh: Synthetic Mutation Test]\n\n    return x * 2\n"
            res2 = evaluate_single_chunk(mut2)
            assert res2["severed_start"] is True

            # Mutator 3: File header prefix inside fenced code
            mut3 = json.loads(json.dumps(ch))
            mut3["text"] = "> [Ngữ cảnh: Demo]\n\n```python\nFile: /tmp/example_script.py\nx = 1\n```"
            res3 = evaluate_single_chunk(mut3)
            assert res3["syntax_err_causes"].get("file_header_prefix", 0) == 1

            # Mutator 4: Mixed stdout 'Output' inside fenced code
            mut4 = json.loads(json.dumps(ch))
            mut4["text"] = "> [Ngữ cảnh: Demo]\n\n```python\nprint('hi')\nOutput\nHello world output line\n```"
            res4 = evaluate_single_chunk(mut4)
            assert res4["syntax_err_causes"].get("mixed_output_section", 0) == 1

            # Mutator 5: PDF-wrapped comment inside fenced code
            mut5 = json.loads(json.dumps(ch))
            mut5["text"] = "> [Ngữ cảnh: Demo]\n\n```python\n# Calculate total sum\nacross all values\nx = 1\n```"
            res5 = evaluate_single_chunk(mut5)
            assert res5["syntax_err_causes"].get("pdf_wrapped_comment", 0) == 1

            # Mutator 6: Unclosed LaTeX + severed Markdown table
            mut6 = json.loads(json.dumps(ch))
            mut6["text"] = "> [Ngữ cảnh: Math Table]\n\n| A | B |\n| 1 | 2 |\n\n$$\nx = \\alpha + \\beta"
            res6 = evaluate_single_chunk(mut6)
            assert res6["unclosed_latex"] is True
            assert res6["severed_table"] is True

            # Mutator 7 & 8 (corpus-level on 1st sample): Context-masked duplicate + orphan heading
            if idx == 0:
                dup_a = json.loads(json.dumps(ch))
                dup_b = json.loads(json.dumps(ch))
                dup_a["chunk_id"] = dup_a["id"] = "mut_dup_a"
                dup_b["chunk_id"] = dup_b["id"] = "mut_dup_b"
                raw_body = dup_b["text"].split("\n", 1)[-1] if dup_b["text"].startswith("> ") else dup_b["text"]
                dup_b["text"] = "> [Ngữ cảnh: Different Version Header]\n\n" + raw_body
                if not dup_a["text"].startswith("> "):
                    dup_a["text"] = "> [Ngữ cảnh: Original Header]\n\n" + dup_a["text"]
                orphan = json.loads(json.dumps(ch))
                orphan["chunk_id"] = orphan["id"] = "mut_orphan"
                orphan["text"] = "> [Ngữ cảnh: Chapter 1 > Long Context Header Path]\n\n## Just A Heading"
                rep = evaluate_stage2_corpus([dup_a, dup_b, orphan], [_make_img("im1")])
                assert rep["stage_2_1_schema_and_integrity"]["context_stripped_duplicate_body_chunks"] >= 1
                assert rep["stage_2_2_token_distribution"]["heading_only_orphan_chunks"] == 1
