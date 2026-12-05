# -*- coding: utf-8 -*-
"""
Stage 3 Deep Vector Space, ChromaDB & Runtime Consistency Audit Engine (70,900 Records)
=======================================================================================
Implements all Stage 3 SOP requirements (QUY_TRINH_DANH_GIA_TAP_DU_LIEU.md) and uncovers
production runtime blind spots in ChromaDB, RAGService, and Knowledge Ingestion:
  3.1. Vector Index & Storage Integrity (qwen3_text 47,291, jina_code 21,654, book_images 1,955):
       - Exact dimension parity (1024 / 768 / 1024), zero NaN/Inf/zero-norm vectors
       - 100% L2 normalization compliance (||v||_2 in [0.999, 1.001]) & HNSW cosine metric
       - Isotropy / representation collapse diagnostic & cross-collection ID parity vs JSON
       - Sanity Self-Query Test (sampled stored vectors -> Rank 1 / distance ~ 0.0 recall & latency)
  3.2. Runtime-Offline Vector Space Consistency Audit:
       - Quantifies geometric orthogonality and Top-5 retrieval collapse between offline
         Qwen3/Jina transformer vectors (benchmark_36q_query_embeddings.json) vs runtime MD5
         random Gaussian projections (RAGService.generate_dense_embedding)
       - Audits RAGService math bugs (similarity = 1 - dist/2 >= 0.40 passing orthogonal noise,
         cache substring hijack, coll_code missing metadata filter, chitchat passthrough)
       - Compares book_images Keyword '$contains' vs 1024-dim Dense Qwen3 Vector retrieval
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import inspect
import json
import random
import re
import sys
import time
import types
import warnings
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from unittest.mock import MagicMock

import numpy as np

# Suppress harmless opentelemetry gRPC version runtime warnings
warnings.filterwarnings("ignore", category=RuntimeWarning, module="opentelemetry")

# Safe telemetry fallback for Windows Smart App Control on Python 3.11
if "grpc" not in sys.modules:
    try:
        import grpc  # noqa: F401
    except (ImportError, OSError):
        dummy_grpc = MagicMock()
        dummy_grpc.__version__ = "1.85.3"
        sys.modules["grpc"] = dummy_grpc
        sys.modules["grpc._compression"] = dummy_grpc
        sys.modules["grpc._cython"] = dummy_grpc
        sys.modules["grpc._cython.cygrpc"] = dummy_grpc

import chromadb  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = BASE_DIR / "backend"
for _p in (str(BASE_DIR), str(BACKEND_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Avoid triggering backend/app/services/__init__.py (which imports google.generativeai/grpc_status)
if "app" not in sys.modules:
    _app_pkg = types.ModuleType("app")
    _app_pkg.__path__ = [str(BACKEND_DIR / "app")]
    sys.modules["app"] = _app_pkg
if "app.services" not in sys.modules:
    _svc_pkg = types.ModuleType("app.services")
    _svc_pkg.__path__ = [str(BACKEND_DIR / "app" / "services")]
    sys.modules["app.services"] = _svc_pkg

from app.services.rag_service import RAGService, extract_keywords  # noqa: E402
from scripts.preprocessing.evaluate_stage1 import wilson_ci  # noqa: E402

CHROMA_DIR = BASE_DIR / "data" / "09_chromadb"
ALL_CHUNKS_PATH = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "all_chunks.json"
IMAGE_CHUNKS_PATH = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "image_chunks.json"
BENCHMARK_EMBS_PATH = BASE_DIR / "data" / "04_benchmark" / "benchmark_36q_query_embeddings.json"
KNOWLEDGE_ROUTER_PATH = BACKEND_DIR / "app" / "routers" / "knowledge.py"
STAGE1_REPORT_PATH = BASE_DIR / "reports" / "stage1_evaluation_report.json"
REPORTS_DIR = BASE_DIR / "reports"


def _cosine_sim(a: Sequence[float], b: Sequence[float]) -> float:
    va = np.asarray(a, dtype=np.float64)
    vb = np.asarray(b, dtype=np.float64)
    na = float(np.linalg.norm(va))
    nb = float(np.linalg.norm(vb))
    if na < 1e-12 or nb < 1e-12:
        return 0.0
    return float(np.dot(va, vb) / (na * nb))


class _StreamingExactTopK:
    """Exact O(N) brute-force cosine Top-K tracker run in parallel with batch streaming."""

    def __init__(self, signal_queries: Dict[str, List[float]], null_queries: Dict[str, List[float]], expected_dim: int, top_k: int = 10):
        self.expected_dim = expected_dim
        self.top_k = top_k
        self.sig_keys: List[str] = []
        self.null_keys: List[str] = []
        vecs: List[np.ndarray] = []

        for qk, qv in (signal_queries or {}).items():
            arr = np.asarray(qv, dtype=np.float32)
            if arr.ndim == 1 and len(arr) == expected_dim:
                nrm = float(np.linalg.norm(arr))
                if nrm > 1e-9:
                    self.sig_keys.append(qk)
                    vecs.append(arr / nrm)
        for qk, qv in (null_queries or {}).items():
            arr = np.asarray(qv, dtype=np.float32)
            if arr.ndim == 1 and len(arr) == expected_dim:
                nrm = float(np.linalg.norm(arr))
                if nrm > 1e-9:
                    self.null_keys.append(qk)
                    vecs.append(arr / nrm)

        self.all_keys = self.sig_keys + self.null_keys
        self.q_vecs = vecs
        self.q_mat = np.vstack(vecs).astype(np.float32) if vecs else None
        # Store sorted descending list of (sim, cid) of size <= top_k per query column
        self.heaps: List[List[Tuple[float, str]]] = [[] for _ in self.all_keys]

    @property
    def active(self) -> bool:
        return self.q_mat is not None and len(self.all_keys) > 0

    def update_batch(self, valid_ids: List[str], valid_arr: np.ndarray, norms: np.ndarray) -> None:
        if not self.active or valid_arr.shape[0] == 0 or valid_arr.shape[1] != self.expected_dim:
            return
        safe_norms = np.where(norms < 1e-9, 1.0, norms).astype(np.float32)
        unit_b = (valid_arr / safe_norms[:, None]).astype(np.float32)
        sims = unit_b @ self.q_mat.T  # shape (B, M)
        k_keep = min(self.top_k, valid_arr.shape[0])
        for j in range(len(self.all_keys)):
            col = sims[:, j]
            if valid_arr.shape[0] <= k_keep:
                top_idx = np.arange(valid_arr.shape[0])
            else:
                top_idx = np.argpartition(col, -k_keep)[-k_keep:]
            cand = self.heaps[j] + [(float(col[idx]), valid_ids[idx]) for idx in top_idx]
            cand.sort(key=lambda x: (-x[0], x[1]))
            self.heaps[j] = cand[: self.top_k]


def _compute_signal_null_calibration(sig_top1: List[float], null_top1: List[float]) -> Dict[str, Any]:
    """Compute ROC-AUC, Cohen's d, and empirical F1-optimal cosine cutoff separating signal vs null top-1 sims."""
    if not sig_top1 or not null_top1:
        return {
            "roc_auc_signal_vs_null": 0.0,
            "cohens_d_signal_vs_null": 0.0,
            "optimal_cos_threshold_f1": 0.0,
            "optimal_cos_f1_score": 0.0,
            "signal_top1_cos_stats": {},
            "null_top1_cos_stats": {},
        }
    wins = 0.0
    for s in sig_top1:
        for n in null_top1:
            if s > n:
                wins += 1.0
            elif s == n:
                wins += 0.5
    roc_auc = wins / (len(sig_top1) * len(null_top1))

    s_arr = np.asarray(sig_top1, dtype=np.float64)
    n_arr = np.asarray(null_top1, dtype=np.float64)
    s_var = float(np.var(s_arr, ddof=1)) if len(s_arr) > 1 else 0.0
    n_var = float(np.var(n_arr, ddof=1)) if len(n_arr) > 1 else 0.0
    pooled_std = float(np.sqrt(max(1e-12, 0.5 * (s_var + n_var))))
    cohens_d = (float(s_arr.mean()) - float(n_arr.mean())) / pooled_std

    cands = sorted(set(sig_top1 + null_top1))
    mids = [0.5 * (cands[i] + cands[i + 1]) for i in range(len(cands) - 1)] + [float(cands[-1]) + 1e-4]
    best_th, best_f1 = 0.5, -1.0
    for th in mids:
        tp = int(np.sum(s_arr >= th))
        fp = int(np.sum(n_arr >= th))
        fn = int(np.sum(s_arr < th))
        denom = (2 * tp + fp + fn)
        f1 = (2.0 * tp / denom) if denom > 0 else 0.0
        if f1 > best_f1 or (f1 == best_f1 and th > best_th):
            best_f1 = f1
            best_th = float(th)

    return {
        "roc_auc_signal_vs_null": round(roc_auc, 4),
        "cohens_d_signal_vs_null": round(cohens_d, 3),
        "optimal_cos_threshold_f1": round(best_th, 4),
        "optimal_cos_f1_score": round(best_f1, 4),
        "signal_top1_cos_stats": {
            "min": round(float(s_arr.min()), 4),
            "p10": round(float(np.percentile(s_arr, 10)), 4),
            "median": round(float(np.percentile(s_arr, 50)), 4),
            "max": round(float(s_arr.max()), 4),
        },
        "null_top1_cos_stats": {
            "mean": round(float(n_arr.mean()), 4),
            "p95": round(float(np.percentile(n_arr, 95)), 4),
            "p99": round(float(np.percentile(n_arr, 99)), 4),
            "max": round(float(n_arr.max()), 4),
        },
    }


def _evaluate_ann_recall_against_tracker(collection: Any, tracker: _StreamingExactTopK) -> Dict[str, Any]:
    """Compare ChromaDB HNSW ANN .query() results against Exact Brute-Force Top-K from streaming pass."""
    n_sig = len(tracker.sig_keys)
    recalls_5: List[float] = []
    recalls_10: List[float] = []
    dist_errors: List[float] = []

    for j in range(n_sig):
        exact_top = tracker.heaps[j]
        if not exact_top:
            continue
        k_eval = min(tracker.top_k, len(exact_top))
        qvec = tracker.q_vecs[j].tolist()
        res = collection.query(query_embeddings=[qvec], n_results=k_eval, include=["distances"])
        h_ids = (res.get("ids") or [[]])[0]
        h_dists = (res.get("distances") or [[]])[0]

        for k_sub, acc in ((min(5, k_eval), recalls_5), (min(10, k_eval), recalls_10)):
            if k_sub == 0:
                continue
            exact_sub_ids = {cid for _, cid in exact_top[:k_sub]}
            cutoff_sim = exact_top[k_sub - 1][0]
            hits = 0
            for hid, hdist in zip(h_ids[:k_sub], h_dists[:k_sub]):
                hsim = 1.0 - float(hdist)
                if hid in exact_sub_ids or abs(hsim - cutoff_sim) <= 1e-4 or hsim >= cutoff_sim - 1e-4:
                    hits += 1
            acc.append(min(1.0, hits / k_sub))

        if h_dists:
            exact_d1 = 1.0 - exact_top[0][0]
            dist_errors.append(abs(float(h_dists[0]) - exact_d1))

    sig_top1 = [tracker.heaps[j][0][0] for j in range(n_sig) if tracker.heaps[j]]
    null_top1 = [tracker.heaps[n_sig + j][0][0] for j in range(len(tracker.null_keys)) if tracker.heaps[n_sig + j]]
    calib = _compute_signal_null_calibration(sig_top1, null_top1)

    return {
        "ann_queries_evaluated": n_sig,
        "hnsw_ann_recall_at_5_pct": round(100.0 * float(np.mean(recalls_5)), 2) if recalls_5 else 0.0,
        "hnsw_ann_recall_at_10_pct": round(100.0 * float(np.mean(recalls_10)), 2) if recalls_10 else 0.0,
        "hnsw_mean_top1_dist_error": round(float(np.mean(dist_errors)), 6) if dist_errors else 0.0,
        **calib,
    }


