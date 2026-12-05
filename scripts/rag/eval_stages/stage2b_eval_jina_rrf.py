# -*- coding: utf-8 -*-
"""
Stage 2B (GPU): Encode code-routed chunks (code_ratio >= 0.5) with Jina Code,
fuse with Stage 2A Qwen3 Top-50 via RRF (k0=60), and evaluate at BOTH:
  1. Deduplicated Document-level (Doc_Hit@1/3/5, Doc_MRR@5, Doc_NDCG@5, Doc_Recall@10)
  2. Verbatim Gold-Evidence Span-level (Span_Hit@1/3/5, Span_MRR@5, Span_NDCG@5/10, Span_Recall@10/20)
Outputs per-query metrics for Stage 3 paired bootstrap CI & Wilcoxon/McNemar significance testing.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
from transformers import AutoConfig, AutoModel, AutoTokenizer

from eval_metrics import STRATEGIES, evaluate_ranked_chunks

BASE_DIR = Path(__file__).resolve().parents[3]
JINA_MODEL = "jinaai/jina-embeddings-v2-base-code"
BATCH_SIZE = 8
MAX_LENGTH = 1024
RRF_K0 = 60
TOP_N_CANDIDATES = 50


@torch.no_grad()
def encode_jina(texts: List[str], tok, mod, device: str) -> Tuple[np.ndarray, float]:
    if not texts:
        return np.zeros((0, 768), dtype=np.float32), 0.0
    vecs_list: List[np.ndarray] = []
    truncated = 0
    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]
        raw_lens = [len(ids) for ids in tok(batch, truncation=False)["input_ids"]]
        truncated += sum(1 for ln in raw_lens if ln > MAX_LENGTH)
        inp = tok(batch, padding=True, truncation=True, max_length=MAX_LENGTH, return_token_type_ids=False, return_tensors="pt").to(device)
        inp["token_type_ids"] = torch.zeros_like(inp["input_ids"])
        inp["position_ids"] = torch.arange(inp["input_ids"].shape[1], device=device).unsqueeze(0).expand_as(inp["input_ids"])
        out = mod(**inp).last_hidden_state
        mask = inp["attention_mask"].unsqueeze(-1).expand(out.size()).float()
        v = torch.sum(out * mask, 1) / torch.clamp(mask.sum(1), min=1e-9)
        vecs_list.append(torch.nn.functional.normalize(v, p=2, dim=1).float().cpu().numpy())
    trunc_pct = round(100.0 * truncated / max(1, len(texts)), 2)
    return np.vstack(vecs_list), trunc_pct


def resolve_paths(queries_path: Optional[str], out_dir: Optional[str]) -> Tuple[Path, Path]:
    if queries_path:
        qp = Path(queries_path)
    elif Path("/kaggle/input").exists():
        cands = list(Path("/kaggle/input").rglob("eval_queries_100_nckh.json")) or list(
            Path("/kaggle/input").rglob("eval_queries_100_hard.json")
        )
        assert cands, "Cannot locate eval_queries_100_nckh.json under /kaggle/input"
        qp = cands[0]
    else:
        qp = BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_eval_100" / "eval_queries_100_nckh.json"

    if out_dir:
        od = Path(out_dir)
    elif Path("/kaggle/working").exists():
        od = Path("/kaggle/working/eval_stages")
    else:
        od = BASE_DIR / "data" / "kaggle_chunking_eval" / "eval_stages_out"
    return qp, od


def main():
    parser = argparse.ArgumentParser(description="Stage 2B: Jina Code Retrieval + RRF + Multi-Granularity Eval")
    parser.add_argument("--queries-path", default=None)
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    q_path, out_dir = resolve_paths(args.queries_path, args.out_dir)
    queries = json.loads(q_path.read_text(encoding="utf-8"))

    import transformers.pytorch_utils as _pu
    if not hasattr(_pu, "find_pruneable_heads_and_indices"):
        _pu.find_pruneable_heads_and_indices = lambda h, n, s, a: (set(), torch.arange(n * s))
    tok = AutoTokenizer.from_pretrained(JINA_MODEL, trust_remote_code=True)
    cfg = AutoConfig.from_pretrained(JINA_MODEL, trust_remote_code=True)
    for k, v in [("is_decoder", False), ("add_cross_attention", False), ("chunk_size_feed_forward", 0), ("pruned_heads", set()), ("use_return_dict", True)]:
        if not hasattr(cfg, k):
            setattr(cfg, k, v)
    cfg.attn_implementation = "eager"
    mod = AutoModel.from_pretrained(JINA_MODEL, config=cfg, trust_remote_code=True, attn_implementation="eager", low_cpu_mem_usage=False).to(device).eval()
    for lyr in mod.encoder.layer:
        lyr.attention.self.attn_implementation = "eager"
    mod.embeddings.position_ids = torch.arange(cfg.max_position_embeddings, dtype=torch.long, device=device).expand((1, -1))
    mod.embeddings.token_type_ids = torch.zeros((1, cfg.max_position_embeddings), dtype=torch.long, device=device)
    if not hasattr(mod, "get_extended_attention_mask"):
        mod.get_extended_attention_mask = lambda m, s, device=None: (1.0 - m[:, None, None, :].to(dtype=mod.dtype)) * torch.finfo(mod.dtype).min
    if not hasattr(mod, "get_head_mask"):
        mod.get_head_mask = lambda h, n: [None] * n

    q_vecs, _ = encode_jina([q["query"] for q in queries], tok, mod, device)
    final_results: Dict[str, Any] = {}

    for name in STRATEGIES:
        chunk_file = out_dir / f"chunks_{name}.json"
        qwen_file = out_dir / f"qwen_top50_{name}.json"
        if not chunk_file.exists() or not qwen_file.exists():
            print(f"[SKIP] Missing inputs for {name}")
            continue

        all_chunks = json.loads(chunk_file.read_text(encoding="utf-8"))
        chunk_lookup = {c["id"]: (c["doc_id"], c["text"]) for c in all_chunks}
        code_chunks = [c for c in all_chunks if c["code_ratio"] >= 0.5]

        t0 = time.perf_counter()
        c_vecs, trunc_pct = encode_jina([c["text"] for c in code_chunks], tok, mod, device)
        enc_sec = round(time.perf_counter() - t0, 2)

        sims = q_vecs @ c_vecs.T if code_chunks else np.zeros((len(queries), 0), dtype=np.float32)
        qwen_top50 = json.loads(qwen_file.read_text(encoding="utf-8"))

        ranked_lists: List[List[Tuple[str, str, str]]] = []
        for qi in range(len(queries)):
            scores: Dict[str, float] = {}
            for r, entry in enumerate(qwen_top50[qi], 1):
                cid = entry[0]
                scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K0 + r)
            if code_chunks:
                top_n = min(TOP_N_CANDIDATES, len(code_chunks))
                for r, idx in enumerate(np.argsort(-sims[qi])[:top_n], 1):
                    cid = code_chunks[idx]["id"]
                    scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K0 + r)

            sorted_cids = sorted(scores, key=lambda x: -scores[x])[:TOP_N_CANDIDATES]
            ranked_lists.append([(cid, chunk_lookup[cid][0], chunk_lookup[cid][1]) for cid in sorted_cids if cid in chunk_lookup])

        summary, per_query = evaluate_ranked_chunks(queries, ranked_lists)
        summary["code_chunks"] = len(code_chunks)
        summary["code_truncated_gt1024_pct"] = trunc_pct
        summary["code_encode_sec"] = enc_sec
        final_results[name] = summary

        (out_dir / f"per_query_eval_{name}.json").write_text(json.dumps(per_query, indent=2, ensure_ascii=False), encoding="utf-8")

    (out_dir / "dual_encoder_rrf_results.json").write_text(json.dumps(final_results, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Stage 2B DONE:", json.dumps(final_results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
