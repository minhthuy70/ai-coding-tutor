# -*- coding: utf-8 -*-
"""
Meta-Evaluation Tests for Stage 2 Evaluator (Chunk, AST & Routing Audit)
========================================================================
Verifies that scripts/rag/evaluate_stage2.py is accurate and free of legacy blind spots:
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

from scripts.rag.evaluate_stage2 import (
    classify_code_block,
    compute_dqi_stage2,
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
        assert classify_code_block("#include <iostream>\nstd::cout << 1;", "cpp") == "other_lang_shell"
        assert classify_code_block("def broken(a:\n    return", "python") == "python_syntax_err"
        prose = (
            "This module defines how iterators behave across standard containers.\n"
            "When the collection is exhausted the iterator raises StopIteration cleanly."
        )
        assert classify_code_block(prose, "python") == "prose_wrapped"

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


class TestStage2RealCorpusMutation:
    def test_real_chunk_mutation_detection_100_percent(self):
        chunks_file = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "all_chunks.json"
        if not chunks_file.exists():
            pytest.skip("all_chunks.json not present")

        # Stream-read first ~1.5 MB cleanly to avoid loading full 148 MB during fast unit pytest
        with open(chunks_file, "r", encoding="utf-8") as f:
            head_text = f.read(1_200_000)
        last_obj_end = head_text.rfind("\n  },")
        assert last_obj_end > 0
        sample_chunks = json.loads(head_text[: last_obj_end + 4] + "\n]")
        clean_code_chunks = []
        for ch in sample_chunks:
            r = evaluate_single_chunk(ch)
            if r["unclosed_fences"] == 0 and not r["severed_start"] and not r["severed_end"] and r["block_cats"].get("python_ast_valid", 0) >= 1:
                clean_code_chunks.append(ch)
            if len(clean_code_chunks) >= 5:
                break

        if len(clean_code_chunks) < 2:
            # Fallback to any clean non-empty chunks from sample slice
            clean_code_chunks = [c for c in sample_chunks[:10] if not evaluate_single_chunk(c)["severed_end"]][:5]

        assert len(clean_code_chunks) >= 2
        for ch in clean_code_chunks:
            mut = json.loads(json.dumps(ch))
            mut["text"] = mut["text"] + "\n\n```python\ndef broken_cut_func(x):\n"
            res = evaluate_single_chunk(mut)
            assert res["unclosed_fences"] == 1
            assert res["block_cats"].get("python_syntax_err", 0) >= 1