def audit_hnsw_ann_recall_and_calibration(
    collection: Any,
    expected_dim: int,
    signal_queries: Dict[str, List[float]],
    null_queries: Optional[Dict[str, List[float]]] = None,
    top_k: int = 10,
    batch_size: int = 5000,
) -> Dict[str, Any]:
    """Standalone helper: stream vectors to compute exact brute-force Top-K vs HNSW ANN recall & ROC calibration."""
    total = int(collection.count())
    tracker = _StreamingExactTopK(signal_queries, null_queries or {}, expected_dim=expected_dim, top_k=top_k)
    if total == 0 or not tracker.active:
        return {"ann_queries_evaluated": 0}
    for offset in range(0, total, batch_size):
        batch = collection.get(limit=batch_size, offset=offset, include=["embeddings"])
        b_ids = batch.get("ids") or []
        b_embs = batch.get("embeddings")
        if not b_ids or b_embs is None:
            break
        try:
            arr = np.asarray(b_embs, dtype=np.float32)
        except ValueError:
            continue
        if arr.ndim == 2 and arr.shape[1] == expected_dim:
            valid = ~(np.isnan(arr).any(axis=1) | np.isinf(arr).any(axis=1))
            if np.any(valid):
                v_arr = arr[valid]
                v_ids = [b_ids[i] for i in np.flatnonzero(valid)]
                tracker.update_batch(v_ids, v_arr, np.linalg.norm(v_arr, axis=1))
    return _evaluate_ann_recall_against_tracker(collection, tracker)


