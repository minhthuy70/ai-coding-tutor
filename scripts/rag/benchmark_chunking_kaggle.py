# -*- coding: utf-8 -*-
"""
Dual-Encoder + RRF Chunking Benchmark for Kaggle (GPU T4 / P100).
Mirrors the production RAG pipeline:
  - Text chunks (code_ratio < 0.5) -> Qwen/Qwen3-Embedding-0.6B (1024-d)
  - Code chunks (code_ratio >= 0.5) -> jinaai/jina-embeddings-v2-base-code (768-d)
  - Query -> Dual-Encoder Top-20 each -> RRF (k0 = 60) -> Top-5 metrics
"""

import json
import re
from pathlib import Path
import numpy as np
import tiktoken
import torch
from transformers import AutoConfig, AutoModel, AutoTokenizer

OUTPUT_DIR = Path("/kaggle/working/chunking_eval_results")
QWEN_MODEL_NAME = "Qwen/Qwen3-Embedding-0.6B"
JINA_MODEL_NAME = "jinaai/jina-embeddings-v2-base-code"
BATCH_SIZE = 8
TOP_K = 5
RRF_K0 = 60

ENC = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(ENC.encode(text, disallowed_special=()))


def has_unclosed_code_block(text: str) -> bool:
    return len(re.findall(r"(?m)^```", text)) % 2 != 0


def compute_code_ratio(text: str) -> float:
    lines = text.splitlines()
    if not lines:
        return 0.0
    in_code = False
    code_lines = 0
    for ln in lines:
        if ln.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            code_lines += 1
    return code_lines / len(lines)


def chunk_fixed_tokens(text: str, doc_id: str, max_tokens: int = 500, overlap: int = 50) -> list[dict]:
    tokens = ENC.encode(text, disallowed_special=())
    chunks = []
    step = max(1, max_tokens - overlap)
    for i, start in enumerate(range(0, len(tokens), step)):
        piece = ENC.decode(tokens[start : start + max_tokens]).strip()
        if piece:
            chunks.append({"id": f"{doc_id}__fixed_{i}", "doc_id": doc_id, "text": piece, "code_ratio": compute_code_ratio(piece)})
        if start + max_tokens >= len(tokens):
            break
    return chunks


def chunk_recursive_markdown(text: str, doc_id: str, max_tokens: int = 640) -> list[dict]:
    sections = re.split(r"(?m)(?=^#{1,4}\s+)", text)
    chunks, idx = [], 0
    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue
        if count_tokens(sec) <= max_tokens:
            chunks.append({"id": f"{doc_id}__rec_{idx}", "doc_id": doc_id, "text": sec, "code_ratio": compute_code_ratio(sec)})
            idx += 1
        else:
            buf = ""
            for p in sec.split("\n\n"):
                cand = f"{buf}\n\n{p}".strip() if buf else p
                if count_tokens(cand) <= max_tokens:
                    buf = cand
                else:
                    if buf:
                        chunks.append({"id": f"{doc_id}__rec_{idx}", "doc_id": doc_id, "text": buf, "code_ratio": compute_code_ratio(buf)})
                        idx += 1
                    buf = p if count_tokens(p) <= max_tokens else ENC.decode(ENC.encode(p, disallowed_special=())[:max_tokens])
            if buf:
                chunks.append({"id": f"{doc_id}__rec_{idx}", "doc_id": doc_id, "text": buf, "code_ratio": compute_code_ratio(buf)})
                idx += 1
    return chunks


def chunk_ast_aware_contextual(text: str, doc_id: str, max_tokens: int = 640) -> list[dict]:
    lines = text.splitlines()
    heading_stack, blocks, buf, in_code = [], [], [], False

    def flush_buf():
        nonlocal buf
        content = "\n".join(buf).strip()
        if content:
            ctx = " > ".join(heading_stack) if heading_stack else doc_id
            blocks.append((ctx, content))
        buf = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            buf.append(line)
            continue
        if not in_code and re.match(r"^#{1,4}\s+", stripped):
            flush_buf()
            lvl = len(stripped.split(" ")[0])
            title = stripped.lstrip("#").strip()
            heading_stack = heading_stack[: lvl - 1] + [title]
            buf.append(line)
        else:
            buf.append(line)
    flush_buf()

    chunks = []
    for idx, (ctx, content) in enumerate(blocks):
        header = f"> [Ngữ cảnh: {ctx}]\n\n"
        full = header + content
        if count_tokens(full) <= max_tokens:
            chunks.append({"id": f"{doc_id}__ast_{idx}", "doc_id": doc_id, "text": full, "code_ratio": compute_code_ratio(content)})
        else:
            parts = re.split(r"(?ms)(```.*?```)", content)
            cur, sub_idx = "", 0
            for part in parts:
                if not part.strip():
                    continue
                cand = f"{cur}\n\n{part}".strip() if cur else part
                if count_tokens(header + cand) <= max_tokens:
                    cur = cand
                else:
                    if cur:
                        chunks.append({"id": f"{doc_id}__ast_{idx}_{sub_idx}", "doc_id": doc_id, "text": header + cur, "code_ratio": compute_code_ratio(cur)})
                        sub_idx += 1
                    cur = part
            if cur:
                chunks.append({"id": f"{doc_id}__ast_{idx}_{sub_idx}", "doc_id": doc_id, "text": header + cur, "code_ratio": compute_code_ratio(cur)})
    return chunks


