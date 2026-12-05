# -*- coding: utf-8 -*-
"""Unit & Parity Tests for NCKH Stage 1-3 Chunking Evaluation Suite."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
BASE_DIR = EVAL_DIR.parents[2]
for p in (str(EVAL_DIR), str(BASE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import stage1_chunking_audit as s1
import eval_metrics as em
import stage3_statistical_report as s3


SAMPLE_MD = """# Chương 1: Hàm và Đệ quy

Khái niệm cơ bản về hàm trong Python giúp tái sử dụng mã nguồn sạch sẽ.

```python
# Comment với dấu # không được phép tách nhầm thành heading Markdown!
def factorial(n: int) -> int:
    if n <= 1:
        return 1
    return n * factorial(n - 1)


# Một comment nữa ở cấp 0
def fibonacci(n: int) -> int:
    if n <= 1:
        return n
    return fibonacci(n - 1) + fibonacci(n - 2)
```

## 1.1 Bảng so sánh

| Thuật toán | Độ phức tạp | Ghi chú |
|---|---|---|
| Factorial | O(n) | Đệ quy tuyến tính |
| Fibonacci | O(2^n) | Chưa memoize |
"""


class TestNCKHEvalSuite(unittest.TestCase):
    def test_fence_aware_recursive_md_does_not_split_python_comments(self):
        chunks = s1.chunk_recursive_md_640(SAMPLE_MD, "sample_doc")
        self.assertGreaterEqual(len(chunks), 1)
        for c in chunks:
            self.assertEqual(c["text"].count("```") % 2, 0, f"Unclosed fence in {c['id']}")

    def test_ast_contextual_matches_production_and_respects_budget(self):
        c_only = s1.chunk_ast_only_640(SAMPLE_MD, "sample_doc")
        c_ctx = s1.chunk_ast_contextual_640(SAMPLE_MD, "sample_doc")
        self.assertEqual(len(c_only), len(c_ctx))
        for c in c_ctx:
            self.assertLessEqual(s1.count_tokens(c["text"]), s1.MAX_TOTAL_TOKENS)
            self.assertTrue(c["text"].startswith("> ["))
            self.assertEqual(c["text"].count("```") % 2, 0)

        # Verify standalone Kaggle fallback parity (PROD_CHUNKER = None)
        orig = s1.PROD_CHUNKER
        try:
            s1.PROD_CHUNKER = None
            c_standalone = s1.chunk_ast_contextual_640(SAMPLE_MD, "sample_doc")
            self.assertEqual([c["text"] for c in c_ctx], [c["text"] for c in c_standalone])
        finally:
            s1.PROD_CHUNKER = orig

    def test_dedup_doc_vs_span_evaluation(self):
        queries = [{
            "id": "q1",
            "language": "vi",
            "expected_modality": "code",
            "category": "code_example",
            "expected_doc_ids": ["docA"],
            "gold_evidence": "def factorial(n: int) -> int:\n    if n <= 1:\n        return 1",
        }]
        # 5 chunks from docA at top, but only rank 4 contains gold_evidence
        ranked = [[
            ("docA__c1", "docA", "Intro text only"),
            ("docA__c2", "docA", "More intro"),
            ("docA__c3", "docA", "Wrong section"),
            ("docA__c4", "docA", "> [Ngữ cảnh: Hàm]\n\ndef factorial(n: int) -> int:\n    if n <= 1:\n        return 1"),
            ("docB__c1", "docB", "Other doc"),
        ]]
        summary, _ = em.evaluate_ranked_chunks(queries, ranked)
        self.assertEqual(summary["doc_hit_rate@1"], 100.0)
        self.assertEqual(summary["span_hit_rate@1"], 0.0)
        self.assertEqual(summary["span_hit_rate@5"], 100.0)
        self.assertAlmostEqual(summary["span_mrr@5"], 0.25, places=4)

    def test_statistical_functions(self):
        a = [1.0] * 25 + [0.0] * 5
        b = [1.0] * 10 + [0.0] * 20
        mc = s3.mcnemar_exact_pvalue(a, b)
        self.assertLess(mc["p_value"], 0.01)
        wx = s3.wilcoxon_paired_pvalue([0.9] * 20, [0.3] * 20)
        self.assertLess(wx["p_value"], 0.001)
        ci = s3.paired_bootstrap_ci(a, n_boot=500, scale=100.0)
        self.assertLessEqual(ci["ci_lo"], ci["mean"])
        self.assertGreaterEqual(ci["ci_hi"], ci["mean"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
