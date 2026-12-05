# -*- coding: utf-8 -*-
"""
Stage 2A (GPU): Encode text-routed chunks (code_ratio < 0.5) across all 5 ablation strategies
using Qwen/Qwen3-Embedding-0.6B with official retrieval Instruct prompt & Top-50 candidate export.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

BASE_DIR = Path(__file__).resolve().parents[3]
QWEN_MODEL = "Qwen/Qwen3-Embedding-0.6B"
BATCH_SIZE = 8
MAX_LENGTH = 1024
TOP_N_CANDIDATES = 50
QWEN_TASK_INSTRUCTION = (
    "Given a programming tutoring question, retrieve relevant textbook explanations, "
    "syntax specifications, or debugging passages."
)

STRATEGIES = [
    "1_Fixed_640",
    "2_Recursive_MD_640",
    "3_Recursive_MD_Contextual_640",
    "4_AST_Only_640",
    "5_AST_Contextual_640",
]


def format_qwen_query(query: str) -> str:
    return f"Instruct: {QWEN_TASK_INSTRUCTION}\nQuery: {query}"


def last_token_pool(last_hidden_states: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
    left_padding = attention_mask[:, -1].sum() == attention_mask.shape[0]
    if left_padding:
        return last_hidden_states[:, -1]
    sequence_lengths = attention_mask.sum(dim=1) - 1
    batch_size = last_hidden_states.shape[0]
    return last_hidden_states[torch.arange(batch_size, device=last_hidden_states.device), sequence_lengths]


@torch.no_grad()
def encode_qwen(texts: List[str], tok, mod, device: str) -> Tuple[np.ndarray, float]:
    if not texts:
        return np.zeros((0, 1024), dtype=np.float32), 0.0
    vecs_list: List[np.ndarray] = []
    truncated = 0
    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]
        raw_lens = [len(ids) for ids in tok(batch, truncation=False)["input_ids"]]
        truncated += sum(1 for ln in raw_lens if ln > MAX_LENGTH)
        inp = tok(batch, padding=True, truncation=True, max_length=MAX_LENGTH, return_tensors="pt").to(device)
        out = mod(**inp)
        v = last_token_pool(out.last_hidden_state, inp["attention_mask"])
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
    parser = argparse.ArgumentParser(description="Stage 2A: Qwen3 Text Retrieval Encoding")
    parser.add_argument("--queries-path", default=None)
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    q_path, out_dir = resolve_paths(args.queries_path, args.out_dir)
    queries = json.loads(q_path.read_text(encoding="utf-8"))

    tok = AutoTokenizer.from_pretrained(QWEN_MODEL, padding_side="left")
    mod = AutoModel.from_pretrained(QWEN_MODEL).to(device).eval()

    q_texts = [format_qwen_query(q["query"]) for q in queries]
    t0 = time.perf_counter()
    q_vecs, _ = encode_qwen(q_texts, tok, mod, device)
    q_encode_sec = round(time.perf_counter() - t0, 2)

    telemetry = {"query_encode_sec": q_encode_sec, "strategies": {}}
    for name in STRATEGIES:
        chunk_file = out_dir / f"chunks_{name}.json"
        if not chunk_file.exists():
            print(f"[SKIP] Missing {chunk_file}")
            continue
        chunks = [c for c in json.loads(chunk_file.read_text(encoding="utf-8")) if c["code_ratio"] < 0.5]
        t_c0 = time.perf_counter()
        c_vecs, trunc_pct = encode_qwen([c["text"] for c in chunks], tok, mod, device)
        c_encode_sec = round(time.perf_counter() - t_c0, 2)

        sims = q_vecs @ c_vecs.T if len(chunks) > 0 else np.zeros((len(queries), 0), dtype=np.float32)
        top_n = min(TOP_N_CANDIDATES, len(chunks))
        top50 = []
        for qi in range(len(queries)):
            idxs = np.argsort(-sims[qi])[:top_n]
            top50.append([[chunks[idx]["id"], chunks[idx]["doc_id"], round(float(sims[qi][idx]), 6)] for idx in idxs])

        (out_dir / f"qwen_top50_{name}.json").write_text(json.dumps(top50, ensure_ascii=False), encoding="utf-8")
        telemetry["strategies"][name] = {
            "text_chunks": len(chunks),
            "truncated_gt1024_pct": trunc_pct,
            "encode_sec": c_encode_sec,
        }
        if device == "cuda":
            torch.cuda.empty_cache()
        print(f"Stage 2A DONE: {name} ({len(chunks)} text chunks, trunc={trunc_pct}%, {c_encode_sec}s)")

    (out_dir / "stage2a_telemetry.json").write_text(json.dumps(telemetry, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
