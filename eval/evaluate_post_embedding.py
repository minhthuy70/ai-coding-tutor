# -*- coding: utf-8 -*-
"""
Post-Embedding Dual-Encoder Retrieval & Vector Quality Evaluation Script
========================================================================
Chạy sau khi hoàn tất Embedding trên Kaggle GPU (hoặc local) để:
  1. Kiểm toán chất lượng vector đầu ra (`qwen3_text_vectors.jsonl`, `jina_code_vectors.jsonl`,
     `book_images_vectors.jsonl`): số lượng, dimension parity, 0 NaN/Inf, L2 normalization, ID overlap.
  2. Đánh giá hiệu năng truy xuất Dual-Encoder + RRF (k0=60) trên bộ benchmark
     (`data/04_benchmark/eval_queries_100_331docs.json`):
       - Doc_Hit@1/3/5, Doc_Recall@10, Doc_MRR@5, Doc_NDCG@5
       - Span_Hit@1/3/5, Span_MRR@5, Span_NDCG@5, Frag_Penalty% (khi có --chunks-file)
       - Phân rã chi tiết theo Ngôn ngữ (vi/en), Modality và Category.
  3. Hỗ trợ đánh giá:
       - Một bộ embeddings đơn lẻ (`--embeddings-dir data/08_rag_dataset/embeddings`)
       - Hoặc nhiều thư mục phương pháp chunking cùng lúc (`--compare-dir ...`) -> xuất bảng xếp hạng.

Tối ưu bộ nhớ: đọc streaming từng dòng JSONL sang ma trận `float16` (~180 MB RAM cho 90k vectors).
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import math
import re
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_EMBEDDINGS_DIR = BASE_DIR / "data" / "08_rag_dataset" / "embeddings"
DEFAULT_QUERIES_FILE = (
    BASE_DIR / "benchmark" / "eval_queries_100_331docs.json"
    if (BASE_DIR / "benchmark" / "eval_queries_100_331docs.json").exists()
    else BASE_DIR / "data" / "04_benchmark" / "eval_queries_100_331docs.json"
)
DEFAULT_QUERY_EMB_CACHE = DEFAULT_QUERIES_FILE.parent / "eval_queries_100_331docs_embeddings.json"
DEFAULT_CHUNKS_FILE = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "all_chunks_json.json"
DEFAULT_OUT_DIR = BASE_DIR / "reports" / "post_embedding_eval"

QWEN_MODEL = "Qwen/Qwen3-Embedding-0.6B"
JINA_MODEL = "jinaai/jina-embeddings-v2-base-code"
QWEN_INSTRUCT = (
    "Given a programming tutoring question, retrieve relevant textbook explanations, "
    "syntax specifications, or debugging passages."
)
RE_CONTEXT_PREFIX = re.compile(
    r"^[ \t]*>[ \t]*\[(?:Ngữ cảnh|Tài liệu|Context):[^\n]*\](?:[ \t]*\r?\n)*",
    re.IGNORECASE,
)


def norm_doc_id(raw_doc: str) -> str:
    if not raw_doc:
        return ""
    return Path(str(raw_doc)).stem


def norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", RE_CONTEXT_PREFIX.sub("", text or "")).strip()


def compute_ndcg(rels: List[float], k: int, total_rel: int = 1) -> float:
    dcg = sum(r / math.log2(i + 2) for i, r in enumerate(rels[:k]))
    idcg = sum(1.0 / math.log2(i + 2) for i in range(min(k, max(1, total_rel))))
    return dcg / idcg if idcg > 0 else 0.0


def extract_evidence_intervals(ev_norm: str, raw_chunk_text: str) -> List[Tuple[int, int]]:
    """Tìm tất cả khoảng ký tự [start, end) trên ev_norm được bao phủ bởi raw_chunk_text."""
    if not ev_norm or not raw_chunk_text:
        return []
    ctext = norm_ws(raw_chunk_text)
    if not ctext:
        return []
    if ev_norm in ctext:
        return [(0, len(ev_norm))]

    ev_len = len(ev_norm)
    anchor_len = min(24, max(8, ev_len // 4))
    step = max(6, anchor_len // 2)
    has_anchor = any(
        ev_norm[pos : pos + anchor_len] in ctext
        for pos in range(0, max(1, ev_len - anchor_len + 1), step)
    )
    if not has_anchor:
        return []

    min_match = min(24, max(12, ev_len // 5))
    sm = difflib.SequenceMatcher(None, ev_norm, ctext, autojunk=False)
    return [(b.a, b.a + b.size) for b in sm.get_matching_blocks() if b.size >= min_match]


def merge_intervals_len(intervals: List[Tuple[int, int]]) -> int:
    """Hợp các khoảng ký tự [start, end) không đếm trùng và trả về tổng số ký tự được phủ."""
    if not intervals:
        return 0
    sorted_iv = sorted(intervals)
    cur_s, cur_e = sorted_iv[0]
    total = 0
    for s, e in sorted_iv[1:]:
        if s <= cur_e:
            if e > cur_e:
                cur_e = e
        else:
            total += cur_e - cur_s
            cur_s, cur_e = s, e
    total += cur_e - cur_s
    return total


def find_vector_files(emb_dir: Path, subdir: str, filename: str) -> List[Path]:
    """Tìm file JSONL đơn hoặc các file shard `*_part*.jsonl` (tránh giới hạn 2 GiB GitHub LFS)."""
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    for parent in (
        emb_dir / subdir,
        emb_dir,
        emb_dir / "embeddings" / subdir,
        emb_dir / "embeddings",
    ):
        single = parent / filename
        if single.exists() and single.is_file():
            return [single]
        parts = sorted(parent.glob(f"{stem}_part*{suffix}"))
        if parts:
            return parts
    return []


def find_vector_file(emb_dir: Path, subdir: str, filename: str) -> Optional[Path]:
    files = find_vector_files(emb_dir, subdir, filename)
    return files[0] if files else None


def find_compact_pair(emb_dir: Path, subdir: str) -> Optional[Tuple[Path, Path]]:
    for base in (emb_dir / subdir, emb_dir / "embeddings" / subdir, emb_dir, emb_dir / "embeddings"):
        nf, mf = base / "vectors.fp16.npy", base / "meta.jsonl"
        if nf.exists() and mf.exists():
            return nf, mf
    return None


def _compute_matrix_audit_stats(
    source_path: str,
    cids: List[str],
    dids: List[str],
    mat: np.ndarray,
    expected_dim: int,
    load_sec: float,
    dim_errors: int = 0,
    nan_inf_errors: int = 0,
    l2_outliers: int = 0,
    duplicate_ids: int = 0,
    mean_l2_norm: Optional[float] = None,
) -> Dict[str, Any]:
    mean_pair_cos = None
    if len(mat) >= 10:
        sample_n = min(1000, len(mat))
        rng = np.random.default_rng(42)
        s_idx = rng.choice(len(mat), size=sample_n, replace=False)
        s_mat = mat[s_idx].astype(np.float32)
        mean_vec = s_mat.mean(axis=0)
        mean_pair_cos = round(float(np.dot(mean_vec, mean_vec)), 4)

    if mean_l2_norm is None and len(mat) > 0:
        norms = np.linalg.norm(mat[: min(5000, len(mat))].astype(np.float32), axis=1)
        mean_l2_norm = round(float(np.mean(norms)), 6)

    return {
        "present": True,
        "path": source_path,
        "count": len(cids),
        "unique_docs": len({d for d in dids if d}),
        "expected_dim": expected_dim,
        "dim_errors": dim_errors,
        "nan_inf_errors": nan_inf_errors,
        "l2_norm_outliers_gt5e3": l2_outliers,
        "duplicate_ids": duplicate_ids,
        "mean_l2_norm": mean_l2_norm or 0.0,
        "isotropy_mean_cosine": mean_pair_cos,
        "load_sec": round(load_sec, 2),
    }


def load_compact_fp16_vectors(npy_path: Path, meta_path: Path, expected_dim: int) -> Tuple[List[str], List[str], np.ndarray, Dict[str, Any]]:
    t0 = time.perf_counter()
    mat = np.load(npy_path).astype(np.float16, copy=False)
    metas = [json.loads(l) for l in meta_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    cids = [str(m.get("chunk_id") or m.get("id") or "") for m in metas]
    dids = [norm_doc_id(m.get("source_file") or m.get("doc_id") or "") for m in metas]

    dim_errors = 0 if (len(mat) == 0 or (mat.ndim == 2 and mat.shape[1] == expected_dim)) else len(mat)
    nan_inf_errors = int(np.sum(~np.all(np.isfinite(mat), axis=1))) if len(mat) > 0 else 0
    norms = np.linalg.norm(mat.astype(np.float32), axis=1) if len(mat) > 0 else np.array([], dtype=np.float32)
    l2_outliers = int(np.sum(np.abs(norms - 1.0) > 5e-3)) if len(norms) > 0 else 0
    duplicate_ids = len(cids) - len(set(cids))

    stats = _compute_matrix_audit_stats(
        source_path=str(npy_path),
        cids=cids,
        dids=dids,
        mat=mat,
        expected_dim=expected_dim,
        load_sec=time.perf_counter() - t0,
        dim_errors=dim_errors,
        nan_inf_errors=nan_inf_errors,
        l2_outliers=l2_outliers,
        duplicate_ids=duplicate_ids,
        mean_l2_norm=round(float(np.mean(norms)), 6) if len(norms) > 0 else 0.0,
    )
    return cids, dids, mat, stats


def load_collection_vectors(emb_dir: Path, subdir: str, jsonl_filename: str, expected_dim: int) -> Tuple[List[str], List[str], np.ndarray, Dict[str, Any]]:
    pair = find_compact_pair(emb_dir, subdir)
    if pair is not None:
        return load_compact_fp16_vectors(pair[0], pair[1], expected_dim)
    return stream_load_jsonl_vectors(find_vector_files(emb_dir, subdir, jsonl_filename), expected_dim)


def stream_load_jsonl_vectors(
    jsonl_path: Optional[Union[Path, List[Path]]],
    expected_dim: int,
) -> Tuple[List[str], List[str], np.ndarray, Dict[str, Any]]:
    """
    Đọc streaming file JSONL vector (hỗ trợ cả file đơn lẫn shard `*_part*.jsonl`) để tiết kiệm RAM.
    Trả về (chunk_ids, doc_ids, matrix_fp16, quality_stats).
    """
    raw_paths = [jsonl_path] if isinstance(jsonl_path, Path) else list(jsonl_path or [])
    paths = [p for p in raw_paths if p is not None and p.exists()]
    if not paths:
        return [], [], np.zeros((0, expected_dim), dtype=np.float16), {"present": False, "count": 0}

    t0 = time.perf_counter()
    cids: List[str] = []
    dids: List[str] = []
    vecs_chunks: List[np.ndarray] = []
    buf: List[List[float]] = []

    dim_errors = 0
    nan_inf_errors = 0
    l2_outliers = 0
    norms_sample: List[float] = []
    seen_ids = set()
    duplicate_ids = 0

    for p in paths:
        with open(p, "r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                rec = json.loads(line)
                cid = str(rec.get("chunk_id") or rec.get("id") or "")
                if cid in seen_ids:
                    duplicate_ids += 1
                seen_ids.add(cid)

                meta = rec.get("metadata", {})
                raw_src = (
                    rec.get("source_file")
                    or meta.get("source_file")
                    or meta.get("doc_name")
                    or meta.get("source_doc")
                    or rec.get("doc_id")
                    or ""
                )
                did = norm_doc_id(raw_src)

                vec = rec.get("vector") or []
                if len(vec) != expected_dim:
                    dim_errors += 1
                    continue

                arr = np.asarray(vec, dtype=np.float32)
                if not np.all(np.isfinite(arr)):
                    nan_inf_errors += 1
                    continue

                norm = float(np.linalg.norm(arr))
                if abs(norm - 1.0) > 5e-3:
                    l2_outliers += 1
                if len(norms_sample) < 5000:
                    norms_sample.append(norm)

                if norm > 1e-9:
                    arr = arr / norm

                cids.append(cid)
                dids.append(did)
                buf.append(arr.astype(np.float16))

                if len(buf) >= 2048:
                    vecs_chunks.append(np.vstack(buf))
                    buf.clear()

    if buf:
        vecs_chunks.append(np.vstack(buf))

    mat = np.vstack(vecs_chunks) if vecs_chunks else np.zeros((0, expected_dim), dtype=np.float16)

    # Isotropy check trên tối đa 1,000 vector mẫu
    mean_pair_cos = None
    if len(mat) >= 10:
        sample_n = min(1000, len(mat))
        rng = np.random.default_rng(42)
        s_idx = rng.choice(len(mat), size=sample_n, replace=False)
        s_mat = mat[s_idx].astype(np.float32)
        mean_vec = s_mat.mean(axis=0)
        mean_pair_cos = round(float(np.dot(mean_vec, mean_vec)), 4)

    stats = {
        "present": True,
        "path": str(paths[0]) if len(paths) == 1 else ", ".join(str(p) for p in paths),
        "count": len(cids),
        "unique_docs": len({d for d in dids if d}),
        "expected_dim": expected_dim,
        "dim_errors": dim_errors,
        "nan_inf_errors": nan_inf_errors,
        "l2_norm_outliers_gt5e3": l2_outliers,
        "duplicate_ids": duplicate_ids,
        "mean_l2_norm": round(float(np.mean(norms_sample)), 6) if norms_sample else 0.0,
        "isotropy_mean_cosine": mean_pair_cos,
        "load_sec": round(time.perf_counter() - t0, 2),
    }
    return cids, dids, mat, stats


def load_or_compute_query_embeddings(
    queries: List[Dict[str, Any]],
    cache_path: Path,
    need_qwen: bool,
    need_jina: bool,
    encode_missing: bool,
    device: str,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Trả về (q_qwen [N, 1024], q_jina [N, 768]) đã chuẩn hóa L2.
    Tự động tái sử dụng cache nếu đủ IDs; chỉ load model khi cần và có --encode-queries.
    """
    cached: Dict[str, Any] = {}
    if cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))

    qids = [str(q.get("id", f"q_{i}")) for i, q in enumerate(queries)]
    has_all_qwen = (not need_qwen) or all(
        qid in cached and len(cached[qid].get("qwen3", [])) == 1024 for qid in qids
    )
    has_all_jina = (not need_jina) or all(
        qid in cached and len(cached[qid].get("jina", [])) == 768 for qid in qids
    )

    if (not has_all_qwen or not has_all_jina) and not encode_missing:
        raise RuntimeError(
            f"Chưa có cache query embeddings tại {cache_path}. "
            "Hãy chạy lại với cờ `--encode-queries` (hoặc truyền `--query-embeddings <file.json>`) "
            "để mã hóa 100 câu hỏi một lần duy nhất rồi tự động lưu cache."
        )

    if not has_all_qwen or not has_all_jina:
        import torch
        from transformers import AutoConfig, AutoModel, AutoTokenizer

        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"Đang mã hóa {len(queries)} câu hỏi benchmark trên {device} (chỉ chạy 1 lần rồi lưu cache)...")

        if not has_all_qwen and need_qwen:
            tok = AutoTokenizer.from_pretrained(QWEN_MODEL, padding_side="left")
            dtype = torch.float16 if device == "cuda" else torch.float32
            mod = AutoModel.from_pretrained(QWEN_MODEL, torch_dtype=dtype).to(device).eval()

            q_texts = [f"Instruct: {QWEN_INSTRUCT}\nQuery: {q['query']}" for q in queries]
            vecs = []
            with torch.no_grad():
                for i in range(0, len(q_texts), 16):
                    batch = q_texts[i : i + 16]
                    inp = tok(batch, padding=True, truncation=True, max_length=512, return_tensors="pt").to(device)
                    out = mod(**inp).last_hidden_state
                    if bool((inp["attention_mask"][:, -1].sum() == inp["attention_mask"].shape[0]).item()):
                        pooled = out[:, -1]
                    else:
                        sl = inp["attention_mask"].sum(dim=1) - 1
                        pooled = out[torch.arange(out.shape[0], device=device), sl]
                    emb = torch.nn.functional.normalize(pooled.float(), p=2, dim=1).cpu().tolist()
                    vecs.extend(emb)

            for qid, v in zip(qids, vecs):
                cached.setdefault(qid, {})["qwen3"] = v
            del mod, tok
            if device == "cuda":
                torch.cuda.empty_cache()

        if not has_all_jina and need_jina:
            import transformers.pytorch_utils as _pu

            if not hasattr(_pu, "find_pruneable_heads_and_indices"):
                _pu.find_pruneable_heads_and_indices = lambda h, n, s, a: (set(), torch.arange(n * s))
            j_tok = AutoTokenizer.from_pretrained(JINA_MODEL, trust_remote_code=True)
            j_cfg = AutoConfig.from_pretrained(JINA_MODEL, trust_remote_code=True)
            for k, v in [("is_decoder", False), ("add_cross_attention", False), ("chunk_size_feed_forward", 0), ("pruned_heads", set()), ("use_return_dict", True)]:
                if not hasattr(j_cfg, k):
                    setattr(j_cfg, k, v)
            j_cfg.attn_implementation = "eager"
            j_mod = AutoModel.from_pretrained(
                JINA_MODEL, config=j_cfg, trust_remote_code=True, attn_implementation="eager", low_cpu_mem_usage=False
            ).to(device).eval()
            for lyr in j_mod.encoder.layer:
                lyr.attention.self.attn_implementation = "eager"
            j_mod.embeddings.position_ids = torch.arange(j_cfg.max_position_embeddings, dtype=torch.long, device=device).expand((1, -1))
            j_mod.embeddings.token_type_ids = torch.zeros((1, j_cfg.max_position_embeddings), dtype=torch.long, device=device)
            if not hasattr(j_mod, "get_extended_attention_mask"):
                j_mod.get_extended_attention_mask = lambda m, s, dtype=None: (1.0 - m[:, None, None, :].to(dtype=j_mod.dtype)) * torch.finfo(j_mod.dtype).min
            if not hasattr(j_mod, "get_head_mask"):
                j_mod.get_head_mask = lambda hm, nl: [None] * nl

            q_texts = [q["query"] for q in queries]
            vecs = []
            with torch.no_grad():
                for i in range(0, len(q_texts), 16):
                    batch = q_texts[i : i + 16]
                    inp = j_tok(batch, padding=True, truncation=True, max_length=512, return_token_type_ids=False, return_tensors="pt").to(device)
                    inp["token_type_ids"] = torch.zeros_like(inp["input_ids"])
                    inp["position_ids"] = torch.arange(inp["input_ids"].shape[1], device=device).unsqueeze(0).expand_as(inp["input_ids"])
                    out = j_mod(**inp).last_hidden_state
                    mask = inp["attention_mask"].unsqueeze(-1).expand(out.size()).float()
                    pooled = torch.sum(out.float() * mask, 1) / torch.clamp(mask.sum(1), min=1e-9)
                    emb = torch.nn.functional.normalize(pooled, p=2, dim=1).cpu().tolist()
                    vecs.extend(emb)

            for qid, v in zip(qids, vecs):
                cached.setdefault(qid, {})["jina"] = v
            del j_mod, j_tok
            if device == "cuda":
                torch.cuda.empty_cache()

        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cached, ensure_ascii=False), encoding="utf-8")
        print(f"✅ Đã lưu cache query embeddings tại: {cache_path}")

    q_qwen = np.asarray([cached[qid].get("qwen3", [0.0] * 1024) for qid in qids], dtype=np.float32) if need_qwen else np.zeros((len(queries), 1024), dtype=np.float32)
    q_jina = np.asarray([cached[qid].get("jina", [0.0] * 768) for qid in qids], dtype=np.float32) if need_jina else np.zeros((len(queries), 768), dtype=np.float32)
    return q_qwen, q_jina