def audit_chunks(chunks: list[dict]) -> dict:
    toks = [count_tokens(c["text"]) for c in chunks]
    unclosed = sum(1 for c in chunks if has_unclosed_code_block(c["text"]))
    short = sum(1 for t in toks if t < 30)
    total = max(1, len(chunks))
    return {
        "total_chunks": len(chunks),
        "mean_tokens": round(float(np.mean(toks)), 2) if toks else 0,
        "max_tokens": int(max(toks)) if toks else 0,
        "unclosed_code_blocks": unclosed,
        "unclosed_code_pct": round(100.0 * unclosed / total, 2),
        "short_chunks_lt30_pct": round(100.0 * short / total, 2),
    }


@torch.no_grad()
def encode_qwen(texts: list[str], tokenizer, model, device: str) -> np.ndarray:
    if not texts:
        return np.zeros((0, 1024), dtype=np.float32)
    all_vecs = []
    for i in range(0, len(texts), BATCH_SIZE):
        inputs = tokenizer(texts[i : i + BATCH_SIZE], padding=True, truncation=True, max_length=1024, return_tensors="pt").to(device)
        outputs = model(**inputs)
        vecs = outputs.last_hidden_state[:, -1, :]
        vecs = torch.nn.functional.normalize(vecs, p=2, dim=1)
        all_vecs.append(vecs.float().cpu().numpy())
    return np.vstack(all_vecs)


@torch.no_grad()
def encode_jina(texts: list[str], tokenizer, model, device: str) -> np.ndarray:
    if not texts:
        return np.zeros((0, 768), dtype=np.float32)
    all_vecs = []
    for i in range(0, len(texts), BATCH_SIZE):
        inputs = tokenizer(texts[i : i + BATCH_SIZE], padding=True, truncation=True, max_length=1024, return_token_type_ids=False, return_tensors="pt").to(device)
        inputs["token_type_ids"] = torch.zeros_like(inputs["input_ids"])
        inputs["position_ids"] = torch.arange(inputs["input_ids"].shape[1], device=device).unsqueeze(0).expand_as(inputs["input_ids"])
        outputs = model(**inputs)
        mask = inputs["attention_mask"].unsqueeze(-1).expand(outputs.last_hidden_state.size()).float()
        vecs = torch.sum(outputs.last_hidden_state * mask, 1) / torch.clamp(mask.sum(1), min=1e-9)
        vecs = torch.nn.functional.normalize(vecs, p=2, dim=1)
        all_vecs.append(vecs.float().cpu().numpy())
    return np.vstack(all_vecs)


def evaluate_dual_encoder_rrf(chunks: list[dict], queries: list[dict], q_tok, q_mod, j_tok, j_mod, device: str) -> dict:
    text_chunks = [c for c in chunks if c["code_ratio"] < 0.5]
    code_chunks = [c for c in chunks if c["code_ratio"] >= 0.5]

    t_vecs = encode_qwen([c["text"] for c in text_chunks], q_tok, q_mod, device)
    c_vecs = encode_jina([c["text"] for c in code_chunks], j_tok, j_mod, device)

    q_texts = [q["query"] for q in queries]
    qt_vecs = encode_qwen(q_texts, q_tok, q_mod, device)
    qc_vecs = encode_jina(q_texts, j_tok, j_mod, device)

    t_sims = qt_vecs @ t_vecs.T if len(text_chunks) else np.zeros((len(queries), 0))
    c_sims = qc_vecs @ c_vecs.T if len(code_chunks) else np.zeros((len(queries), 0))

    hit1, hit3, hit5, mrr5, recall5 = [], [], [], [], []
    for qi, q in enumerate(queries):
        expected_docs = set(q.get("expected_doc_ids", []))
        rrf_scores: dict[str, float] = {}
        chunk_doc_map: dict[str, str] = {}

        if len(text_chunks):
            top_t = np.argsort(-t_sims[qi])[:20]
            for rank, idx in enumerate(top_t, start=1):
                cid = text_chunks[idx]["id"]
                chunk_doc_map[cid] = text_chunks[idx]["doc_id"]
                rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (RRF_K0 + rank)

        if len(code_chunks):
            top_c = np.argsort(-c_sims[qi])[:20]
            for rank, idx in enumerate(top_c, start=1):
                cid = code_chunks[idx]["id"]
                chunk_doc_map[cid] = code_chunks[idx]["doc_id"]
                rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (RRF_K0 + rank)

        ranked_cids = sorted(rrf_scores.keys(), key=lambda x: -rrf_scores[x])[:TOP_K]
        retrieved_docs = [chunk_doc_map[cid] for cid in ranked_cids]

        hit1.append(1.0 if retrieved_docs[:1] and retrieved_docs[0] in expected_docs else 0.0)
        hit3.append(1.0 if any(d in expected_docs for d in retrieved_docs[:3]) else 0.0)
        hit5.append(1.0 if any(d in expected_docs for d in retrieved_docs[:5]) else 0.0)

        rr = 0.0
        for rank, d in enumerate(retrieved_docs[:5], start=1):
            if d in expected_docs:
                rr = 1.0 / rank
                break
        mrr5.append(rr)
        recall5.append(len(set(retrieved_docs[:5]) & expected_docs) / max(1, len(expected_docs)))

    return {
        "num_queries": len(queries),
        "text_chunks": len(text_chunks),
        "code_chunks": len(code_chunks),
        "hit_rate@1": round(100.0 * float(np.mean(hit1)), 2),
        "hit_rate@3": round(100.0 * float(np.mean(hit3)), 2),
        "hit_rate@5": round(100.0 * float(np.mean(hit5)), 2),
        "mrr@5": round(float(np.mean(mrr5)), 4),
        "recall@5": round(100.0 * float(np.mean(recall5)), 2),
    }


