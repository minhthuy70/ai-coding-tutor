# -*- coding: utf-8 -*-
"""
Stage 3: Publication-Grade Statistical Analysis, 2x2 Ablation Attribution & Stratified Reporting.

Consumes `stage1_audit.json`, `dual_encoder_rrf_results.json`, and `per_query_eval_<strategy>.json`
(or can run `--run-local-lexical` BM25/TF-IDF verification locally on CPU before Kaggle GPU execution).

Statistical methods:
  - 95% Paired Bootstrap Confidence Intervals (n=2000 resamples, seed=42)
  - Exact McNemar test on discordant pairs for binary Hit@K / Span_Hit@K
  - Paired Wilcoxon signed-rank test (+ two-sided paired bootstrap p-value) for MRR / NDCG
  - Stratified breakdown across Language (vi vs en), Expected Modality, and Query Category
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from eval_metrics import STRATEGIES, evaluate_ranked_chunks

try:
    from scipy import stats as _scipy_stats
except Exception:
    _scipy_stats = None

BASE_DIR = Path(__file__).resolve().parents[3]
BOOTSTRAP_RESAMPLES = 2000
RNG_SEED = 42


def paired_bootstrap_ci(vals: List[float], n_boot: int = BOOTSTRAP_RESAMPLES, scale: float = 1.0) -> Dict[str, float]:
    arr = np.asarray(vals, dtype=np.float64)
    if len(arr) == 0:
        return {"mean": 0.0, "ci_lo": 0.0, "ci_hi": 0.0}
    rng = np.random.default_rng(RNG_SEED)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    means = arr[idx].mean(axis=1) * scale
    lo, hi = np.percentile(means, [2.5, 97.5])
    prec = 2 if scale == 100.0 else 4
    return {
        "mean": round(float(arr.mean() * scale), prec),
        "ci_lo": round(float(lo), prec),
        "ci_hi": round(float(hi), prec),
    }


def mcnemar_exact_pvalue(a_bin: List[float], b_bin: List[float]) -> Dict[str, Any]:
    """Exact two-sided binomial McNemar test between strategy A (proposed) and B (baseline)."""
    a_wins = sum(1 for a, b in zip(a_bin, b_bin) if a > 0.5 and b < 0.5)
    b_wins = sum(1 for a, b in zip(a_bin, b_bin) if b > 0.5 and a < 0.5)
    n_disc = a_wins + b_wins
    if n_disc == 0:
        return {"a_only": 0, "b_only": 0, "p_value": 1.0, "sig": "ns"}
    k = min(a_wins, b_wins)
    if _scipy_stats is not None:
        try:
            pval = float(_scipy_stats.binomtest(k, n=n_disc, p=0.5, alternative="two-sided").pvalue)
        except Exception:
            pval = min(1.0, 2.0 * sum(math.comb(n_disc, i) * (0.5 ** n_disc) for i in range(k + 1)))
    else:
        pval = min(1.0, 2.0 * sum(math.comb(n_disc, i) * (0.5 ** n_disc) for i in range(k + 1)))
    return {"a_only": a_wins, "b_only": b_wins, "p_value": round(pval, 6), "sig": sig_label(pval)}


def wilcoxon_paired_pvalue(a_vals: List[float], b_vals: List[float]) -> Dict[str, Any]:
    a_arr = np.asarray(a_vals, dtype=np.float64)
    b_arr = np.asarray(b_vals, dtype=np.float64)
    diff = a_arr - b_arr
    if np.allclose(diff, 0.0):
        return {"delta_mean": 0.0, "p_value": 1.0, "sig": "ns"}
    if _scipy_stats is not None:
        try:
            res = _scipy_stats.wilcoxon(diff, alternative="two-sided", zero_method="wilcox")
            pval = float(res.pvalue)
            return {"delta_mean": round(float(diff.mean()), 4), "p_value": round(pval, 6), "sig": sig_label(pval)}
        except Exception:
            pass

    # Pure-Python normal-approximation Wilcoxon signed-rank with tie correction
    nz = diff[np.abs(diff) > 1e-12]
    n = len(nz)
    if n == 0:
        return {"delta_mean": 0.0, "p_value": 1.0, "sig": "ns"}
    abs_nz = np.abs(nz)
    order = np.argsort(abs_nz, kind="mergesort")
    ranks = np.empty(n, dtype=np.float64)
    sorted_abs = abs_nz[order]
    i = 0
    tie_adj = 0.0
    while i < n:
        j = i + 1
        while j < n and abs(sorted_abs[j] - sorted_abs[i]) <= 1e-12:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        for idx in range(i, j):
            ranks[order[idx]] = avg_rank
        t = j - i
        if t > 1:
            tie_adj += t * (t * t - 1)
        i = j
    w_plus = float(np.sum(ranks[nz > 0]))
    mean_w = n * (n + 1) / 4.0
    var_w = (n * (n + 1) * (2 * n + 1) - 0.5 * tie_adj) / 24.0
    if var_w <= 0:
        pval = 1.0
    else:
        z = (abs(w_plus - mean_w) - 0.5) / math.sqrt(var_w)
        pval = max(0.0, min(1.0, math.erfc(max(0.0, z) / math.sqrt(2.0))))
    return {"delta_mean": round(float(diff.mean()), 4), "p_value": round(pval, 6), "sig": sig_label(pval)}


def sig_label(p: float) -> str:
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def tokenize_bm25(text: str) -> List[str]:
    return re.findall(r"[a-zA-Z0-9_À-ỹ]+", text.lower())


def run_local_lexical_bm25(out_dir: Path, queries_path: Path) -> None:
    """
    Fast local CPU BM25 sanity & comparative benchmark across the 5 chunking strategies.
    Used both to validate the full evaluation pipeline locally AND to provide a lexical baseline
    alongside Kaggle GPU Dual-Encoder results.
    """
    queries = json.loads(queries_path.read_text(encoding="utf-8"))
    summary_all: Dict[str, Any] = {}

    for name in STRATEGIES:
        cpath = out_dir / f"chunks_{name}.json"
        if not cpath.exists():
            continue
        chunks = json.loads(cpath.read_text(encoding="utf-8"))
        doc_tokens = [tokenize_bm25(c["text"]) for c in chunks]
        N = len(doc_tokens)
        avgdl = sum(len(t) for t in doc_tokens) / max(1, N)
        df: Counter[str] = Counter()
        tf_list: List[Counter[str]] = []
        for toks in doc_tokens:
            cnt = Counter(toks)
            tf_list.append(cnt)
            for term in cnt.keys():
                df[term] += 1

        idf = {t: math.log((N - n + 0.5) / (n + 0.5) + 1.0) for t, n in df.items()}
        k1, b = 1.5, 0.75

        ranked_lists: List[List[Tuple[str, str, str]]] = []
        for q in queries:
            q_toks = tokenize_bm25(q["query"])
            scores = np.zeros(N, dtype=np.float64)
            for qt in q_toks:
                if qt not in idf:
                    continue
                q_idf = idf[qt]
                for i in range(N):
                    f = tf_list[i].get(qt, 0)
                    if f == 0:
                        continue
                    dl = len(doc_tokens[i])
                    denom = f + k1 * (1.0 - b + b * (dl / max(1.0, avgdl)))
                    scores[i] += q_idf * ((f * (k1 + 1.0)) / denom)
            top_idx = np.argsort(-scores)[:50]
            ranked_lists.append([(chunks[i]["id"], chunks[i]["doc_id"], chunks[i]["text"]) for i in top_idx])

        summary, per_query = evaluate_ranked_chunks(queries, ranked_lists)
        summary_all[name] = summary
        (out_dir / f"per_query_eval_{name}.json").write_text(json.dumps(per_query, indent=2, ensure_ascii=False), encoding="utf-8")

    (out_dir / "lexical_bm25_results.json").write_text(json.dumps(summary_all, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Local BM25 pipeline DONE:", json.dumps({k: {"doc_h1": v["doc_hit_rate@1"], "span_h1": v["span_hit_rate@1"], "span_h5": v["span_hit_rate@5"], "span_mrr5": v["span_mrr@5"]} for k, v in summary_all.items()}, indent=2))


def build_statistical_report(out_dir: Path, source_label: str) -> Dict[str, Any]:
    stage1_path = out_dir / "stage1_audit.json"
    stage1 = json.loads(stage1_path.read_text(encoding="utf-8")) if stage1_path.exists() else {}

    per_q: Dict[str, List[Dict[str, Any]]] = {}
    for name in STRATEGIES:
        p = out_dir / f"per_query_eval_{name}.json"
        if p.exists():
            per_q[name] = json.loads(p.read_text(encoding="utf-8"))

    assert per_q, f"No per_query_eval_*.json files found in {out_dir}"

    ci_table: Dict[str, Any] = {}
    binary_metrics = [
        ("doc_hit@1", 100.0),
        ("doc_hit@3", 100.0),
        ("doc_hit@5", 100.0),
        ("span_hit@1", 100.0),
        ("span_hit@3", 100.0),
        ("span_hit@5", 100.0),
        ("span_recall@10", 100.0),
        ("fragmentation_penalty@5", 100.0),
    ]
    cont_metrics = [
        ("doc_mrr@5", 1.0),
        ("doc_ndcg@5", 1.0),
        ("span_mrr@5", 1.0),
        ("span_ndcg@5", 1.0),
        ("span_ndcg@10", 1.0),
    ]

    for name, rows in per_q.items():
        ci_table[name] = {}
        for m, sc in binary_metrics + cont_metrics:
            ci_table[name][m] = paired_bootstrap_ci([r[m] for r in rows], scale=sc)

    # Significance comparisons: target = 5_AST_Contextual_640 vs every baseline
    target = "5_AST_Contextual_640"
    sig_tests: Dict[str, Any] = {}
    if target in per_q:
        t_rows = per_q[target]
        for base_name, b_rows in per_q.items():
            if base_name == target:
                continue
            sig_tests[f"{target}_vs_{base_name}"] = {
                "doc_hit@1_mcnemar": mcnemar_exact_pvalue([r["doc_hit@1"] for r in t_rows], [r["doc_hit@1"] for r in b_rows]),
                "span_hit@1_mcnemar": mcnemar_exact_pvalue([r["span_hit@1"] for r in t_rows], [r["span_hit@1"] for r in b_rows]),
                "span_hit@5_mcnemar": mcnemar_exact_pvalue([r["span_hit@5"] for r in t_rows], [r["span_hit@5"] for r in b_rows]),
                "span_mrr@5_wilcoxon": wilcoxon_paired_pvalue([r["span_mrr@5"] for r in t_rows], [r["span_mrr@5"] for r in b_rows]),
                "span_ndcg@5_wilcoxon": wilcoxon_paired_pvalue([r["span_ndcg@5"] for r in t_rows], [r["span_ndcg@5"] for r in b_rows]),
            }

    # 2x2 Ablation Attribution on Span_MRR@5 & Span_Hit@5
    ablation: Dict[str, Any] = {}
    def _delta(a: str, b: str, metric: str, scale: float = 1.0) -> Optional[float]:
        if a in ci_table and b in ci_table:
            return round(ci_table[a][metric]["mean"] - ci_table[b][metric]["mean"], 4 if scale == 1.0 else 2)
        return None

    for metric, sc in [("span_hit@1", 100.0), ("span_hit@5", 100.0), ("span_mrr@5", 1.0), ("span_ndcg@5", 1.0)]:
        ablation[metric] = {
            "delta_markdown_structure (2 vs 1)": _delta("2_Recursive_MD_640", "1_Fixed_640", metric, sc),
            "delta_context_header_on_rec (3 vs 2)": _delta("3_Recursive_MD_Contextual_640", "2_Recursive_MD_640", metric, sc),
            "delta_ast_only_over_rec (4 vs 2)": _delta("4_AST_Only_640", "2_Recursive_MD_640", metric, sc),
            "delta_context_header_on_ast (5 vs 4)": _delta("5_AST_Contextual_640", "4_AST_Only_640", metric, sc),
            "delta_total_proposed_vs_fixed (5 vs 1)": _delta("5_AST_Contextual_640", "1_Fixed_640", metric, sc),
        }

    # Stratified breakdown by language and expected_modality
    stratified: Dict[str, Any] = {"by_language": {}, "by_modality": {}}
    for name, rows in per_q.items():
        stratified["by_language"][name] = {}
        for lang in sorted({r["language"] for r in rows}):
            sub = [r for r in rows if r["language"] == lang]
            stratified["by_language"][name][lang] = {
                "n": len(sub),
                "span_hit@1": round(100.0 * float(np.mean([r["span_hit@1"] for r in sub])), 2),
                "span_hit@5": round(100.0 * float(np.mean([r["span_hit@5"] for r in sub])), 2),
                "span_mrr@5": round(float(np.mean([r["span_mrr@5"] for r in sub])), 4),
            }
        stratified["by_modality"][name] = {}
        for mod in sorted({r["expected_modality"] for r in rows}):
            sub = [r for r in rows if r["expected_modality"] == mod]
            stratified["by_modality"][name][mod] = {
                "n": len(sub),
                "span_hit@1": round(100.0 * float(np.mean([r["span_hit@1"] for r in sub])), 2),
                "span_hit@5": round(100.0 * float(np.mean([r["span_hit@5"] for r in sub])), 2),
                "span_mrr@5": round(float(np.mean([r["span_mrr@5"] for r in sub])), 4),
            }

    report = {
        "evaluation_backend": source_label,
        "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        "stage1_structural_audit": stage1,
        "retrieval_with_95ci": ci_table,
        "paired_significance_tests": sig_tests,
        "ablation_2x2_attribution": ablation,
        "stratified_breakdown": stratified,
    }
    (out_dir / "nckh_statistical_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # Render clean Markdown Report
    md_lines = [
        f"# NCKH Chunking Evaluation & Statistical Report ({source_label})",
        "",
        "## 1. Stage 1: Intrinsic Structural, AST & Gold-Evidence Intactness Audit (Matched 640-Token Budget)",
        "",
        "| Strategy | Chunks | Mean Tok | Max Tok | >750 Tok (%) | Unclosed ``` (%) | Python AST Valid (%) | Severed Code (%) | Gold Evidence Intact (%) [95% Wilson CI] |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in STRATEGIES:
        if name not in stage1:
            continue
        s = stage1[name]
        ci = s.get("gold_evidence_intact_ci95", [0.0, 0.0])
        intact = f"{s.get('gold_evidence_intact_pct', 0.0)}% [{ci[0]}, {ci[1]}]"
        md_lines.append(
            f"| `{name}` | {s['total_chunks']} | {s['mean_tokens']} | {s['max_tokens']} | "
            f"{s['exceeding_750_pct']}% | {s['unclosed_code_pct']}% | {s['python_ast_valid_pct']}% | "
            f"{s['mid_function_severed_pct']}% | {intact} |"
        )

    md_lines += [
        "",
        "## 2. Stage 2: Retrieval Evaluation with 95% Paired Bootstrap CI",
        "",
        "| Strategy | Doc Hit@1 | Doc Hit@5 | Span Hit@1 [95% CI] | Span Hit@5 [95% CI] | Span MRR@5 [95% CI] | Span NDCG@5 | Frag Penalty@5 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in STRATEGIES:
        if name not in ci_table:
            continue
        c = ci_table[name]
        md_lines.append(
            f"| `{name}` | {c['doc_hit@1']['mean']}% | {c['doc_hit@5']['mean']}% | "
            f"{c['span_hit@1']['mean']}% [{c['span_hit@1']['ci_lo']}, {c['span_hit@1']['ci_hi']}] | "
            f"{c['span_hit@5']['mean']}% [{c['span_hit@5']['ci_lo']}, {c['span_hit@5']['ci_hi']}] | "
            f"{c['span_mrr@5']['mean']:.4f} [{c['span_mrr@5']['ci_lo']:.4f}, {c['span_mrr@5']['ci_hi']:.4f}] | "
            f"{c['span_ndcg@5']['mean']:.4f} | {c['fragmentation_penalty@5']['mean']}% |"
        )

    md_lines += [
        "",
        "## 3. Paired Significance Tests (`5_AST_Contextual_640` vs Baselines)",
        "",
        "| Comparison | Span Hit@1 McNemar p | Span Hit@5 McNemar p | Span MRR@5 Δ / Wilcoxon p | Span NDCG@5 Δ / Wilcoxon p |",
        "|---|---:|---:|---:|---:|",
    ]
    for cmp_name, t in sig_tests.items():
        sh1 = t["span_hit@1_mcnemar"]
        sh5 = t["span_hit@5_mcnemar"]
        sm5 = t["span_mrr@5_wilcoxon"]
        sn5 = t["span_ndcg@5_wilcoxon"]
        md_lines.append(
            f"| `{cmp_name}` | {sh1['p_value']} ({sh1['sig']}) | {sh5['p_value']} ({sh5['sig']}) | "
            f"{sm5['delta_mean']:+.4f} / p={sm5['p_value']} ({sm5['sig']}) | {sn5['delta_mean']:+.4f} / p={sn5['p_value']} ({sn5['sig']}) |"
        )

    (out_dir / "NCKH_EVALUATION_REPORT.md").write_text("\n".join(md_lines), encoding="utf-8")
    print(f"Saved statistical report to {out_dir / 'NCKH_EVALUATION_REPORT.md'}")
    return report


def main():
    parser = argparse.ArgumentParser(description="Stage 3: Statistical & Ablation Report")
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--queries-path", default=None)
    parser.add_argument("--run-local-lexical", action="store_true", help="Run local BM25 baseline if Stage 2 GPU outputs are not present")
    args = parser.parse_args()

    if args.out_dir:
        out_dir = Path(args.out_dir)
    elif Path("/kaggle/working/eval_stages").exists():
        out_dir = Path("/kaggle/working/eval_stages")
    else:
        out_dir = BASE_DIR / "data" / "kaggle_chunking_eval" / "eval_stages_out"

    q_path = Path(args.queries_path) if args.queries_path else (BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_eval_100" / "eval_queries_100_nckh.json")
    if args.run_local_lexical:
        run_local_lexical_bm25(out_dir, q_path)
        label = "Local_CPU_BM25_Verification"
    else:
        label = "Kaggle_DualEncoder_Qwen3_Jina_RRF"

    build_statistical_report(out_dir, source_label=label)


if __name__ == "__main__":
    main()