def top_n_search(q_mat: np.ndarray, c_mat_fp16: np.ndarray, cids: List[str], dids: List[str], top_n: int = 50) -> List[List[Tuple[str, str, float]]]:
    if len(cids) == 0:
        return [[] for _ in range(len(q_mat))]

    n_q, n_c = len(q_mat), len(cids)
    sims = np.empty((n_q, n_c), dtype=np.float32)
    for start in range(0, n_c, 16384):
        end = min(n_c, start + 16384)
        blk = c_mat_fp16[start:end].astype(np.float32)
        sims[:, start:end] = q_mat @ blk.T

    k = min(top_n, n_c)
    results = []
    for qi in range(n_q):
        idxs = np.argpartition(-sims[qi], k - 1)[:k]
        idxs = idxs[np.argsort(-sims[qi][idxs])]
        results.append([(cids[idx], dids[idx], float(sims[qi][idx])) for idx in idxs])
    return results


def evaluate_single_embedding_dir(
    label: str,
    emb_dir: Path,
    queries: Optional[List[Dict[str, Any]]],
    query_cache: Path,
    chunks_text_map: Dict[str, str],
    encode_queries: bool,
    audit_only: bool,
    device: str,
    rrf_k0: int = 60,
    top_n: int = 50,
) -> Dict[str, Any]:
    q_cids, q_dids, q_mat, q_stats = load_collection_vectors(emb_dir, "qwen3_text", "qwen3_text_vectors.jsonl", 1024)
    j_cids, j_dids, j_mat, j_stats = load_collection_vectors(emb_dir, "jina_code", "jina_code_vectors.jsonl", 768)
    i_cids, _, _, i_stats = load_collection_vectors(emb_dir, "book_images", "book_images_vectors.jsonl", 1024)

    overlap_tc = len(set(q_cids) & set(j_cids))

    report: Dict[str, Any] = {
        "label": label,
        "embeddings_dir": str(emb_dir),
        "vector_audit": {
            "qwen3_text": q_stats,
            "jina_code": j_stats,
            "book_images": i_stats,
            "total_vectors": len(q_cids) + len(j_cids) + len(i_cids),
            "text_code_id_overlap": overlap_tc,
        },
    }

    if audit_only or not queries:
        return report

    q_qwen, q_jina = load_or_compute_query_embeddings(
        queries,
        cache_path=query_cache,
        need_qwen=len(q_cids) > 0,
        need_jina=len(j_cids) > 0,
        encode_missing=encode_queries,
        device=device,
    )

    t0 = time.perf_counter()
    q_top = top_n_search(q_qwen, q_mat, q_cids, q_dids, top_n=top_n)
    j_top = top_n_search(q_jina, j_mat, j_cids, j_dids, top_n=top_n)
    search_sec = round(time.perf_counter() - t0, 3)

    doc_to_cids: Dict[str, List[str]] = defaultdict(list)
    if chunks_text_map:
        for cid, did in zip(q_cids, q_dids):
            if did:
                doc_to_cids[did].append(cid)
        for cid, did in zip(j_cids, j_dids):
            if did:
                doc_to_cids[did].append(cid)

    per_query = []
    for qi, q in enumerate(queries):
        scores: Dict[str, float] = {}
        max_sim: Dict[str, float] = {}
        doc_map: Dict[str, str] = {}

        for cand_list in (q_top[qi], j_top[qi]):
            for rank, (cid, did, sim) in enumerate(cand_list, start=1):
                scores[cid] = scores.get(cid, 0.0) + 1.0 / (rrf_k0 + rank)
                doc_map[cid] = did
                if cid not in max_sim or sim > max_sim[cid]:
                    max_sim[cid] = sim

        ranked_cids = sorted(scores.keys(), key=lambda c: (-scores[c], -max_sim.get(c, -1.0), c))[:20]

        exp_raw = q.get("expected_doc_ids") or ([q["ground_truth_source"]] if q.get("ground_truth_source") else [])
        exp_docs = {norm_doc_id(d) for d in exp_raw if d}
        ev = norm_ws(q.get("gold_evidence", ""))

        dedup_docs = []
        seen_d = set()
        for cid in ranked_cids:
            did = doc_map[cid]
            if did not in seen_d:
                seen_d.add(did)
                dedup_docs.append(did)

        doc_rels = [1.0 if d in exp_docs else 0.0 for d in dedup_docs]
        doc_h1 = 1.0 if dedup_docs[:1] and dedup_docs[0] in exp_docs else 0.0
        doc_h3 = 1.0 if any(d in exp_docs for d in dedup_docs[:3]) else 0.0
        doc_h5 = 1.0 if any(d in exp_docs for d in dedup_docs[:5]) else 0.0
        doc_r5 = len(set(dedup_docs[:5]) & exp_docs) / max(1, len(exp_docs))
        doc_r10 = len(set(dedup_docs[:10]) & exp_docs) / max(1, len(exp_docs))
        doc_mrr10 = next((1.0 / r for r, d in enumerate(dedup_docs[:10], 1) if d in exp_docs), 0.0)
        doc_ndcg10 = compute_ndcg(doc_rels, 10, max(1, len(exp_docs)))

        has_span_data = bool(ev and chunks_text_map)
        if has_span_data:
            rel_cids = set()
            for did in exp_docs:
                for cid in doc_to_cids.get(did, []):
                    if extract_evidence_intervals(ev, chunks_text_map.get(cid, "")):
                        rel_cids.add(cid)

            top5_cids = ranked_cids[:5]
            top10_cids = ranked_cids[:10]

            if rel_cids:
                hit5 = 1.0 if any(cid in rel_cids for cid in top5_cids) else 0.0
                recall5 = sum(1 for cid in top5_cids if cid in rel_cids) / len(rel_cids)
                mrr10 = next((1.0 / r for r, cid in enumerate(top10_cids, 1) if cid in rel_cids), 0.0)
                chunk_rels_10 = [1.0 if cid in rel_cids else 0.0 for cid in top10_cids]
                ndcg10 = compute_ndcg(chunk_rels_10, 10, len(rel_cids))
            else:
                hit5 = recall5 = mrr10 = ndcg10 = 0.0

            # Evidence Coverage@5: hợp khoảng ký tự theo từng tài liệu trên top-5, không đếm trùng
            iv_by_doc: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
            for cid in top5_cids:
                did = doc_map[cid]
                if did in exp_docs:
                    iv_by_doc[did].extend(extract_evidence_intervals(ev, chunks_text_map.get(cid, "")))
            covered_chars = sum(merge_intervals_len(ivs) for ivs in iv_by_doc.values())
            total_ev_chars = len(ev) * max(1, len(exp_docs))
            ev_cov5 = min(1.0, covered_chars / total_ev_chars)
        else:
            hit5 = recall5 = mrr10 = ndcg10 = ev_cov5 = None

        per_query.append({
            "id": q.get("id", f"q_{qi}"),
            "language": q.get("language", "unknown"),
            "category": q.get("category", "unknown"),
            "expected_modality": q.get("expected_modality", "unknown"),
            "hit@5": hit5,
            "recall@5": recall5,
            "mrr@10": mrr10,
            "ndcg@10": ndcg10,
            "evidence_coverage@5": ev_cov5,
            "doc_hit@1": doc_h1,
            "doc_hit@3": doc_h3,
            "doc_hit@5": doc_h5,
            "doc_recall@5": doc_r5,
            "doc_recall@10": doc_r10,
            "doc_mrr@10": doc_mrr10,
            "doc_ndcg@10": doc_ndcg10,
        })

    def pct(rows, k):
        vals = [r[k] for r in rows if r[k] is not None]
        return round(100.0 * float(np.mean(vals)), 2) if vals else None

    def avg(rows, k):
        vals = [r[k] for r in rows if r[k] is not None]
        return round(float(np.mean(vals)), 4) if vals else None

    def agg_group(rows):
        return {
            "count": len(rows),
            "Hit@5": pct(rows, "hit@5"),
            "Recall@5": pct(rows, "recall@5"),
            "MRR@10": avg(rows, "mrr@10"),
            "nDCG@10": avg(rows, "ndcg@10"),
            "Evidence_Coverage@5": pct(rows, "evidence_coverage@5"),
            "Doc_Hit@1": pct(rows, "doc_hit@1"),
            "Doc_Hit@3": pct(rows, "doc_hit@3"),
            "Doc_Hit@5": pct(rows, "doc_hit@5"),
            "Doc_Recall@5": pct(rows, "doc_recall@5"),
            "Doc_Recall@10": pct(rows, "doc_recall@10"),
            "Doc_MRR@10": avg(rows, "doc_mrr@10"),
            "Doc_nDCG@10": avg(rows, "doc_ndcg@10"),
        }

    report["retrieval_metrics"] = {
        "num_queries": len(per_query),
        "rrf_k0": rrf_k0,
        "search_sec": search_sec,
        "overall": agg_group(per_query),
        "by_language": {
            lang: agg_group([r for r in per_query if r["language"] == lang])
            for lang in sorted({r["language"] for r in per_query})
        },
        "by_category": {
            cat: agg_group([r for r in per_query if r["category"] == cat])
            for cat in sorted({r["category"] for r in per_query})
        },
    }
    report["per_query"] = per_query
    return report