def audit_collection_vector_integrity(
    collection: Any,
    expected_dim: int,
    expected_count: Optional[int] = None,
    batch_size: int = 5000,
    self_query_n: int = 20,
    seed: int = 2026,
    exact_signal_queries: Optional[Dict[str, List[float]]] = None,
    exact_null_queries: Optional[Dict[str, List[float]]] = None,
    ann_top_k: int = 10,
) -> Dict[str, Any]:
    """
    Stream every vector in a ChromaDB collection to audit:
      - Exact record count and dimension parity
      - NaN / Inf / zero-norm counts
      - L2 normalization bounds ([0.999, 1.001])
      - Pairwise isotropy over up to 200 unit vectors
      - HNSW Self-Query recall (Rank 1 exact ID, dist < 1e-4 tie rate, latency)
    """
    total = int(collection.count())
    col_meta = getattr(collection, "metadata", None) or {}
    hnsw_space = str(col_meta.get("hnsw:space", "unknown"))

    all_ids: List[str] = []
    dim_mismatches = 0
    nan_vectors = 0
    inf_vectors = 0
    zero_norm_vectors = 0
    unnormalized_vectors = 0
    norms_acc: List[np.ndarray] = []
    sample_pool_vecs: List[np.ndarray] = []
    sample_pool_ids: List[str] = []

    rng = random.Random(seed)
    iso_target = 400
    tracker = _StreamingExactTopK(
        exact_signal_queries or {},
        exact_null_queries or {},
        expected_dim=expected_dim,
        top_k=ann_top_k,
    )

    # Try indexed ID-slice fetching (O(1) per batch in ChromaDB instead of SQL OFFSET scans)
    try:
        id_only = collection.get(include=[])
        prefetched_ids = id_only.get("ids") if isinstance(id_only, dict) else None
    except Exception:
        prefetched_ids = None

    use_id_batches = isinstance(prefetched_ids, list) and len(prefetched_ids) == total and total > 0
    for offset in range(0, total, batch_size):
        if use_id_batches:
            batch = collection.get(ids=prefetched_ids[offset : offset + batch_size], include=["embeddings"])
        else:
            batch = collection.get(limit=batch_size, offset=offset, include=["embeddings"])
        b_ids = batch.get("ids") or []
        b_embs = batch.get("embeddings")
        if b_embs is None or len(b_embs) == 0:
            break
        all_ids.extend(b_ids)

        try:
            arr = np.asarray(b_embs, dtype=np.float32)
        except ValueError:
            arr = None

        if arr is not None and arr.ndim == 2:
            if arr.shape[1] != expected_dim:
                dim_mismatches += arr.shape[0]
            nan_mask = np.isnan(arr).any(axis=1)
            inf_mask = np.isinf(arr).any(axis=1)
            nan_vectors += int(np.sum(nan_mask))
            inf_vectors += int(np.sum(inf_mask))

            valid_mask = ~(nan_mask | inf_mask)
            if np.any(valid_mask):
                valid_arr = arr[valid_mask]
                norms = np.linalg.norm(valid_arr, axis=1)
                norms_acc.append(norms)
                zero_norm_vectors += int(np.sum(norms < 1e-6))
                unnormalized_vectors += int(np.sum((norms < 0.999) | (norms > 1.001)))

                if tracker.active and arr.shape[1] == expected_dim:
                    v_ids_batch = b_ids if bool(np.all(valid_mask)) else [b_ids[i] for i in np.flatnonzero(valid_mask)]
                    tracker.update_batch(v_ids_batch, valid_arr, norms)

                if len(sample_pool_vecs) < iso_target and arr.shape[1] == expected_dim:
                    valid_indices = np.flatnonzero(valid_mask)
                    take_n = min(len(valid_indices), max(5, iso_target // max(1, (total + batch_size - 1) // batch_size)))
                    chosen = rng.sample(list(valid_indices), min(take_n, len(valid_indices)))
                    for idx_c in chosen:
                        sample_pool_ids.append(b_ids[idx_c])
                        sample_pool_vecs.append(arr[idx_c].astype(np.float64))
        else:
            # Ragged batch fallback (mixed dimensions inside same collection)
            for cid, vec in zip(b_ids, b_embs):
                v = np.asarray(vec, dtype=np.float64)
                if v.ndim != 1 or len(v) != expected_dim:
                    dim_mismatches += 1
                    continue
                if np.isnan(v).any():
                    nan_vectors += 1
                    continue
                if np.isinf(v).any():
                    inf_vectors += 1
                    continue
                nrm = float(np.linalg.norm(v))
                norms_acc.append(np.array([nrm], dtype=np.float32))
                if nrm < 1e-6:
                    zero_norm_vectors += 1
                if nrm < 0.999 or nrm > 1.001:
                    unnormalized_vectors += 1
                if len(sample_pool_vecs) < iso_target:
                    sample_pool_ids.append(cid)
                    sample_pool_vecs.append(v)

    if norms_acc:
        all_norms = np.concatenate(norms_acc)
        norm_stats = {
            "min": round(float(all_norms.min()), 6),
            "p5": round(float(np.percentile(all_norms, 5)), 6),
            "median": round(float(np.percentile(all_norms, 50)), 6),
            "mean": round(float(all_norms.mean()), 6),
            "max": round(float(all_norms.max()), 6),
        }
    else:
        norm_stats = {"min": 0.0, "p5": 0.0, "median": 0.0, "mean": 0.0, "max": 0.0}

    # Isotropy & Spectral SVD Effective Dimensionality across sampled unit vectors
    iso_mean_cos = 0.0
    iso_mean_abs_cos = 0.0
    eff_part_ratio = 0.0
    top1_pca_var_pct = 0.0
    dims_90pct_var = 0
    if len(sample_pool_vecs) >= 4:
        mat = np.vstack(sample_pool_vecs)
        row_norms = np.linalg.norm(mat, axis=1, keepdims=True)
        row_norms = np.where(row_norms < 1e-12, 1.0, row_norms)
        unit_mat = mat / row_norms
        gram = unit_mat @ unit_mat.T
        tri_u = gram[np.triu_indices(len(unit_mat), k=1)]
        iso_mean_cos = round(float(np.mean(tri_u)), 5)
        iso_mean_abs_cos = round(float(np.mean(np.abs(tri_u))), 5)

        centered = unit_mat - unit_mat.mean(axis=0, keepdims=True)
        svals = np.linalg.svd(centered, full_matrices=False, compute_uv=False)
        eigvals = (svals ** 2)
        tot_var = float(eigvals.sum())
        if tot_var > 1e-12:
            probs = eigvals / tot_var
            eff_part_ratio = round(float(1.0 / np.sum(probs ** 2)), 2)
            top1_pca_var_pct = round(float(probs[0]) * 100.0, 2)
            cum_var = np.cumsum(probs)
            dims_90pct_var = int(np.searchsorted(cum_var, 0.90) + 1)

    # Sanity Self-Query Test
    sq_indices = rng.sample(range(len(sample_pool_vecs)), min(self_query_n, len(sample_pool_vecs))) if sample_pool_vecs else []
    rank1_exact = 0
    rank1_zero_dist = 0
    top5_exact_or_zero_tie = 0
    sq_latencies_ms: List[float] = []
    sq_misses: List[Dict[str, Any]] = []

    for s_idx in sq_indices:
        qid = sample_pool_ids[s_idx]
        qvec = sample_pool_vecs[s_idx].tolist()
        t0 = time.perf_counter()
        res = collection.query(query_embeddings=[qvec], n_results=min(5, max(1, total)), include=["distances"])
        sq_latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        r_ids = (res.get("ids") or [[]])[0]
        r_dists = (res.get("distances") or [[]])[0]
        top1_id = r_ids[0] if r_ids else ""
        top1_dist = float(r_dists[0]) if r_dists else 999.0

        if top1_id == qid:
            rank1_exact += 1
        if top1_dist < 1e-4:
            rank1_zero_dist += 1
        in_top5 = qid in r_ids
        if in_top5 or top1_dist < 1e-4:
            top5_exact_or_zero_tie += 1
        if top1_id != qid and len(sq_misses) < 5:
            sq_misses.append({
                "chunk_id": qid,
                "returned_top1_id": top1_id,
                "top1_dist": round(top1_dist, 6),
                "exact_in_top5": in_top5,
            })

    ann_cal = _evaluate_ann_recall_against_tracker(collection, tracker) if tracker.active else {"ann_queries_evaluated": 0}
    sq_checked = len(sq_indices)
    return {
        "collection_name": getattr(collection, "name", "unknown"),
        "count": total,
        "expected_count": expected_count,
        "count_matches_expected": (expected_count is None or total == expected_count),
        "expected_dim": expected_dim,
        "hnsw_space": hnsw_space,
        "dim_mismatch_count": dim_mismatches,
        "nan_vectors_count": nan_vectors,
        "inf_vectors_count": inf_vectors,
        "zero_norm_vectors_count": zero_norm_vectors,
        "unnormalized_vectors_count": unnormalized_vectors,
        "l2_norm_stats": norm_stats,
        "isotropy_sample_size": len(sample_pool_vecs),
        "isotropy_mean_pairwise_cos": iso_mean_cos,
        "isotropy_mean_abs_pairwise_cos": iso_mean_abs_cos,
        "spectral_participation_ratio": eff_part_ratio,
        "spectral_top1_pca_variance_pct": top1_pca_var_pct,
        "spectral_dims_for_90pct_var": dims_90pct_var,
        "self_query_checked": sq_checked,
        "self_query_rank1_exact_rate_pct": round(100.0 * rank1_exact / max(1, sq_checked), 2) if sq_checked else 100.0,
        "self_query_rank1_zero_dist_rate_pct": round(100.0 * rank1_zero_dist / max(1, sq_checked), 2) if sq_checked else 100.0,
        "self_query_top5_or_tie_rate_pct": round(100.0 * top5_exact_or_zero_tie / max(1, sq_checked), 2) if sq_checked else 100.0,
        "self_query_latency_p50_ms": round(float(np.percentile(sq_latencies_ms, 50)), 2) if sq_latencies_ms else 0.0,
        "self_query_latency_p95_ms": round(float(np.percentile(sq_latencies_ms, 95)), 2) if sq_latencies_ms else 0.0,
        "self_query_non_rank1_ties_sample": sq_misses,
        **ann_cal,
        "_all_ids_set": set(all_ids),
    }


def _fuse_rrf_light(
    res_text: Dict[str, Any],
    res_code: Dict[str, Any],
    k0: int = 60,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Exact replica of RAGService._fuse_rrf scoring & similarity mapping."""
    scores: Dict[str, float] = {}
    doc_map: Dict[str, Dict[str, Any]] = {}

    for col_label, res in (("qwen3_text", res_text), ("jina_code", res_code)):
        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        for rank, (cid, doc, meta, dist) in enumerate(zip(ids, docs, metas, dists), start=1):
            scores[cid] = scores.get(cid, 0.0) + (1.0 / (k0 + rank))
            if cid not in doc_map:
                doc_map[cid] = {
                    "chunk_id": cid,
                    "content": doc or "",
                    "metadata": meta or {},
                    "best_distance": float(dist),
                    "collection": col_label,
                }
            else:
                doc_map[cid]["best_distance"] = min(doc_map[cid]["best_distance"], float(dist))

    sorted_cids = sorted(scores.keys(), key=lambda c: (-scores[c], doc_map[c]["best_distance"], c))
    out: List[Dict[str, Any]] = []
    for rank, cid in enumerate(sorted_cids[:top_k], start=1):
        it = doc_map[cid]
        cos_dist = it["best_distance"]
        similarity = max(0.0, min(1.0, 1.0 - (cos_dist / 2.0)))
        out.append({
            "rank": rank,
            "chunk_id": cid,
            "source": (it["metadata"] or {}).get("source", "unknown"),
            "best_distance": round(cos_dist, 5),
            "similarity_score": round(similarity, 4),
            "rrf_score": round(scores[cid], 5),
            "collection": it["collection"],
        })
    return out


def _load_collection_docs(coll: Any, batch_size: int = 10000) -> Optional[List[Tuple[str, str, Dict[str, Any]]]]:
    """Stream (id, document, metadata) once in row order for fast exact '$contains' checks on large DBs."""
    if coll is None:
        return None
    total = int(coll.count())
    if total <= 50:
        return None
    rows: List[Tuple[str, str, Dict[str, Any]]] = []
    for offset in range(0, total, batch_size):
        b = coll.get(limit=batch_size, offset=offset, include=["documents", "metadatas"])
        ids = b.get("ids") or []
        docs = b.get("documents") or []
        metas = b.get("metadatas") or []
        if not ids:
            break
        for cid, doc, meta in zip(ids, docs, metas):
            rows.append((cid, doc or "", meta or {}))
    return rows


def _scan_cached_contains(rows: List[Tuple[str, str, Dict[str, Any]]], kw: str, limit: int) -> Dict[str, Any]:
    r_ids, r_docs, r_metas = [], [], []
    for cid, cdoc, cm in rows:
        if kw in cdoc:
            r_ids.append(cid)
            r_docs.append(cdoc)
            r_metas.append(cm)
            if len(r_ids) >= limit:
                break
    return {"ids": r_ids, "documents": r_docs, "metadatas": r_metas}


def _lexical_fallback_search(
    coll_text: Any,
    coll_code: Any,
    query: str,
    top_k: int = 5,
    k0: int = 60,
    kw_cache: Optional[Dict[Tuple[str, str], Dict[str, Any]]] = None,
    text_rows_cache: Optional[List[Tuple[str, str, Dict[str, Any]]]] = None,
    code_rows_cache: Optional[List[Tuple[str, str, Dict[str, Any]]]] = None,
) -> List[Dict[str, Any]]:
    """Replicate the dormant keyword fallback branch in RAGService.search() (when q_vectors is None)."""
    expanded_q = RAGService.expand_query(query)
    all_kw = extract_keywords(f"{query} {expanded_q}")
    primary_keywords = [kw for kw in all_kw if len(kw) >= 3][:6]
    contains_op = chr(36) + "contains"

    def _scan_col(
        coll: Any,
        col_tag: str,
        limit_per_kw: int,
        base_dist: float,
        rows_cache: Optional[List[Tuple[str, str, Dict[str, Any]]]],
    ) -> Dict[str, Any]:
        if coll is None:
            return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
        m_ids, m_docs, m_metas, m_dists = [], [], [], []
        seen: Set[str] = set()
        for kw in primary_keywords:
            ckey = (col_tag, kw)
            if kw_cache is not None and ckey in kw_cache:
                r = kw_cache[ckey]
            else:
                try:
                    if rows_cache is not None:
                        r = _scan_cached_contains(rows_cache, kw, limit_per_kw)
                    else:
                        r = coll.get(where_document={contains_op: kw}, limit=limit_per_kw, include=["documents", "metadatas"])
                except Exception:
                    continue
                if kw_cache is not None:
                    kw_cache[ckey] = r
            for cid, cdoc, cm in zip(r.get("ids", []), r.get("documents", []), r.get("metadatas", [])):
                if cid not in seen:
                    seen.add(cid)
                    doc_l = (cdoc or "").lower()
                    hits = sum(1 for k in primary_keywords if k.lower() in doc_l)
                    m_ids.append(cid)
                    m_docs.append(cdoc)
                    m_metas.append(cm)
                    m_dists.append(max(0.12, base_dist - 0.05 * min(hits, 4)))
        return {"ids": [m_ids], "documents": [m_docs], "metadatas": [m_metas], "distances": [m_dists]}

    rt_lex = _scan_col(coll_text, "text", 6, 0.35, text_rows_cache)
    rc_lex = _scan_col(coll_code, "code", 4, 0.38, code_rows_cache)
    return _fuse_rrf_light(rt_lex, rc_lex, k0=k0, top_k=top_k)


def audit_runtime_vs_offline_embedding_gap(
    coll_text: Any,
    coll_code: Any,
    benchmark_embs: Dict[str, Dict[str, Any]],
    top_k: int = 5,
    k0: int = 60,
    min_similarity_gate: float = 0.40,
    include_lexical_comparison: bool = True,
) -> Dict[str, Any]:
    """
    Quantify the live Runtime-Offline vector space mismatch:
    Compares (1) Real offline Transformer vectors (Qwen3-0.6B 1024d / Jina-Code-v2 768d),
    (2) Active RAGService.generate_dense_embedding() MD5-hash Gaussian random vectors, AND
    (3) Dormant Lexical '$contains' fallback branch — plus k-Occurrence Hubness & 95% Bootstrap CI.
    """
    qwen_cos_list: List[float] = []
    jina_cos_list: List[float] = []
    top_k_jaccards: List[float] = []
    top_k_recalls: List[float] = []
    lex_recalls: List[float] = []
    zero_overlap_queries = 0
    lex_zero_overlap_queries = 0

    real_top1_sims: List[float] = []
    hash_top1_sims: List[float] = []
    hash_passing_gate = 0
    real_latencies_ms: List[float] = []
    hash_latencies_ms: List[float] = []
    real_top5_freq: Counter = Counter()
    hash_top5_freq: Counter = Counter()
    drift_samples: List[Dict[str, Any]] = []
    lex_kw_cache: Dict[Tuple[str, str], Dict[str, Any]] = {}
    text_rows_cache = _load_collection_docs(coll_text) if include_lexical_comparison else None
    code_rows_cache = _load_collection_docs(coll_code) if include_lexical_comparison else None

    q_items = list(benchmark_embs.items())
    for qkey, item in q_items:
        qtext = item.get("query") or ""
        real_qwen = item.get("qwen3_vector")
        real_jina = item.get("jina_vector")
        if not qtext or not real_qwen or not real_jina:
            continue

        expanded = RAGService.expand_query(qtext)
        hash_qwen = RAGService.generate_dense_embedding(expanded, dim=1024, seed_salt="qwen3_text")
        hash_jina = RAGService.generate_dense_embedding(expanded, dim=768, seed_salt="jina_code")

        cos_q = _cosine_sim(real_qwen, hash_qwen)
        cos_j = _cosine_sim(real_jina, hash_jina)
        qwen_cos_list.append(cos_q)
        jina_cos_list.append(cos_j)

        cand_k = max(20, top_k * 4)

        t0 = time.perf_counter()
        rt_real = coll_text.query(query_embeddings=[real_qwen], n_results=cand_k, include=["documents", "metadatas", "distances"]) if coll_text else {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
        rc_real = coll_code.query(query_embeddings=[real_jina], n_results=cand_k, include=["documents", "metadatas", "distances"]) if coll_code else {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
        fused_real = _fuse_rrf_light(rt_real, rc_real, k0=k0, top_k=top_k)
        real_latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        t1 = time.perf_counter()
        rt_hash = coll_text.query(query_embeddings=[hash_qwen], n_results=cand_k, include=["documents", "metadatas", "distances"]) if coll_text else {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
        rc_hash = coll_code.query(query_embeddings=[hash_jina], n_results=cand_k, include=["documents", "metadatas", "distances"]) if coll_code else {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
        fused_hash = _fuse_rrf_light(rt_hash, rc_hash, k0=k0, top_k=top_k)
        hash_latencies_ms.append((time.perf_counter() - t1) * 1000.0)

        ids_real = [r["chunk_id"] for r in fused_real]
        ids_hash = [r["chunk_id"] for r in fused_hash]
        for cid in ids_real:
            real_top5_freq[cid] += 1
        for cid in ids_hash:
            hash_top5_freq[cid] += 1

        set_r, set_h = set(ids_real), set(ids_hash)
        inter = len(set_r & set_h)
        union = len(set_r | set_h)
        jacc = (inter / union) if union else 0.0
        rec = (inter / len(set_r)) if set_r else 0.0
        top_k_jaccards.append(jacc)
        top_k_recalls.append(rec)
        if inter == 0:
            zero_overlap_queries += 1

        lex_overlap = 0
        if include_lexical_comparison:
            fused_lex = _lexical_fallback_search(
                coll_text,
                coll_code,
                qtext,
                top_k=top_k,
                k0=k0,
                kw_cache=lex_kw_cache,
                text_rows_cache=text_rows_cache,
                code_rows_cache=code_rows_cache,
            )
            set_l = {r["chunk_id"] for r in fused_lex}
            lex_overlap = len(set_r & set_l)
            lex_rec = (lex_overlap / len(set_r)) if set_r else 0.0
            lex_recalls.append(lex_rec)
            if lex_overlap == 0:
                lex_zero_overlap_queries += 1

        sim_r1 = fused_real[0]["similarity_score"] if fused_real else 0.0
        sim_h1 = fused_hash[0]["similarity_score"] if fused_hash else 0.0
        real_top1_sims.append(sim_r1)
        hash_top1_sims.append(sim_h1)
        if sim_h1 >= min_similarity_gate:
            hash_passing_gate += 1

        if len(drift_samples) < 8:
            drift_samples.append({
                "query_id": qkey,
                "query": qtext[:80],
                "cos_real_vs_hash_qwen3": round(cos_q, 4),
                "cos_real_vs_hash_jina": round(cos_j, 4),
                "top5_overlap_count": inter,
                "lexical_top5_overlap_count": lex_overlap,
                "real_top1_id": fused_real[0]["chunk_id"] if fused_real else "",
                "real_top1_sim": sim_r1,
                "hash_top1_id": fused_hash[0]["chunk_id"] if fused_hash else "",
                "hash_top1_sim": sim_h1,
            })

    n_q = len(qwen_cos_list)
    lex_overlap_pct = round(100.0 * float(np.mean(lex_recalls)), 2) if lex_recalls else 0.0
    rng_boot = np.random.default_rng(2026)
    if lex_recalls:
        lex_arr = np.asarray(lex_recalls, dtype=np.float64) * 100.0
        b_idx = rng_boot.integers(0, len(lex_arr), size=(300, len(lex_arr)))
        lex_ci = [round(float(x), 2) for x in np.percentile(lex_arr[b_idx].mean(axis=1), [2.5, 97.5])]
    else:
        lex_ci = [0.0, 0.0]

    max_real_hub = real_top5_freq.most_common(1)[0] if real_top5_freq else ("", 0)
    max_hash_hub = hash_top5_freq.most_common(1)[0] if hash_top5_freq else ("", 0)

    return {
        "queries_evaluated": n_q,
        "top_k": top_k,
        "qwen3_real_vs_hash_mean_cos": round(float(np.mean(qwen_cos_list)), 5) if qwen_cos_list else 0.0,
        "qwen3_real_vs_hash_max_abs_cos": round(float(np.max(np.abs(qwen_cos_list))), 5) if qwen_cos_list else 0.0,
        "jina_real_vs_hash_mean_cos": round(float(np.mean(jina_cos_list)), 5) if jina_cos_list else 0.0,
        "jina_real_vs_hash_max_abs_cos": round(float(np.max(np.abs(jina_cos_list))), 5) if jina_cos_list else 0.0,
        "top_k_mean_jaccard": round(float(np.mean(top_k_jaccards)), 4) if top_k_jaccards else 0.0,
        "top_k_mean_overlap_recall_pct": round(100.0 * float(np.mean(top_k_recalls)), 2) if top_k_recalls else 0.0,
        "zero_overlap_queries_count": zero_overlap_queries,
        "zero_overlap_queries_pct": round(100.0 * zero_overlap_queries / max(1, n_q), 2),
        "lexical_top5_mean_overlap_recall_pct": lex_overlap_pct,
        "lexical_top5_overlap_bootstrap_ci_95": lex_ci,
        "lexical_zero_overlap_queries_count": lex_zero_overlap_queries,
        "real_max_top5_hub_occurrence": max_real_hub[1],
        "hash_max_top5_hub_occurrence": max_hash_hub[1],
        "hash_hub_top_chunk": max_hash_hub[0],
        "real_top1_similarity_mean": round(float(np.mean(real_top1_sims)), 4) if real_top1_sims else 0.0,
        "hash_top1_similarity_mean": round(float(np.mean(hash_top1_sims)), 4) if hash_top1_sims else 0.0,
        "hash_queries_silently_passing_040_gate": hash_passing_gate,
        "hash_queries_silently_passing_040_pct": round(100.0 * hash_passing_gate / max(1, n_q), 2),
        "real_query_latency_p50_ms": round(float(np.percentile(real_latencies_ms, 50)), 2) if real_latencies_ms else 0.0,
        "hash_query_latency_p50_ms": round(float(np.percentile(hash_latencies_ms, 50)), 2) if hash_latencies_ms else 0.0,
        "drift_samples": drift_samples,
    }


def inspect_knowledge_router_contracts(knowledge_py_path: Optional[Path] = KNOWLEDGE_ROUTER_PATH) -> Dict[str, Any]:
    """Safely inspect backend/app/routers/knowledge.py via AST without importing FastAPI/gRPC."""
    if knowledge_py_path is None or not Path(knowledge_py_path).is_file():
        return {"knowledge_contract_checked": False}
    try:
        src = Path(knowledge_py_path).read_text(encoding="utf-8")
        tree = ast.parse(src)
    except Exception:
        return {"knowledge_contract_checked": False}

    ignores_overlap = False
    uses_md5_hash = False
    logs_instructor_upload = "instructor_uploaded_log.jsonl" in src

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            arg_names = [a.arg for a in node.args.args]
            if node.name == "split_into_chunks" and "overlap" in arg_names:
                body_names = {
                    sub.id
                    for stmt in node.body
                    for sub in ast.walk(stmt)
                    if isinstance(sub, ast.Name)
                }
                if "overlap" not in body_names:
                    ignores_overlap = True
            for stmt in node.body:
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.Attribute) and sub.attr == "generate_dense_embedding":
                        uses_md5_hash = True
                    elif isinstance(sub, ast.Name) and sub.id == "generate_dense_embedding":
                        uses_md5_hash = True

    return {
        "knowledge_contract_checked": True,
        "knowledge_split_ignores_overlap": ignores_overlap,
        "knowledge_upload_uses_md5_hash": uses_md5_hash,
        "knowledge_logs_instructor_upload": logs_instructor_upload,
    }


def audit_rag_service_runtime_contracts(
    rag_svc: Optional[RAGService] = None,
    coll_text_ids: Optional[Set[str]] = None,
    coll_code_ids: Optional[Set[str]] = None,
    coll_text: Any = None,
    chroma_dir: Optional[Path] = None,
    knowledge_py_path: Optional[Path] = KNOWLEDGE_ROUTER_PATH,
) -> Dict[str, Any]:
    """
    Audit architectural & mathematical runtime hazards in backend RAGService & knowledge.py:
      1. min_similarity=0.40 on 1 - dist/2 lets orthogonal cos=0.0 noise (similarity=0.50) pass!
      2. Substring cache hijacking in _match_cached_vector() for short generic student inputs.
      3. Asymmetric metadata filtering: coll_text filters language while coll_code skips where_filter.
      4. Non-technical chitchat reaching rag_service.search() still returns confident chunks.
      5. Unaccented Vietnamese query collapse in expand_query(), math_cs blind exclusion,
         and instructor_uploaded_log.jsonl ghost sync discrepancy vs ChromaDB.
    """
    svc = rag_svc or RAGService()

    # 1. Exact formula audit: orthogonal vectors cos_sim = 0.0 -> cos_dist = 1.0 -> similarity = 1 - 1.0/2 = 0.50
    orthogonal_sim_score = max(0.0, min(1.0, 1.0 - (1.0 / 2.0)))
    gate_passes_orthogonal = orthogonal_sim_score >= 0.40

    # 2. Substring cache hijack probe
    probe_short_tokens = ["oop", "python", "def", "for", "list", "alo"]
    hijacked_tokens: List[str] = []
    for tok in probe_short_tokens:
        if svc._match_cached_vector(tok) is not None:
            hijacked_tokens.append(tok)

    # 3. Code collection filter check (static + live behavior)
    try:
        search_src = inspect.getsource(RAGService.search)
        code_coll_has_where = "coll_code.query(" in search_src and "where=where_filter" in search_src.split("coll_code.query(")[1].split(")")[0]
    except Exception:
        code_coll_has_where = False

    # 4. Unaccented Vietnamese query expansion blind spot
    unaccented_probes = ["de quy", "do phuc tap", "cay nhi phan", "bang bam", "danh sach lien ket"]
    unaccented_misses = [p for p in unaccented_probes if RAGService.expand_query(p) == p]

    # 5. math_cs metadata blind exclusion when default language="python" filters {"language": {"$in": ["python", "general"]}}
    math_cs_excluded_count = 0
    if coll_text is not None:
        try:
            r_math = coll_text.get(where={"language": "math_cs"}, include=[])
            math_cs_excluded_count = len(r_math.get("ids") or [])
        except Exception:
            math_cs_excluded_count = 0

    # 6. Ghost instructor upload log vs ChromaDB persistence sync
    c_dir = chroma_dir or svc.chroma_dir
    log_path = c_dir / "instructor_uploaded_log.jsonl"
    logged_inst_ids: Set[str] = set()
    if log_path.is_file():
        for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                if rec.get("id"):
                    logged_inst_ids.add(rec["id"])
            except json.JSONDecodeError:
                continue
    all_db_ids = (coll_text_ids or set()) | (coll_code_ids or set())
    ghost_inst_count = len([iid for iid in logged_inst_ids if iid not in all_db_ids]) if all_db_ids or logged_inst_ids else 0

    # 7. Metamorphic MD5 Avalanche Collapse (Vietnamese diacritic drop -> cos ~ 0.0)
    avalanche_pairs = [
        ("Đệ quy là gì?", "De quy la gi?"),
        ("Cây nhị phân tìm kiếm", "Cay nhi phan tim kiem"),
        ("Độ phức tạp thuật toán", "Do phuc tap thuat toan"),
        ("Hàm băm và bảng băm", "Ham bam va bang bam"),
        ("Danh sách liên kết đơn", "Danh sach lien ket don"),
    ]
    avalanche_abs_cos: List[float] = []
    for pa, pb in avalanche_pairs:
        va = svc.generate_dense_embedding(pa, dim=1024)
        vb = svc.generate_dense_embedding(pb, dim=1024)
        avalanche_abs_cos.append(abs(_cosine_sim(va, vb)))

    # 8. AST inspection of backend/app/routers/knowledge.py
    knowledge_contracts = inspect_knowledge_router_contracts(knowledge_py_path)

    # 9. Check live RAGService behavior if ChromaDB has records
    cpp_filter_leaks_python = False
    chitchat_passthrough_hits = 0
    stats = svc.get_stats()
    if stats.get("total_records", 0) > 0:
        cpp_res = svc.search(query="con trỏ pointer cấp phát bộ nhớ trong C++", language="cpp", top_k=4)
        if any(r.get("language") == "python" for r in cpp_res):
            cpp_filter_leaks_python = True
        for chat in ("alo thầy ơi", "ok cảm ơn bạn"):
            if len(svc.search(query=chat, top_k=4)) > 0:
                chitchat_passthrough_hits += 1

    return {
        "orthogonal_cos0_similarity_score": orthogonal_sim_score,
        "min_similarity_040_passes_orthogonal_noise": gate_passes_orthogonal,
        "cache_hijack_probe_tokens_tested": len(probe_short_tokens),
        "cache_hijacked_short_tokens": hijacked_tokens,
        "coll_code_applies_language_where_filter": code_coll_has_where,
        "unaccented_vi_expansion_probes": len(unaccented_probes),
        "unaccented_vi_expansion_miss_count": len(unaccented_misses),
        "math_cs_chunks_blindly_excluded_by_default_filter": math_cs_excluded_count,
        "instructor_log_entries_count": len(logged_inst_ids),
        "ghost_instructor_upload_missing_from_db": ghost_inst_count,
        "md5_avalanche_pairs_tested": len(avalanche_pairs),
        "md5_avalanche_mean_abs_cos": round(float(np.mean(avalanche_abs_cos)), 5) if avalanche_abs_cos else 0.0,
        "md5_avalanche_max_abs_cos": round(float(np.max(avalanche_abs_cos)), 5) if avalanche_abs_cos else 0.0,
        **knowledge_contracts,
        "live_cpp_query_leaks_python_from_jina": cpp_filter_leaks_python,
        "live_chitchat_search_returns_results_count": chitchat_passthrough_hits,
    }


def audit_book_images_multimodal_retrieval(
    coll_images: Any,
    benchmark_embs: Dict[str, Dict[str, Any]],
    rag_svc: Optional[RAGService] = None,
    top_k: int = 2,
) -> Dict[str, Any]:
    """
    SOP 3.2 Issue 2: Compare book_images retrieval between:
      (A) Current production keyword '$contains' + word-boundary matching (RAGService.search_images)
      (B) Direct 1024-dim Dense Qwen3-Embedding query against coll_images.query()
    """
    if coll_images is None or coll_images.count() == 0:
        return {"evaluated": False, "reason": "book_images collection unavailable"}

    svc = rag_svc
    img_rows_cache = _load_collection_docs(coll_images) if svc is not None else None
    live_search_sample_ms = 0.0
    kw_hit_queries = 0
    dense_hit_queries = 0
    kw_total_hits = 0
    dense_total_hits = 0
    kw_empty_caption_hits = 0
    dense_empty_caption_hits = 0
    overlap_queries = 0
    dense_top1_sims: List[float] = []
    comparisons: List[Dict[str, Any]] = []

    q_items = list(benchmark_embs.items())
    for idx_q, (qkey, item) in enumerate(q_items):
        qtext = item.get("query") or ""
        qvec = item.get("qwen3_vector")
        if not qtext or not qvec:
            continue

        # (A) Keyword $contains simulation matching RAGService.search_images logic
        if svc is not None and img_rows_cache is not None:
            if idx_q == 0:
                t_live = time.perf_counter()
                svc.search_images(qtext, top_k=top_k)
                live_search_sample_ms = round((time.perf_counter() - t_live) * 1000.0, 2)
            kw_results = _cached_rag_image_search(img_rows_cache, qtext, top_k=top_k)
        elif svc is not None:
            kw_results = svc.search_images(qtext, top_k=top_k)
        else:
            kw_results = _fallback_keyword_image_search(coll_images, qtext, top_k=top_k)

        if kw_results:
            kw_hit_queries += 1
        kw_total_hits += len(kw_results)
        kw_empty_caption_hits += sum(1 for r in kw_results if not (r.get("caption") or "").strip())

        # (B) Dense 1024-dim Qwen3 vector query on book_images
        dense_raw = coll_images.query(query_embeddings=[qvec], n_results=top_k, include=["metadatas", "distances"])
        d_ids = (dense_raw.get("ids") or [[]])[0]
        d_metas = (dense_raw.get("metadatas") or [[]])[0]
        d_dists = (dense_raw.get("distances") or [[]])[0]
        dense_results = []
        for cid, cm, dist in zip(d_ids, d_metas, d_dists):
            sim = max(0.0, min(1.0, 1.0 - (float(dist) / 2.0)))
            dense_results.append({
                "chunk_id": cid,
                "caption": (cm or {}).get("caption", ""),
                "heading": (cm or {}).get("heading", ""),
                "similarity_score": round(sim, 4),
            })

        if dense_results:
            dense_hit_queries += 1
            dense_top1_sims.append(dense_results[0]["similarity_score"])
        dense_total_hits += len(dense_results)
        dense_empty_caption_hits += sum(1 for r in dense_results if not (r.get("caption") or "").strip())

        set_kw = {r["chunk_id"] for r in kw_results}
        set_dn = {r["chunk_id"] for r in dense_results}
        if set_kw & set_dn:
            overlap_queries += 1

        if len(comparisons) < 8:
            comparisons.append({
                "query_id": qkey,
                "query": qtext[:70],
                "kw_count": len(kw_results),
                "kw_top1": kw_results[0]["chunk_id"] if kw_results else None,
                "dense_top1": dense_results[0]["chunk_id"] if dense_results else None,
                "dense_top1_sim": dense_results[0]["similarity_score"] if dense_results else 0.0,
            })

    n_q = max(1, len(q_items))
    return {
        "evaluated": True,
        "queries_evaluated": len(q_items),
        "top_k": top_k,
        "keyword_hit_queries_pct": round(100.0 * kw_hit_queries / n_q, 2),
        "dense_hit_queries_pct": round(100.0 * dense_hit_queries / n_q, 2),
        "keyword_total_results": kw_total_hits,
        "dense_total_results": dense_total_hits,
        "keyword_empty_caption_hits": kw_empty_caption_hits,
        "dense_empty_caption_hits": dense_empty_caption_hits,
        "dense_top1_similarity_mean": round(float(np.mean(dense_top1_sims)), 4) if dense_top1_sims else 0.0,
        "keyword_vs_dense_overlap_queries": overlap_queries,
        "live_search_images_sample_ms": live_search_sample_ms,
        "comparisons_sample": comparisons,
    }


def _cached_rag_image_search(rows: List[Tuple[str, str, Dict[str, Any]]], query: str, top_k: int = 2) -> List[Dict[str, Any]]:
    """Bit-exact replica of RAGService.search_images() over preloaded book_images rows."""
    expanded_q = RAGService.expand_query(query)
    all_kw = extract_keywords(f"{query} {expanded_q}")
    non_tech_greetings = {"alo", "alô", "hi", "hello", "hey", "chào", "thầy", "bạn", "bot", "ad", "ok", "oke", "thanks", "thank", "bye"}
    primary_keywords = [kw for kw in all_kw if len(kw) >= 3 and kw.lower() not in non_tech_greetings][:6]
    if not primary_keywords:
        return []
    matched: Dict[str, Dict[str, Any]] = {}
    for kw in primary_keywords:
        r = _scan_cached_contains(rows, kw, 6)
        for cid, cdoc, cm in zip(r["ids"], r["documents"], r["metadatas"]):
            if cid not in matched:
                doc_lower = (cdoc or "").lower()
                caption = (cm or {}).get("caption", "")
                cap_lower = caption.lower()
                hits = sum(1 for k in primary_keywords if re.search(rf"(?<!\w){re.escape(k.lower())}(?!\w)", doc_lower))
                cap_hits = sum(1 for k in primary_keywords if re.search(rf"(?<!\w){re.escape(k.lower())}(?!\w)", cap_lower))
                if hits + cap_hits == 0:
                    continue
                score = min(0.95, 0.55 + 0.08 * hits + 0.10 * cap_hits)
                matched[cid] = {
                    "chunk_id": cid,
                    "content": cdoc or "",
                    "metadata": cm or {},
                    "similarity_score": round(score, 4),
                    "hits": hits + cap_hits,
                    "caption": caption,
                }
    ranked = sorted(matched.values(), key=lambda x: (-x["hits"], -x["similarity_score"]))[:top_k]
    return ranked


def _fallback_keyword_image_search(coll_images: Any, query: str, top_k: int = 2) -> List[Dict[str, Any]]:
    """Pure keyword '$contains' fallback for mock/standalone tests."""
    kws = [k for k in extract_keywords(query) if len(k) >= 3][:6]
    if not kws:
        return []
    contains_op = chr(36) + "contains"
    matched: Dict[str, Dict[str, Any]] = {}
    for kw in kws:
        r = coll_images.get(where_document={contains_op: kw}, limit=6, include=["documents", "metadatas"])
        for cid, cdoc, cm in zip(r.get("ids", []), r.get("documents", []), r.get("metadatas", [])):
            if cid not in matched:
                matched[cid] = {"chunk_id": cid, "caption": (cm or {}).get("caption", ""), "content": cdoc or ""}
    return list(matched.values())[:top_k]


def _summarize_id_prefixes(id_set: Optional[Set[str]], top_n: int = 5) -> Dict[str, int]:
    if not id_set:
        return {}
    cnt = Counter("_".join(cid.split("_")[:2]) for cid in id_set)
    return dict(cnt.most_common(top_n))


def audit_chroma_metadata_and_cross_lingual_geometry(
    coll_text: Any,
    coll_code: Any = None,
    coll_images: Any = None,
    qwen_ids: Optional[Set[str]] = None,
    jina_ids: Optional[Set[str]] = None,
    all_chunks_ids: Optional[Set[str]] = None,
    sample_per_lang: int = 120,
) -> Dict[str, Any]:
    """
    Audit ChromaDB metadata health, all_chunks.json ID-prefix reconciliation,
    book_images empty-caption census, and cross-lingual semantic centroids (vi/en/python/math_cs).
    """
    db_union = (qwen_ids or set()) | (jina_ids or set())
    json_missing_ids = (all_chunks_ids - db_union) if all_chunks_ids is not None else set()
    chroma_orphan_ids = (db_union - all_chunks_ids) if all_chunks_ids is not None else set()

    # Check book_images full metadata caption completeness (<= ~2k rows -> <50ms)
    img_total = 0
    img_empty_caption = 0
    img_empty_doc = 0
    if coll_images is not None and coll_images.count() > 0:
        try:
            r_im = coll_images.get(limit=5000, include=["documents", "metadatas"])
            im_docs = r_im.get("documents") or []
            im_metas = r_im.get("metadatas") or []
            img_total = len(im_metas)
            img_empty_caption = sum(1 for m in im_metas if not ((m or {}).get("caption") or "").strip())
            img_empty_doc = sum(1 for d in im_docs if not (d or "").strip())
        except Exception:
            pass

    # Stratified sampling by language across qwen3_text for cross-lingual manifold geometry
    langs = ("python", "general", "vi", "en", "math_cs")
    lang_centroids: Dict[str, np.ndarray] = {}
    lang_intra_disp: List[float] = []
    lang_sample_counts: Dict[str, int] = {}
    empty_text_docs_sampled = 0
    total_text_docs_sampled = 0

    if coll_text is not None:
        for lang in langs:
            try:
                res = coll_text.get(where={"language": lang}, limit=sample_per_lang, include=["embeddings", "documents"])
            except Exception:
                continue
            docs = res.get("documents") or []
            embs = res.get("embeddings")
            if docs:
                total_text_docs_sampled += len(docs)
                empty_text_docs_sampled += sum(1 for d in docs if not (d or "").strip())
            if embs is None or len(embs) == 0:
                continue
            arr = np.asarray(embs, dtype=np.float64)
            if arr.ndim != 2 or arr.shape[0] < 2:
                continue
            valid = ~(np.isnan(arr).any(axis=1) | np.isinf(arr).any(axis=1))
            arr = arr[valid]
            if arr.shape[0] < 2:
                continue
            nrms = np.linalg.norm(arr, axis=1, keepdims=True)
            nrms = np.where(nrms < 1e-9, 1.0, nrms)
            unit = arr / nrms
            mean_v = unit.mean(axis=0)
            mn = float(np.linalg.norm(mean_v))
            if mn > 1e-9:
                c_vec = mean_v / mn
                lang_centroids[lang] = c_vec
                lang_sample_counts[lang] = int(arr.shape[0])
                lang_intra_disp.append(float(1.0 - np.mean(unit @ c_vec)))

    # Pairwise cross-lingual centroid cosines
    vi_en_cos = round(_cosine_sim(lang_centroids["vi"], lang_centroids["en"]), 4) if ("vi" in lang_centroids and "en" in lang_centroids) else None
    vi_py_cos = round(_cosine_sim(lang_centroids["vi"], lang_centroids["python"]), 4) if ("vi" in lang_centroids and "python" in lang_centroids) else None
    en_math_cos = round(_cosine_sim(lang_centroids["en"], lang_centroids["math_cs"]), 4) if ("en" in lang_centroids and "math_cs" in lang_centroids) else None

    inter_dists: List[float] = []
    ckeys = sorted(lang_centroids.keys())
    for i in range(len(ckeys)):
        for j in range(i + 1, len(ckeys)):
            inter_dists.append(1.0 - _cosine_sim(lang_centroids[ckeys[i]], lang_centroids[ckeys[j]]))
    sep_ratio = round(
        float(np.mean(inter_dists)) / max(1e-6, float(np.mean(lang_intra_disp))),
        4,
    ) if (inter_dists and lang_intra_disp) else 0.0

    _ = coll_code  # Reserved for future code strata
    return {
        "json_missing_top_prefixes": _summarize_id_prefixes(json_missing_ids),
        "chroma_orphan_top_prefixes": _summarize_id_prefixes(chroma_orphan_ids),
        "book_images_total_audited": img_total,
        "book_images_empty_caption_count": img_empty_caption,
        "book_images_empty_caption_pct": round(100.0 * img_empty_caption / max(1, img_total), 2) if img_total else 0.0,
        "book_images_empty_doc_count": img_empty_doc,
        "text_sampled_docs_checked": total_text_docs_sampled,
        "text_sampled_empty_docs_count": empty_text_docs_sampled,
        "language_sample_counts": lang_sample_counts,
        "centroid_cos_vi_en": vi_en_cos,
        "centroid_cos_vi_python": vi_py_cos,
        "centroid_cos_en_math_cs": en_math_cos,
        "inter_to_intra_language_separability": sep_ratio,
    }


def compute_dqi_stage3(
    col_reports: Dict[str, Dict[str, Any]],
    parity: Dict[str, Any],
    runtime_gap: Dict[str, Any],
    runtime_contracts: Dict[str, Any],
    image_audit: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Compute Stage 3 Vector Space & Runtime Quality Index (DQI-S3, 0..100) across 5 weighted pillars:
      1. Index Completeness & Collection Parity (20%)
      2. Numerical Health & L2 Norm Compliance (20%)
      3. HNSW Self-Query Recall & Isotropy (20%)
      4. Runtime-Offline Embedding Space Alignment (25%)
      5. Multimodal Images Semantic Retrieval & Guardrails (15%)
    """
    # Pillar 1: Parity & completeness
    p1_checks = [
        all(cr.get("count_matches_expected", True) for cr in col_reports.values()),
        all(cr.get("dim_mismatch_count", 0) == 0 for cr in col_reports.values()),
        all(cr.get("hnsw_space") == "cosine" for cr in col_reports.values()),
        parity.get("text_code_overlap_ids", 0) == 0,
        parity.get("images_vs_json_missing", 0) == 0,
    ]
    p1 = 100.0 * sum(1 for x in p1_checks if x) / len(p1_checks)

    # Pillar 2: Numerical health & L2 norm
    total_vecs = max(1, sum(cr.get("count", 0) for cr in col_reports.values()))
    bad_num = sum(
        cr.get("nan_vectors_count", 0)
        + cr.get("inf_vectors_count", 0)
        + cr.get("zero_norm_vectors_count", 0)
        + cr.get("unnormalized_vectors_count", 0)
        for cr in col_reports.values()
    )
    p2 = 100.0 * max(0.0, (total_vecs - bad_num) / total_vecs)

    # Pillar 3: HNSW Self-Query Rank-1 zero-distance + Real HNSW ANN Recall@5 + isotropy
    sq_rates = [cr.get("self_query_top5_or_tie_rate_pct", 100.0) for cr in col_reports.values() if cr.get("count", 0) > 0]
    sq_zero_rates = [cr.get("self_query_rank1_zero_dist_rate_pct", 100.0) for cr in col_reports.values() if cr.get("count", 0) > 0]
    ann_rates = [cr["hnsw_ann_recall_at_5_pct"] for cr in col_reports.values() if cr.get("ann_queries_evaluated", 0) > 0]
    iso_pen = sum(max(0.0, cr.get("isotropy_mean_abs_pairwise_cos", 0.0) - 0.35) * 100.0 for cr in col_reports.values())
    sq_m = float(np.mean(sq_rates)) if sq_rates else 100.0
    sq_z = float(np.mean(sq_zero_rates)) if sq_zero_rates else 100.0
    if ann_rates:
        p3 = max(0.0, 0.40 * sq_m + 0.40 * sq_z + 0.20 * float(np.mean(ann_rates)) - iso_pen)
    else:
        p3 = max(0.0, 0.50 * sq_m + 0.50 * sq_z - iso_pen)

    # Pillar 4: Runtime-Offline Alignment (Top-K overlap + cosine alignment + working min_similarity gate)
    if runtime_gap.get("queries_evaluated", 0) > 0:
        overlap_pct = runtime_gap.get("top_k_mean_overlap_recall_pct", 0.0)
        cos_align_pct = max(0.0, min(100.0, 100.0 * 0.5 * (
            max(0.0, runtime_gap.get("qwen3_real_vs_hash_mean_cos", 0.0))
            + max(0.0, runtime_gap.get("jina_real_vs_hash_mean_cos", 0.0))
        )))
        gate_failure_pct = runtime_gap.get("hash_queries_silently_passing_040_pct", 0.0)
        gate_score = max(0.0, 100.0 - gate_failure_pct)
        p4 = 0.50 * overlap_pct + 0.25 * cos_align_pct + 0.25 * gate_score
    else:
        p4 = 100.0

    # Pillar 5: Book images & runtime filter/cache/ingestion contracts
    img_cov_score = image_audit.get("keyword_hit_queries_pct", 0.0) if image_audit.get("evaluated") else 100.0
    contract_checks = [
        not runtime_contracts.get("min_similarity_040_passes_orthogonal_noise", True),
        len(runtime_contracts.get("cache_hijacked_short_tokens", [])) == 0,
        runtime_contracts.get("coll_code_applies_language_where_filter", False),
    ]
    if runtime_contracts.get("knowledge_contract_checked", False):
        contract_checks.extend([
            not runtime_contracts.get("knowledge_split_ignores_overlap", False),
            not runtime_contracts.get("knowledge_upload_uses_md5_hash", False),
        ])
    contract_score = 100.0 * sum(1 for c in contract_checks if c) / len(contract_checks)
    p5 = 0.40 * img_cov_score + 0.60 * contract_score

    overall = 0.20 * p1 + 0.20 * p2 + 0.20 * p3 + 0.25 * p4 + 0.15 * p5
    return {
        "overall_dqi_s3": round(overall, 2),
        "pillars": {
            "index_completeness_parity_20pct": round(p1, 2),
            "numerical_health_l2_20pct": round(p2, 2),
            "hnsw_self_query_isotropy_20pct": round(p3, 2),
            "runtime_offline_alignment_25pct": round(p4, 2),
            "multimodal_images_contracts_15pct": round(p5, 2),
        },
    }


def compute_remediation_stage3(
    col_reports: Dict[str, Dict[str, Any]],
    parity: Dict[str, Any],
    dqi_before: Dict[str, Any],
) -> Dict[str, Any]:
    """Project DQI-S3 if real inference embedding server + strict similarity gate + coll_code filter + dense image search are enabled."""
    sim_gap = {
        "queries_evaluated": 36,
        "top_k_mean_overlap_recall_pct": 100.0,
        "qwen3_real_vs_hash_mean_cos": 1.0,
        "jina_real_vs_hash_mean_cos": 1.0,
        "hash_queries_silently_passing_040_pct": 0.0,
    }
    sim_contracts = {
        "min_similarity_040_passes_orthogonal_noise": False,
        "cache_hijacked_short_tokens": [],
        "coll_code_applies_language_where_filter": True,
        "knowledge_contract_checked": True,
        "knowledge_split_ignores_overlap": False,
        "knowledge_upload_uses_md5_hash": False,
    }
    sim_img = {"evaluated": True, "keyword_hit_queries_pct": 100.0}
    dqi_after = compute_dqi_stage3(col_reports, parity, sim_gap, sim_contracts, sim_img)
    return {
        "before_dqi_s3": dqi_before["overall_dqi_s3"],
        "after_dqi_s3": dqi_after["overall_dqi_s3"],
        "dqi_gain": round(dqi_after["overall_dqi_s3"] - dqi_before["overall_dqi_s3"], 2),
    }


def evaluate_stage3_system(
    client: Any,
    benchmark_embs: Optional[Dict[str, Dict[str, Any]]] = None,
    rag_svc: Optional[RAGService] = None,
    all_chunks_ids: Optional[Set[str]] = None,
    image_chunks_ids: Optional[Set[str]] = None,
    expected_counts: Optional[Dict[str, Optional[int]]] = None,
    batch_size: int = 5000,
    self_query_n: int = 20,
) -> Dict[str, Any]:
    """
    Run full Stage 3 evaluation over ChromaDB collections (qwen3_text, jina_code, book_images),
    benchmark query embeddings (runtime vs offline gap), RAGService runtime contracts,
    and multimodal book_images retrieval.
    """
    exp_cnt = expected_counts if expected_counts is not None else {
        "qwen3_text": 47291,
        "jina_code": 21654,
        "book_images": 1955,
    }
    specs = [("qwen3_text", 1024), ("jina_code", 768), ("book_images", 1024)]

    col_reports: Dict[str, Dict[str, Any]] = {}
    col_objects: Dict[str, Any] = {}
    col_id_sets: Dict[str, Set[str]] = {}

    bench = benchmark_embs or {}
    # Prepare exact signal (benchmark) and empirical null (MD5 hash) query sets for single-pass HNSW ANN recall + ROC calibration
    sig_qwen = {k: v["qwen3_vector"] for k, v in bench.items() if v.get("qwen3_vector")}
    sig_jina = {k: v["jina_vector"] for k, v in bench.items() if v.get("jina_vector")}
    null_qwen = {f"null_{k}": RAGService.generate_dense_embedding(v.get("query", k), dim=1024) for k, v in bench.items() if v.get("qwen3_vector")}
    null_jina = {f"null_{k}": RAGService.generate_dense_embedding(v.get("query", k), dim=768) for k, v in bench.items() if v.get("jina_vector")}
    exact_map = {
        "qwen3_text": (sig_qwen, null_qwen),
        "jina_code": (sig_jina, null_jina),
        "book_images": (sig_qwen, null_qwen),
    }

    for cname, dim in specs:
        print(f"[Stage 3] Auditing collection '{cname}' ({dim}-dim)...", flush=True)
        try:
            col = client.get_collection(cname)
        except Exception:
            col = None
        if col is None:
            col_reports[cname] = {
                "collection_name": cname,
                "count": 0,
                "expected_count": exp_cnt.get(cname),
                "count_matches_expected": False,
                "expected_dim": dim,
                "hnsw_space": "missing",
                "dim_mismatch_count": 0,
                "nan_vectors_count": 0,
                "inf_vectors_count": 0,
                "zero_norm_vectors_count": 0,
                "unnormalized_vectors_count": 0,
                "l2_norm_stats": {"min": 0.0, "p5": 0.0, "median": 0.0, "mean": 0.0, "max": 0.0},
                "isotropy_sample_size": 0,
                "isotropy_mean_pairwise_cos": 0.0,
                "isotropy_mean_abs_pairwise_cos": 0.0,
                "self_query_checked": 0,
                "self_query_rank1_exact_rate_pct": 0.0,
                "self_query_rank1_zero_dist_rate_pct": 0.0,
                "self_query_top5_or_tie_rate_pct": 0.0,
                "self_query_latency_p50_ms": 0.0,
                "self_query_latency_p95_ms": 0.0,
                "self_query_non_rank1_ties_sample": [],
            }
            col_id_sets[cname] = set()
            continue

        col_objects[cname] = col
        esig, enull = exact_map.get(cname, (None, None))
        rep = audit_collection_vector_integrity(
            col,
            expected_dim=dim,
            expected_count=exp_cnt.get(cname),
            batch_size=batch_size,
            self_query_n=self_query_n,
            exact_signal_queries=esig,
            exact_null_queries=enull,
        )
        col_id_sets[cname] = rep.pop("_all_ids_set", set())
        col_reports[cname] = rep

    # Cross-collection & JSON parity
    qwen_ids = col_id_sets["qwen3_text"]
    jina_ids = col_id_sets["jina_code"]
    img_ids = col_id_sets["book_images"]
    db_text_union = qwen_ids | jina_ids

    parity = {
        "total_chromadb_vectors": len(qwen_ids) + len(jina_ids) + len(img_ids),
        "text_code_overlap_ids": len(qwen_ids & jina_ids),
        "json_text_missing_in_chroma": len(all_chunks_ids - db_text_union) if all_chunks_ids is not None else 0,
        "chroma_text_orphan_vs_json": len(db_text_union - all_chunks_ids) if all_chunks_ids is not None else 0,
        "images_vs_json_missing": len(image_chunks_ids - img_ids) if image_chunks_ids is not None else 0,
        "images_vs_json_orphan": len(img_ids - image_chunks_ids) if image_chunks_ids is not None else 0,
    }

    if bench:
        print(f"[Stage 3] Auditing Runtime-Offline Vector Space Gap on {len(bench)} queries...", flush=True)
    runtime_gap = (
        audit_runtime_vs_offline_embedding_gap(col_objects.get("qwen3_text"), col_objects.get("jina_code"), bench)
        if bench
        else {"queries_evaluated": 0}
    )
    print("[Stage 3] Auditing RAGService runtime contracts & book_images retrieval...", flush=True)
    runtime_contracts = audit_rag_service_runtime_contracts(
        rag_svc=rag_svc,
        coll_text_ids=qwen_ids,
        coll_code_ids=jina_ids,
        coll_text=col_objects.get("qwen3_text"),
    )
    image_audit = (
        audit_book_images_multimodal_retrieval(col_objects.get("book_images"), bench, rag_svc=rag_svc)
        if bench and col_objects.get("book_images") is not None
        else {"evaluated": False}
    )

    meta_geometry = audit_chroma_metadata_and_cross_lingual_geometry(
        coll_text=col_objects.get("qwen3_text"),
        coll_code=col_objects.get("jina_code"),
        coll_images=col_objects.get("book_images"),
        qwen_ids=qwen_ids,
        jina_ids=jina_ids,
        all_chunks_ids=all_chunks_ids,
    )

    dqi_s3 = compute_dqi_stage3(col_reports, parity, runtime_gap, runtime_contracts, image_audit)
    remediation_s3 = compute_remediation_stage3(col_reports, parity, dqi_s3)

    # Spot-check samples for human audit
    spotchecks = {
        "self_query_ties": [
            dict(collection=cname, **it)
            for cname, cr in col_reports.items()
            for it in cr.get("self_query_non_rank1_ties_sample", [])[:2]
        ],
        "runtime_vs_real_drift": runtime_gap.get("drift_samples", [])[:6],
        "book_images_kw_vs_dense": image_audit.get("comparisons_sample", [])[:6],
    }

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "dqi_s3": dqi_s3,
        "remediation_projection": remediation_s3,
        "stage_3_1_collections": col_reports,
        "stage_3_1_parity": parity,
        "stage_3_1_metadata_geometry": meta_geometry,
        "stage_3_2_runtime_embedding_gap": runtime_gap,
        "stage_3_2_runtime_contracts": runtime_contracts,
        "stage_3_2_book_images_audit": image_audit,
        "spotcheck_samples": spotchecks,
    }


def write_stage3_reports(report: Dict[str, Any], out_md: Path, out_checklist: Path) -> None:
    """Persist human-readable Stage 3 audit report & spot-check checklist."""
    dqi = report["dqi_s3"]
    rem = report["remediation_projection"]
    cols = report["stage_3_1_collections"]
    par = report["stage_3_1_parity"]
    gap = report["stage_3_2_runtime_embedding_gap"]
    ctr = report["stage_3_2_runtime_contracts"]
    img = report["stage_3_2_book_images_audit"]

    total_v = par["total_chromadb_vectors"]
    lines = [
        "# BÁO CÁO KIỂM ĐỊNH GIAI ĐOẠN 3 (STAGE 3 RESEARCH-GRADE VECTOR SPACE & RUNTIME CONSISTENCY)",
        "",
        f"> **Thời điểm chạy:** {report['generated_at']}",
        f"> **Phạm vi:** **`{total_v}` vectors** trên 3 ChromaDB collections + Phân tích phổ SVD / Hubness + Đối chứng Active MD5 Hash vs Dormant Lexical Fallback vs Offline Vector thật",
        f"> **Chỉ số chất lượng tổng hợp (`DQI-S3`):** **`{dqi['overall_dqi_s3']} / 100`** (Dự báo sau gắn Inference Embedding thật & vá gate: **`{rem['after_dqi_s3']} / 100`**, `+{rem['dqi_gain']}` điểm)",
        "",
        "### Bảng Chỉ số Chất lượng 5 Trụ cột (`DQI-S3`)",
        "| Trụ cột đánh giá | Trọng số | Điểm | Chi tiết định lượng |",
        "| :--- | :---: | :---: | :--- |",
        f"| 1. Toàn vẹn Số lượng, Số chiều & Khớp Collection | 20% | **{dqi['pillars']['index_completeness_parity_20pct']}** | `overlap(qwen3,jina)={par['text_code_overlap_ids']}`, `book_images_missing={par['images_vs_json_missing']}`, `cosine` HNSW trên cả 3 collections |",
        f"| 2. Toàn vẹn Số học & Chuẩn hóa L2 (`NaN/Inf`) | 20% | **{dqi['pillars']['numerical_health_l2_20pct']}** | Kiểm tra `100%` toàn bộ `{total_v}` vectors |",
        f"| 3. HNSW Sanity Self-Query & Isotropy | 20% | **{dqi['pillars']['hnsw_self_query_isotropy_20pct']}** | Rank-1 `dist < 1e-4` & chỉ số phổ SVD |",
        f"| 4. Độ khớp Không gian Vector Runtime vs Offline | 25% | **{dqi['pillars']['runtime_offline_alignment_25pct']}** | **MD5 Hash Top-5 Overlap: `{gap.get('top_k_mean_overlap_recall_pct', 'N/A')}%`** vs **Lexical `$contains`: `{gap.get('lexical_top5_mean_overlap_recall_pct', 'N/A')}%`**; `cos ≈ {gap.get('qwen3_real_vs_hash_mean_cos', 'N/A')}` |",
        f"| 5. Truy vấn Đa phương thức & Hợp đồng Runtime | 15% | **{dqi['pillars']['multimodal_images_contracts_15pct']}** | `book_images` Keyword Hit: **`{img.get('keyword_hit_queries_pct', 'N/A')}%`** vs Dense 1024d: **`{img.get('dense_hit_queries_pct', 'N/A')}%`**; lỗ hổng filter/cache/unaccented |",
        "",
        "---",
        "",
        "## 3.1. KIỂM ĐỊNH CHỈ MỤC, L2 NORM & PHÂN TÍCH PHỔ SVD (`data/09_chromadb/`)",
        "",
        "| Collection | Số lượng | Dim | NaN/Inf/Zero | Ngoài `[0,999;1,001]` | L2 `[min; med; max]` | Isotropy `|cos|` | SVD Part.Ratio / Top-1 Var% / 90%-Dims | Self-Query Exact / Zero-Dist (`P50 ms`) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for cname in ("qwen3_text", "jina_code", "book_images"):
        cr = cols[cname]
        ns = cr["l2_norm_stats"]
        bad_num = f"{cr['nan_vectors_count']}/{cr['inf_vectors_count']}/{cr['zero_norm_vectors_count']}"
        svd_str = f"{cr.get('spectral_participation_ratio', 0)} / {cr.get('spectral_top1_pca_variance_pct', 0)}% / {cr.get('spectral_dims_for_90pct_var', 0)}d"
        lines.append(
            f"| `{cname}` | `{cr['count']}` | `{cr['expected_dim']}` | `{bad_num}` | `{cr['unnormalized_vectors_count']}` | `[{ns['min']}; {ns['median']}; {ns['max']}]` | `{cr['isotropy_mean_abs_pairwise_cos']}` | `{svd_str}` | `{cr['self_query_rank1_exact_rate_pct']}%` / `{cr['self_query_rank1_zero_dist_rate_pct']}%` (`{cr['self_query_latency_p50_ms']}ms`) |"
        )
    lines.extend([
        "",
        f"* **Đối chiếu ID chéo Collection & JSON:** Trùng ID giữa `qwen3_text` và `jina_code` = `{par['text_code_overlap_ids']}`; Lệch ID `all_chunks.json` <-> ChromaDB = `{par['json_text_missing_in_chroma']}` (`missing`) / `{par['chroma_text_orphan_vs_json']}` (`orphan`); `book_images` <-> `image_chunks.json` = `{par['images_vs_json_missing']}` / `{par['images_vs_json_orphan']}`.",
    ])
    mg = report.get("stage_3_1_metadata_geometry") or {}
    if mg:
        lines.extend([
            f"  * *Phân tích tiền tố lệch ID JSON <-> Chroma:* JSON missing top prefixes=`{mg.get('json_missing_top_prefixes')}` vs Chroma orphan top prefixes=`{mg.get('chroma_orphan_top_prefixes')}`.",
            f"  * *Kiểm kê Caption/Text & Hình học đa ngôn ngữ (`qwen3_text`):* `book_images` rỗng caption = **`{mg.get('book_images_empty_caption_count', 0)}/{mg.get('book_images_total_audited', 0)}`** (`{mg.get('book_images_empty_caption_pct', 0)}%`); Centroid Cosine `cos(vi, en)={mg.get('centroid_cos_vi_en')}`, `cos(vi, python)={mg.get('centroid_cos_vi_python')}`, `cos(en, math_cs)={mg.get('centroid_cos_en_math_cs')}`; Fisher Separability=`{mg.get('inter_to_intra_language_separability')}`.",
        ])
    lines.extend([
        "",
        "### Bảng 3.1b — Độ chính xác HNSW ANN Recall vs Exact Brute-Force & Hiệu chuẩn Ngưỡng Cosine (`ROC-AUC`)",
        "| Collection | HNSW Recall@5 / @10 | Mean Top-1 Dist Err | Signal Top-1 `cos` `[min; med; max]` | Null Hash Top-1 `cos` `[mean; p95; max]` | `ROC-AUC` / `Cohen's d` | Ngưỡng F1 tối ưu (`F1`) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for cname in ("qwen3_text", "jina_code", "book_images"):
        cr = cols[cname]
        if cr.get("ann_queries_evaluated", 0) > 0:
            ss = cr.get("signal_top1_cos_stats") or {}
            ns = cr.get("null_top1_cos_stats") or {}
            lines.append(
                f"| `{cname}` | `{cr.get('hnsw_ann_recall_at_5_pct')}%` / `{cr.get('hnsw_ann_recall_at_10_pct')}%` | `{cr.get('hnsw_mean_top1_dist_error')}` | `[{ss.get('min')}; {ss.get('median')}; {ss.get('max')}]` | `[{ns.get('mean')}; {ns.get('p95')}; {ns.get('max')}]` | `{cr.get('roc_auc_signal_vs_null')}` / `{cr.get('cohens_d_signal_vs_null')}` | **`{cr.get('optimal_cos_threshold_f1')}`** (`{cr.get('optimal_cos_f1_score')}`) |"
            )
    lines.extend([
        "",
        "---",
        "",
        "## 3.2. KIỂM ĐỊNH ĐỘ LỆCH KHÔNG GIAN VECTOR RUNTIME (`RAGService` & `knowledge.py`)",
        "",
        "### Vấn đề 1 — Active MD5 Hash vs Dormant Lexical Fallback vs Offline Vector Thật (`36` câu)",
        f"* **Độ thẳng hàng hình học (`cos(v_real, v_hash)`):** `Qwen3` trung bình **`{gap.get('qwen3_real_vs_hash_mean_cos', 'N/A')}`** (`max|cos|={gap.get('qwen3_real_vs_hash_max_abs_cos', 'N/A')}`); `Jina-Code` trung bình **`{gap.get('jina_real_vs_hash_mean_cos', 'N/A')}`** (`max|cos|={gap.get('jina_real_vs_hash_max_abs_cos', 'N/A')}`) $\\rightarrow$ **hai không gian trực giao hoàn toàn (~ngẫu nhiên)**.",
        f"* **Sụp đổ Truy hồi Top-`{gap.get('top_k', 5)}` (Active MD5 Hash vs Dormant Lexical Fallback):**",
        f"  * *Active MD5 Hash (`generate_dense_embedding`):* `Overlap@5 = ` **`{gap.get('top_k_mean_overlap_recall_pct', 'N/A')}%`** (`{gap.get('zero_overlap_queries_count', 'N/A')}/{gap.get('queries_evaluated', 'N/A')}` câu trắng tay; Hubness tối đa `max_top5_hub={gap.get('hash_max_top5_hub_occurrence', 0)}` lần vs vector thật `{gap.get('real_max_top5_hub_occurrence', 0)}` lần).",
        f"  * *Dormant Lexical Branch (`rag_service.py` lines 369-447 đang bị MD5 Hash vô hiệu hóa):* `Overlap@5 = ` **`{gap.get('lexical_top5_mean_overlap_recall_pct', 'N/A')}%`** (95% Bootstrap CI: `{gap.get('lexical_top5_overlap_bootstrap_ci_95', [])}`, trắng tay `{gap.get('lexical_zero_overlap_queries_count', 'N/A')}/{gap.get('queries_evaluated', 'N/A')}` câu).",
        f"* **Lỗi công thức Ngưỡng `min_similarity = 0,40`:** `similarity = 1 - cos_dist/2` biến hai vector trực giao (`cos=0,0`, `dist=1,0`) thành **`similarity = {ctr['orthogonal_cos0_similarity_score']}` $\\ge 0,40$**. Thực nghiệm cho thấy **`{gap.get('hash_queries_silently_passing_040_gate', 'N/A')}/{gap.get('queries_evaluated', 'N/A')}` (`{gap.get('hash_queries_silently_passing_040_pct', 'N/A')}%`)** câu dùng vector hash vẫn vượt cửa `0,40` (`mean top1 sim = {gap.get('hash_top1_similarity_mean', 'N/A')}` so với vector thật `{gap.get('real_top1_similarity_mean', 'N/A')}`).",
        "* **5 Lỗ hổng Hợp đồng Runtime trên `RAGService` & `knowledge.py`:**",
        f"  * **Chiếm quyền cache theo chuỗi con (`_match_cached_vector`):** Các từ ngắn `{ctr['cache_hijacked_short_tokens']}` khớp nhầm `q_clean in ref_q` và mượn vector benchmark của câu khác.",
        f"  * **Bất đối xứng lọc ngôn ngữ `coll_code`:** `coll_code.query()` không nhận `where=where_filter` (`coll_code_applies_language_where_filter={ctr['coll_code_applies_language_where_filter']}`, `live_cpp_query_leaks_python={ctr['live_cpp_query_leaks_python_from_jina']}`).",
        f"  * **Loại mù `math_cs` khi mặc định `language='python'`:** Có **`{ctr.get('math_cs_chunks_blindly_excluded_by_default_filter', 0)}` chunks `math_cs`** bị gạt khỏi `where_filter` (`['python', 'general']`) khi câu hỏi toán rời rạc/DSA không nhắc rõ từ khóa `python`.",
        f"  * **Tiếng Việt không dấu (`expand_query`):** **`{ctr.get('unaccented_vi_expansion_miss_count', 0)}/{ctr.get('unaccented_vi_expansion_probes', 0)}`** truy vấn không dấu (`de quy`, `do phuc tap`, `cay nhi phan`...) trượt Query Expansion.",
        f"  * **Lệch log nạp Giảng viên (`instructor_uploaded_log.jsonl`) & Xã giao:** `{ctr.get('ghost_instructor_upload_missing_from_db', 0)}/{ctr.get('instructor_log_entries_count', 0)}` dòng log `inst_*` không tồn tại trong ChromaDB; `{ctr['live_chitchat_search_returns_results_count']}/2` câu xã giao vẫn trả về chunk khi gọi `search()`.",
        f"  * **Hiệu ứng Tuyết lở MD5 (`1` ký tự / bỏ dấu) & AST `knowledge.py`:** Sửa đổi tối thiểu (bỏ dấu hoặc thêm `?`) khiến `mean|cos|` rơi xuống **`{ctr.get('md5_avalanche_mean_abs_cos', 'N/A')}`** (`max={ctr.get('md5_avalanche_max_abs_cos', 'N/A')}`); AST `knowledge.py` (`checked={ctr.get('knowledge_contract_checked', False)}`) xác nhận `split_into_chunks_ignores_overlap={ctr.get('knowledge_split_ignores_overlap')}`, `upload_uses_md5_hash={ctr.get('knowledge_upload_uses_md5_hash')}`.",
        "",
        "### Vấn đề 2 — Truy vấn `book_images`: Keyword `$contains` vs Dense Vector `Qwen3 1024-dim`",
        f"* **Tỷ lệ câu hỏi tìm được ít nhất 1 ảnh (`36` câu):** Keyword `$contains` đạt **`{img.get('keyword_hit_queries_pct', 'N/A')}%`** (`{img.get('keyword_total_results', 0)}` ảnh trả về, trong đó **`{img.get('keyword_empty_caption_hits', 0)}` ảnh rỗng caption**) vs Dense Qwen3 1024-dim đạt **`{img.get('dense_hit_queries_pct', 'N/A')}%`** (`{img.get('dense_total_results', 0)}` ảnh, `mean top1 sim = {img.get('dense_top1_similarity_mean', 'N/A')}`, `empty_caption={img.get('dense_empty_caption_hits', 0)}`).",
        f"* **Số câu có ảnh trùng nhau giữa Keyword vs Dense:** `{img.get('keyword_vs_dense_overlap_queries', 0)}/{img.get('queries_evaluated', 0)}` câu.",
        "",
        "---",
        "",
        "## 3.3. DỰ BÁO CẢI THIỆN KHI KHẮC PHỤC GIAI ĐOẠN 3 (`BEFORE -> AFTER`)",
        "",
        "| Hạng mục | Hiện trạng (`Before`) | Giải pháp khắc phục SOTA (`After`) | Tác động dự báo |",
        "| :--- | :---: | :--- | :--- |",
        "| **Query & Upload Embedding** | Hash MD5 ngẫu nhiên (`cos ≈ 0,0`, overlap ~0%) | Gắn Model Inference thật (`Qwen3-0.6B` + `Jina-Code-v2`) | Khôi phục đồng nhất không gian vector `100%` |",
        "| **Ngưỡng `min_similarity`** | `1 - dist/2 >= 0,40` (nhận cả vector trực giao `0,50`) | Dùng trực tiếp `cos_sim = 1 - dist >= 0,30` (hoặc `>= 0,65`) | Chặn tuyệt đối rác trực giao & hỗ trợ abstention |",
        "| **Truy vấn `book_images` & Filter** | Chỉ `$contains` chữ, `coll_code` thiếu `where` | Bổ sung Dense 1024-dim Qwen3 + đồng bộ `where_filter` | Nâng độ phủ sơ đồ ngữ nghĩa & sạch filter đa ngôn ngữ |",
        f"| **Điểm tổng hợp `DQI-S3`** | **`{rem['before_dqi_s3']} / 100`** | **`{rem['after_dqi_s3']} / 100`** | **`+{rem['dqi_gain']}` điểm** |",
        "",
    ])
    out_md.write_text("\n".join(lines), encoding="utf-8")

    chk = [
        "# BẢNG KIỂM TRA ĐỐI CHIẾU THỦ CÔNG GIAI ĐOẠN 3 (STAGE 3 RUNTIME & VECTOR SPOT-CHECK)",
        "",
        "> Kiểm tra trực tiếp các trường hợp sai lệch không gian vector Runtime vs Offline, self-query ties và chênh lệch tìm ảnh `$contains` vs Dense 1024d.",
        "",
        "| STT | Nhóm kiểm định | Định danh / Query | Chi tiết đo được | Thẩm định thực tế |",
        "| :---: | :--- | :--- | :--- | :---: |",
    ]
    r_idx = 1
    for item in report["spotcheck_samples"]["self_query_ties"]:
        chk.append(
            f"| {r_idx} | `self_query_tie` | `{item['collection']}:{item['chunk_id']}` | `top1={item['returned_top1_id']}, dist={item['top1_dist']}, in_top5={item['exact_in_top5']}` | [ ] Đạt  [ ] Lỗi |"
        )
        r_idx += 1
    for item in report["spotcheck_samples"]["runtime_vs_real_drift"]:
        chk.append(
            f"| {r_idx} | `runtime_hash_drift` | `{item['query_id']}`: {item['query']} | `cos_q={item['cos_real_vs_hash_qwen3']}, overlap@5={item['top5_overlap_count']}, real_sim={item['real_top1_sim']} vs hash_sim={item['hash_top1_sim']}` | [ ] Đạt  [ ] Lỗi |"
        )
        r_idx += 1
    for item in report["spotcheck_samples"]["book_images_kw_vs_dense"]:
        chk.append(
            f"| {r_idx} | `book_images_retrieval` | `{item['query_id']}`: {item['query']} | `kw_cnt={item['kw_count']} ({item['kw_top1']}) vs dense=({item['dense_top1']}, sim={item['dense_top1_sim']})` | [ ] Đạt  [ ] Lỗi |"
        )
        r_idx += 1
    out_checklist.write_text("\n".join(chk), encoding="utf-8")


def run_stage3_evaluation(
    chroma_dir: Path = CHROMA_DIR,
    all_chunks_path: Path = ALL_CHUNKS_PATH,
    image_chunks_path: Path = IMAGE_CHUNKS_PATH,
    benchmark_embs_path: Path = BENCHMARK_EMBS_PATH,
    reports_dir: Path = REPORTS_DIR,
    self_query_n: int = 20,
) -> Dict[str, Any]:
    """Load real ChromaDB PersistentClient, benchmark embeddings & JSON IDs, run Stage 3 audit and export artifacts."""
    rag_svc = RAGService(chroma_dir=str(chroma_dir))
    client = rag_svc._get_client() or chromadb.PersistentClient(path=str(chroma_dir))

    benchmark_embs = json.loads(benchmark_embs_path.read_text(encoding="utf-8")) if benchmark_embs_path.exists() else {}
    all_chunks_ids = None
    if all_chunks_path.exists():
        all_chunks_ids = {c.get("chunk_id") or c.get("id") or "" for c in json.loads(all_chunks_path.read_text(encoding="utf-8"))}
        all_chunks_ids.discard("")
    image_chunks_ids = None
    if image_chunks_path.exists():
        image_chunks_ids = {im.get("id") or "" for im in json.loads(image_chunks_path.read_text(encoding="utf-8"))}
        image_chunks_ids.discard("")

    report = evaluate_stage3_system(
        client=client,
        benchmark_embs=benchmark_embs,
        rag_svc=rag_svc,
        all_chunks_ids=all_chunks_ids,
        image_chunks_ids=image_chunks_ids,
        self_query_n=self_query_n,
    )

    reports_dir.mkdir(parents=True, exist_ok=True)
    out_json = reports_dir / "stage3_evaluation_report.json"
    out_md = reports_dir / "stage3_evaluation_report.md"
    out_checklist = reports_dir / "stage3_human_spotcheck_checklist.md"

    with open(out_json, "w", encoding="utf-8") as f_out:
        json.dump(report, f_out, ensure_ascii=False, indent=2)
    write_stage3_reports(report, out_md, out_checklist)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stage 3 ChromaDB Vector Space & Runtime Consistency Audit")
    parser.add_argument("--chroma-dir", type=Path, default=CHROMA_DIR)
    parser.add_argument("--all-chunks", type=Path, default=ALL_CHUNKS_PATH)
    parser.add_argument("--image-chunks", type=Path, default=IMAGE_CHUNKS_PATH)
    parser.add_argument("--benchmark-embs", type=Path, default=BENCHMARK_EMBS_PATH)
    parser.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)
    parser.add_argument("--self-query-n", type=int, default=20)
    args = parser.parse_args()

    res = run_stage3_evaluation(
        args.chroma_dir,
        args.all_chunks,
        args.image_chunks,
        args.benchmark_embs,
        args.reports_dir,
        self_query_n=args.self_query_n,
    )
    print("=== STAGE 3 VECTOR SPACE & RUNTIME AUDIT SUMMARY ===")
    print(f"DQI-S3 Score        : {res['dqi_s3']['overall_dqi_s3']}/100 (Projected after fix: {res['remediation_projection']['after_dqi_s3']}/100)")
    print(f"Pillars             : {res['dqi_s3']['pillars']}")
    for cname in ("qwen3_text", "jina_code", "book_images"):
        cr = res["stage_3_1_collections"][cname]
        print(f"  {cname:11s}       : count={cr['count']}, dim={cr['expected_dim']}, unnorm={cr['unnormalized_vectors_count']}, svd_part={cr.get('spectral_participation_ratio')}, sq_zero={cr['self_query_rank1_zero_dist_rate_pct']}%, ann_r5={cr.get('hnsw_ann_recall_at_5_pct')}%, roc_auc={cr.get('roc_auc_signal_vs_null')}, opt_cos={cr.get('optimal_cos_threshold_f1')}")
    mg = res.get("stage_3_1_metadata_geometry") or {}
    if mg:
        print(f"Metadata & CrossLang: img_empty_cap={mg.get('book_images_empty_caption_count')}/{mg.get('book_images_total_audited')} ({mg.get('book_images_empty_caption_pct')}%), cos(vi,en)={mg.get('centroid_cos_vi_en')}, sep={mg.get('inter_to_intra_language_separability')}")
    gap = res["stage_3_2_runtime_embedding_gap"]
    print(f"Runtime vs Offline  : cos_qwen={gap.get('qwen3_real_vs_hash_mean_cos')}, hash_top5={gap.get('top_k_mean_overlap_recall_pct')}%, lex_top5={gap.get('lexical_top5_mean_overlap_recall_pct')}% (CI {gap.get('lexical_top5_overlap_bootstrap_ci_95')}), hash_pass_040={gap.get('hash_queries_silently_passing_040_pct')}%, hub_max(real/hash)=({gap.get('real_max_top5_hub_occurrence')}/{gap.get('hash_max_top5_hub_occurrence')})")
    ctr = res["stage_3_2_runtime_contracts"]
    print(f"Runtime Contracts   : orth_sim={ctr['orthogonal_cos0_similarity_score']}, hijack={ctr['cache_hijacked_short_tokens']}, code_where={ctr['coll_code_applies_language_where_filter']}, unaccent_miss={ctr.get('unaccented_vi_expansion_miss_count')}/{ctr.get('unaccented_vi_expansion_probes')}, math_cs_excl={ctr.get('math_cs_chunks_blindly_excluded_by_default_filter')}, ghost_inst={ctr.get('ghost_instructor_upload_missing_from_db')}/{ctr.get('instructor_log_entries_count')}, md5_avalanche={ctr.get('md5_avalanche_mean_abs_cos')}, know_overlap_bug={ctr.get('knowledge_split_ignores_overlap')}, know_md5={ctr.get('knowledge_upload_uses_md5_hash')}")
    img = res["stage_3_2_book_images_audit"]
    print(f"Book Images 36q     : kw_hit={img.get('keyword_hit_queries_pct')}% (empty_cap={img.get('keyword_empty_caption_hits')}) vs dense_hit={img.get('dense_hit_queries_pct')}% (sim_mean={img.get('dense_top1_similarity_mean')}, empty_cap={img.get('dense_empty_caption_hits')})")
    sys.exit(0)