def resolve_inputs():
    input_root = Path("/kaggle/input")
    q_matches = list(input_root.rglob("eval_queries_100_hard.json"))
    if not q_matches:
        raise FileNotFoundError(f"Cannot find eval_queries_100_hard.json under {input_root}")
    return sorted(input_root.rglob("*.md")), q_matches[0]


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    md_files, queries_path = resolve_inputs()
    print(f"Found {len(md_files)} MD files. Queries: {queries_path}")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Loading Dual-Encoder ({QWEN_MODEL_NAME} + {JINA_MODEL_NAME}) on {device}...")
    q_tok = AutoTokenizer.from_pretrained(QWEN_MODEL_NAME, padding_side="left")
    q_mod = AutoModel.from_pretrained(QWEN_MODEL_NAME).to(device).eval()

    import transformers.pytorch_utils as _pu
    if not hasattr(_pu, "find_pruneable_heads_and_indices"):
        _pu.find_pruneable_heads_and_indices = lambda heads, n_heads, head_size, already_pruned: (set(), torch.arange(n_heads * head_size))

    j_tok = AutoTokenizer.from_pretrained(JINA_MODEL_NAME, trust_remote_code=True)
    j_cfg = AutoConfig.from_pretrained(JINA_MODEL_NAME, trust_remote_code=True)
    for _attr, _default in [("is_decoder", False), ("add_cross_attention", False), ("chunk_size_feed_forward", 0), ("pruned_heads", set()), ("use_return_dict", True)]:
        if not hasattr(j_cfg, _attr):
            setattr(j_cfg, _attr, _default)
    j_cfg.attn_implementation = "eager"
    j_mod = AutoModel.from_pretrained(JINA_MODEL_NAME, config=j_cfg, trust_remote_code=True, attn_implementation="eager", low_cpu_mem_usage=False).to(device).eval()
    for _lyr in j_mod.encoder.layer:
        _lyr.attention.self.attn_implementation = "eager"
    j_mod.embeddings.position_ids = torch.arange(j_cfg.max_position_embeddings, dtype=torch.long, device=device).expand((1, -1))
    j_mod.embeddings.token_type_ids = torch.zeros((1, j_cfg.max_position_embeddings), dtype=torch.long, device=device)
    if not hasattr(j_mod, "get_extended_attention_mask"):
        def _ext_mask(attn_mask, input_shape, device=None):
            ext = attn_mask[:, None, None, :].to(dtype=j_mod.dtype)
            return (1.0 - ext) * torch.finfo(j_mod.dtype).min
        j_mod.get_extended_attention_mask = _ext_mask
    if not hasattr(j_mod, "get_head_mask"):
        j_mod.get_head_mask = lambda head_mask, num_hidden_layers: [None] * num_hidden_layers

    # Immediate smoke test before starting loops
    _sq = encode_qwen(["smoke test"], q_tok, q_mod, device)
    _sj = encode_jina(["def add(a, b):\n    return a + b"], j_tok, j_mod, device)
    print(f"Smoke test OK: Qwen={_sq.shape}, Jina={_sj.shape}")

    strategies = {
        "1_Fixed_500": chunk_fixed_tokens,
        "2_Recursive_MD": chunk_recursive_markdown,
        "3_AST_Contextual": chunk_ast_aware_contextual,
    }

    queries = json.loads(queries_path.read_text(encoding="utf-8"))
    results = {}
    for name, fn in strategies.items():
        print(f"\n=== Running {name} (Dual-Encoder + RRF) ===")
        all_chunks = []
        for f in md_files:
            all_chunks.extend(fn(f.read_text(encoding="utf-8", errors="ignore"), f.stem))
        struct_metrics = audit_chunks(all_chunks)
        ret_metrics = evaluate_dual_encoder_rrf(all_chunks, queries, q_tok, q_mod, j_tok, j_mod, device)
        if device == "cuda":
            torch.cuda.empty_cache()
        results[name] = {"structure": struct_metrics, "retrieval": ret_metrics}
        print(json.dumps(results[name], indent=2, ensure_ascii=False))

    out_path = OUTPUT_DIR / "chunking_benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved Dual-Encoder results to {out_path}")


if __name__ == "__main__":
    main()