def export_compact_to_jsonl(emb_dir: Path, out_jsonl_dir: Path, max_records_per_shard: int = 60000) -> None:
    """Chuyển đổi định dạng compact_fp16 (.npy + meta.jsonl) sang *_vectors.jsonl (tự cắt shard <= ~1.5GB cho GitHub LFS)."""
    specs = [
        ("qwen3_text", "qwen3_text_vectors.jsonl", "Qwen/Qwen3-Embedding-0.6B", 1024),
        ("jina_code", "jina_code_vectors.jsonl", "jinaai/jina-embeddings-v2-base-code", 768),
        ("book_images", "book_images_vectors.jsonl", "Qwen/Qwen3-Embedding-0.6B", 1024),
    ]
    for subdir, filename, default_model, dim in specs:
        pair = find_compact_pair(emb_dir, subdir)
        if pair is None:
            continue
        nf, mf = pair
        mat = np.load(nf).astype(np.float32)
        metas = [json.loads(l) for l in mf.read_text(encoding="utf-8").splitlines() if l.strip()]
        out_sub = out_jsonl_dir / subdir
        out_sub.mkdir(parents=True, exist_ok=True)
        stem, suffix = Path(filename).stem, Path(filename).suffix
        if len(metas) <= max_records_per_shard:
            shards = [(out_sub / filename, 0, len(metas))]
        else:
            shards = [
                (out_sub / f"{stem}_part{p_idx:02d}{suffix}", s, min(len(metas), s + max_records_per_shard))
                for p_idx, s in enumerate(range(0, len(metas), max_records_per_shard), start=1)
            ]
        for target, s, e in shards:
            with open(target, "w", encoding="utf-8") as fh:
                for m, vec in zip(metas[s:e], mat[s:e].tolist()):
                    rec = {**m, "model_name": m.get("model") or default_model, "embedding_dimension": dim, "vector": vec}
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"Exported {e - s:,} vectors -> {target}")


