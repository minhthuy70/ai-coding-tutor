# -*- coding: utf-8 -*-
"""Shared lightweight evaluation metrics (no torch/scipy dependency)."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Tuple

import numpy as np

STRATEGIES = [
    "1_Fixed_640",
    "2_Recursive_MD_640",
    "3_Recursive_MD_Contextual_640",
    "4_AST_Only_640",
    "5_AST_Contextual_640",
]

RE_CONTEXT_PREFIX = re.compile(
    r"^[ \t]*>[ \t]*\[(?:Ngữ cảnh|Tài liệu|Context):[^\n]*\](?:[ \t]*\r?\n)*",
    re.IGNORECASE,
)


def norm_ws(text: str) -> str:
    body = RE_CONTEXT_PREFIX.sub("", text)
    return re.sub(r"\s+", " ", body).strip()


def compute_ndcg(relevances: List[float], k: int, total_relevant: int = 1) -> float:
    rel_k = relevances[:k]
    dcg = sum(r / math.log2(idx + 2) for idx, r in enumerate(rel_k))
    ideal_len = min(k, max(1, total_relevant))
    idcg = sum(1.0 / math.log2(idx + 2) for idx in range(ideal_len))
    return dcg / idcg if idcg > 0 else 0.0


def evaluate_ranked_chunks(
    queries: List[Dict[str, Any]],
    ranked_lists: List[List[Tuple[str, str, str]]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """
    Evaluate retrieval given per-query ranked list of (chunk_id, doc_id, chunk_text).
    Computes BOTH deduplicated document-level metrics AND verbatim gold-evidence span metrics.
    """
    per_query: List[Dict[str, Any]] = []
    for qi, q in enumerate(queries):
        exp_docs = set(q.get("expected_doc_ids", []))
        ev = q.get("gold_evidence", "").strip()
        norm_ev = re.sub(r"\s+", " ", ev).strip() if ev else ""
        ranked = ranked_lists[qi]

        dedup_docs: List[str] = []
        seen_docs = set()
        for _, did, _ in ranked:
            if did not in seen_docs:
                seen_docs.add(did)
                dedup_docs.append(did)

        doc_rels = [1.0 if d in exp_docs else 0.0 for d in dedup_docs]
        doc_h1 = 1.0 if len(dedup_docs) >= 1 and dedup_docs[0] in exp_docs else 0.0
        doc_h3 = 1.0 if any(d in exp_docs for d in dedup_docs[:3]) else 0.0
        doc_h5 = 1.0 if any(d in exp_docs for d in dedup_docs[:5]) else 0.0
        doc_r10 = 1.0 if any(d in exp_docs for d in dedup_docs[:10]) else 0.0
        doc_mrr5 = next((1.0 / r for r, d in enumerate(dedup_docs[:5], 1) if d in exp_docs), 0.0)
        doc_ndcg5 = compute_ndcg(doc_rels, 5, total_relevant=len(exp_docs))

        span_rels: List[float] = []
        for _, did, ctext in ranked:
            if did in exp_docs and norm_ev and norm_ev in norm_ws(ctext):
                span_rels.append(1.0)
            else:
                span_rels.append(0.0)

        span_h1 = 1.0 if span_rels[:1] and span_rels[0] > 0 else 0.0
        span_h3 = 1.0 if any(r > 0 for r in span_rels[:3]) else 0.0
        span_h5 = 1.0 if any(r > 0 for r in span_rels[:5]) else 0.0
        span_r10 = 1.0 if any(r > 0 for r in span_rels[:10]) else 0.0
        span_r20 = 1.0 if any(r > 0 for r in span_rels[:20]) else 0.0
        span_mrr5 = next((1.0 / r for r, rel in enumerate(span_rels[:5], 1) if rel > 0), 0.0)
        span_ndcg5 = compute_ndcg(span_rels, 5, total_relevant=1)
        span_ndcg10 = compute_ndcg(span_rels, 10, total_relevant=1)
        frag_penalty = 1.0 if (doc_h5 > 0 and span_h5 == 0.0) else 0.0

        per_query.append({
            "id": q.get("id", f"q_{qi}"),
            "language": q.get("language", "unknown"),
            "expected_modality": q.get("expected_modality", "unknown"),
            "category": q.get("category", "unknown"),
            "doc_hit@1": doc_h1,
            "doc_hit@3": doc_h3,
            "doc_hit@5": doc_h5,
            "doc_recall@10": doc_r10,
            "doc_mrr@5": doc_mrr5,
            "doc_ndcg@5": doc_ndcg5,
            "span_hit@1": span_h1,
            "span_hit@3": span_h3,
            "span_hit@5": span_h5,
            "span_recall@10": span_r10,
            "span_recall@20": span_r20,
            "span_mrr@5": span_mrr5,
            "span_ndcg@5": span_ndcg5,
            "span_ndcg@10": span_ndcg10,
            "fragmentation_penalty@5": frag_penalty,
        })

    def _avg(key: str, scale: float = 1.0) -> float:
        vals = [r[key] for r in per_query]
        return round(scale * float(np.mean(vals)), 4 if scale == 1.0 else 2) if vals else 0.0

    summary = {
        "num_queries": len(per_query),
        "doc_hit_rate@1": _avg("doc_hit@1", 100.0),
        "doc_hit_rate@3": _avg("doc_hit@3", 100.0),
        "doc_hit_rate@5": _avg("doc_hit@5", 100.0),
        "doc_recall@10": _avg("doc_recall@10", 100.0),
        "doc_mrr@5": _avg("doc_mrr@5", 1.0),
        "doc_ndcg@5": _avg("doc_ndcg@5", 1.0),
        "span_hit_rate@1": _avg("span_hit@1", 100.0),
        "span_hit_rate@3": _avg("span_hit@3", 100.0),
        "span_hit_rate@5": _avg("span_hit@5", 100.0),
        "span_recall@10": _avg("span_recall@10", 100.0),
        "span_recall@20": _avg("span_recall@20", 100.0),
        "span_mrr@5": _avg("span_mrr@5", 1.0),
        "span_ndcg@5": _avg("span_ndcg@5", 1.0),
        "span_ndcg@10": _avg("span_ndcg@10", 1.0),
        "fragmentation_penalty@5_pct": _avg("fragmentation_penalty@5", 100.0),
    }
    return summary, per_query