def has_any_vectors(emb_dir: Path) -> bool:
    return any([
        find_compact_pair(emb_dir, "qwen3_text"),
        find_compact_pair(emb_dir, "jina_code"),
        find_vector_files(emb_dir, "qwen3_text", "qwen3_text_vectors.jsonl"),
        find_vector_files(emb_dir, "jina_code", "jina_code_vectors.jsonl"),
    ])


def main():
    parser = argparse.ArgumentParser(description="Đánh giá chất lượng & retrieval sau khi hoàn tất Embedding.")
    parser.add_argument("--embeddings-dir", type=Path, default=DEFAULT_EMBEDDINGS_DIR, help="Thư mục chứa qwen3_text/ và jina_code/")
    parser.add_argument("--compare-dir", type=Path, default=None, help="Thư mục cha chứa nhiều thư mục con để so sánh đối chiếu")
    parser.add_argument("--queries-file", type=Path, default=DEFAULT_QUERIES_FILE, help="File JSON chứa câu hỏi benchmark")
    parser.add_argument("--query-embeddings", type=Path, default=DEFAULT_QUERY_EMB_CACHE, help="Cache JSON vector câu hỏi")
    parser.add_argument("--chunks-file", type=Path, default=None, help="File JSON chunks để chấm thêm Span_Hit@K")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Thư mục lưu báo cáo đầu ra")
    parser.add_argument("--export-jsonl", type=Path, default=None, help="Xuất compact_fp16 ở --embeddings-dir sang JSONL tại thư mục này")
    parser.add_argument("--encode-queries", action="store_true", help="Tự mã hóa câu hỏi bằng Qwen3/Jina nếu chưa có cache")
    parser.add_argument("--audit-only", action="store_true", help="Chỉ kiểm toán chất lượng vector JSONL (không cần query embeddings)")
    parser.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    parser.add_argument("--rrf-k0", type=int, default=60)
    args = parser.parse_args()

    if args.export_jsonl is not None:
        export_compact_to_jsonl(args.embeddings_dir, args.export_jsonl)
        return

    chunks_text_map: Dict[str, str] = {}
    chunks_candidate = args.chunks_file or (DEFAULT_CHUNKS_FILE if DEFAULT_CHUNKS_FILE.exists() else None)
    if chunks_candidate and chunks_candidate.exists() and not args.audit_only:
        print(f"Đang nạp văn bản chunk từ {chunks_candidate} để chấm Span_Hit@K...")
        raw_c = json.loads(chunks_candidate.read_text(encoding="utf-8"))
        chunks_text_map = {str(c.get("chunk_id") or c.get("id")): c.get("text", "") for c in raw_c}

    queries = None
    if not args.audit_only:
        assert args.queries_file.exists(), f"Không tìm thấy file benchmark: {args.queries_file}"
        queries = json.loads(args.queries_file.read_text(encoding="utf-8"))

    targets: List[Tuple[str, Path]] = []
    compare_root = args.compare_dir
    if compare_root is None and not args.embeddings_dir.exists():
        compare_root = BASE_DIR
    if compare_root is not None:
        for sub in sorted(compare_root.iterdir()):
            if sub.is_dir() and has_any_vectors(sub):
                targets.append((sub.name, sub))
        assert targets, f"Không tìm thấy bộ vectors nào trong {compare_root}"
    else:
        targets.append((args.embeddings_dir.name, args.embeddings_dir))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    all_reports = []
    for label, emb_dir in targets:
        print(f"\n=== ĐANG ĐÁNH GIÁ: {label} ({emb_dir}) ===")
        local_chunks_map = chunks_text_map
        if not local_chunks_map and not args.audit_only:
            for cand_json in (emb_dir / f"{emb_dir.name}.json", emb_dir.parent / f"{emb_dir.parent.name}.json"):
                if cand_json.exists() and cand_json.is_file():
                    print(f"Đang nạp văn bản chunk từ {cand_json} để chấm Evidence Coverage@5 & Hit@5...")
                    raw_c = json.loads(cand_json.read_text(encoding="utf-8"))
                    local_chunks_map = {str(c.get("chunk_id") or c.get("id")): c.get("text", "") for c in raw_c}
                    break
        rep = evaluate_single_embedding_dir(
            label=label,
            emb_dir=emb_dir,
            queries=queries,
            query_cache=args.query_embeddings,
            chunks_text_map=local_chunks_map,
            encode_queries=args.encode_queries,
            audit_only=args.audit_only,
            device=args.device,
            rrf_k0=args.rrf_k0,
        )
        all_reports.append(rep)
        pq = rep.pop("per_query", None)
        (args.out_dir / f"eval_{label}.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
        if pq is not None:
            (args.out_dir / f"per_query_{label}.json").write_text(json.dumps(pq, indent=2, ensure_ascii=False), encoding="utf-8")

    # Tổng hợp bảng so sánh Markdown & CSV
    md_lines = ["# Báo cáo Đánh giá Post-Embedding", ""]
    if args.audit_only:
        md_lines.extend([
            "| Target | Qwen3 Text | Jina Code | Book Images | Total Vectors | Dim/NaN/L2 Errors |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
        ])
        for r in all_reports:
            va = r["vector_audit"]
            errs = sum(va[k].get("dim_errors", 0) + va[k].get("nan_inf_errors", 0) + va[k].get("l2_norm_outliers_gt5e3", 0) for k in ("qwen3_text", "jina_code", "book_images") if va[k].get("present"))
            md_lines.append(
                f"| `{r['label']}` | {va['qwen3_text']['count']:,} | {va['jina_code']['count']:,} | {va['book_images']['count']:,} | {va['total_vectors']:,} | {errs} |"
            )
    else:
        all_reports.sort(
            key=lambda x: (
                -(x["retrieval_metrics"]["overall"].get("nDCG@10") if x["retrieval_metrics"]["overall"].get("nDCG@10") is not None else x["retrieval_metrics"]["overall"]["Doc_nDCG@10"]),
                x["label"],
            )
        )
        cols = [
            "label", "total_vectors",
            "Hit@5", "Recall@5", "MRR@10", "nDCG@10", "Evidence_Coverage@5",
            "Doc_Hit@5", "Doc_Recall@5", "Doc_MRR@10", "Doc_nDCG@10",
        ]
        with open(args.out_dir / "summary_comparison.csv", "w", encoding="utf-8", newline="") as cf:
            w = csv.DictWriter(cf, fieldnames=cols)
            w.writeheader()
            for r in all_reports:
                ov = r["retrieval_metrics"]["overall"]
                w.writerow({"label": r["label"], "total_vectors": r["vector_audit"]["total_vectors"], **{c: ov.get(c) for c in cols[2:]}})

        def fmt_pct(val):
            return f"{val}%" if val is not None else "N/A"

        def fmt_flt(val):
            return f"{val:.4f}" if val is not None else "N/A"

        md_lines.extend([
            "| Target | Vectors | Hit@5 | Recall@5 | MRR@10 | nDCG@10 | Evidence Coverage@5 | Doc Hit@5 | Doc MRR@10 | Doc nDCG@10 |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ])
        for r in all_reports:
            ov = r["retrieval_metrics"]["overall"]
            md_lines.append(
                f"| `{r['label']}` | {r['vector_audit']['total_vectors']:,} | "
                f"{fmt_pct(ov['Hit@5'])} | {fmt_pct(ov['Recall@5'])} | "
                f"{fmt_flt(ov['MRR@10'])} | {fmt_flt(ov['nDCG@10'])} | "
                f"{fmt_pct(ov['Evidence_Coverage@5'])} | "
                f"{fmt_pct(ov['Doc_Hit@5'])} | {fmt_flt(ov['Doc_MRR@10'])} | {fmt_flt(ov['Doc_nDCG@10'])} |"
            )

    md_text = "\n".join(md_lines)
    (args.out_dir / "SUMMARY.md").write_text(md_text, encoding="utf-8")
    print("\n" + md_text)
    print(f"\n✅ Đã xuất báo cáo đánh giá tại: {args.out_dir}")


if __name__ == "__main__":
    main()
