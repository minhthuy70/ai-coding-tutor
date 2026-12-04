# -*- coding: utf-8 -*-
"""
Self-contained Chunking Strategy Benchmark for Kaggle (GPU T4 / P100).
Compares 3 chunking strategies:
  1. Fixed-Size Token Chunking (500 tokens, overlap 50)
  2. Recursive Markdown Header Chunking
  3. AST-Aware & Contextual Chunking (Proposed)

Outputs:
  - Stage 1: Structural Quality Audit (total chunks, mean/max tokens, unclosed code blocks %)
  - Stage 2: Retrieval Performance (Hit@3, Hit@5, MRR@5, Recall@5) using Qwen/Qwen3-Embedding-0.6B
"""

import json
import re
from pathlib import Path
import numpy as np
import tiktoken
import torch
from transformers import AutoModel, AutoTokenizer

# ==============================================================================
# CONFIGURATION (Adjust paths on Kaggle)
# ==============================================================================
CLEANED_MD_DIR = Path("/kaggle/input/ai-coding-tutor-cleaned-md")
EVAL_QUERIES_PATH = Path("/kaggle/input/ai-coding-tutor-eval/eval_queries_100.json")
OUTPUT_DIR = Path("/kaggle/working/chunking_eval_results")
EMBED_MODEL_NAME = "Qwen/Qwen3-Embedding-0.6B"
BATCH_SIZE = 8
TOP_K = 5

ENC = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(ENC.encode(text, disallowed_special=()))


def has_unclosed_code_block(text: str) -> bool:
    fences = re.findall(r"(?m)^```", text)
    return len(fences) % 2 != 0


# ==============================================================================
# 1. THREE CHUNKING STRATEGIES
# ==============================================================================
def chunk_fixed_tokens(text: str, doc_id: str, max_tokens: int = 500, overlap: int = 50) -> list[dict]:
    tokens = ENC.encode(text, disallowed_special=())
    chunks = []
    step = max(1, max_tokens - overlap)
    for i, start in enumerate(range(0, len(tokens), step)):
        piece = ENC.decode(tokens[start : start + max_tokens]).strip()
        if piece:
            chunks.append({"id": f"{doc_id}__fixed_{i}", "doc_id": doc_id, "text": piece})
        if start + max_tokens >= len(tokens):
            break
    return chunks


def chunk_recursive_markdown(text: str, doc_id: str, max_tokens: int = 640) -> list[dict]:
    sections = re.split(r"(?m)(?=^#{1,4}\s+)", text)
    chunks = []
    idx = 0
    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue
        if count_tokens(sec) <= max_tokens:
            chunks.append({"id": f"{doc_id}__rec_{idx}", "doc_id": doc_id, "text": sec})
            idx += 1
        else:
            paras = sec.split("\n\n")
            buf = ""
            for p in paras:
                cand = f"{buf}\n\n{p}".strip() if buf else p
                if count_tokens(cand) <= max_tokens:
                    buf = cand
                else:
                    if buf:
                        chunks.append({"id": f"{doc_id}__rec_{idx}", "doc_id": doc_id, "text": buf})
                        idx += 1
                    buf = p if count_tokens(p) <= max_tokens else ENC.decode(ENC.encode(p, disallowed_special=())[:max_tokens])
            if buf:
                chunks.append({"id": f"{doc_id}__rec_{idx}", "doc_id": doc_id, "text": buf})
                idx += 1
    return chunks


def chunk_ast_aware_contextual(text: str, doc_id: str, max_tokens: int = 640) -> list[dict]:
    lines = text.splitlines()
    heading_stack = []
    blocks = []
    buf = []
    in_code = False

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
            chunks.append({"id": f"{doc_id}__ast_{idx}", "doc_id": doc_id, "text": full})
        else:
            # Split only outside code blocks
            parts = re.split(r"(?ms)(```.*?```)", content)
            cur = ""
            sub_idx = 0
            for part in parts:
                if not part.strip():
                    continue
                cand = f"{cur}\n\n{part}".strip() if cur else part
                if count_tokens(header + cand) <= max_tokens:
                    cur = cand
                else:
                    if cur:
                        chunks.append({"id": f"{doc_id}__ast_{idx}_{sub_idx}", "doc_id": doc_id, "text": header + cur})
                        sub_idx += 1
                    cur = part
            if cur:
                chunks.append({"id": f"{doc_id}__ast_{idx}_{sub_idx}", "doc_id": doc_id, "text": header + cur})
    return chunks


# ==============================================================================
# 2. STAGE 1: STRUCTURAL QUALITY AUDIT
# ==============================================================================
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


# ==============================================================================
# 3. STAGE 2: GPU EMBEDDING & RETRIEVAL EVALUATION
# ==============================================================================
@torch.no_grad()
def encode_texts(texts: list[str], tokenizer, model, device: str) -> np.ndarray:
    all_vecs = []
    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]
        inputs = tokenizer(batch, padding=True, truncation=True, max_length=1024, return_tensors="pt").to(device)
        outputs = model(**inputs)
        # Last-token pooling (left-padding)
        vecs = outputs.last_hidden_state[:, -1, :]
        vecs = torch.nn.functional.normalize(vecs, p=2, dim=1)
        all_vecs.append(vecs.float().cpu().numpy())
    return np.vstack(all_vecs) if all_vecs else np.zeros((0, 1024), dtype=np.float32)


def evaluate_retrieval(chunks: list[dict], queries: list[dict], tokenizer, model, device: str) -> dict:
    chunk_texts = [c["text"] for c in chunks]
    chunk_vecs = encode_texts(chunk_texts, tokenizer, model, device)
    query_vecs = encode_texts([q["query"] for q in queries], tokenizer, model, device)

    sims = query_vecs @ chunk_vecs.T  # Cosine similarity (L2-normalized)
    hit1, hit3, hit5, mrr5, recall5 = [], [], [], [], []

    for qi, q in enumerate(queries):
        expected_docs = set(q.get("expected_doc_ids", []))
        top_idx = np.argsort(-sims[qi])[:TOP_K]
        retrieved_docs = [chunks[idx]["doc_id"] for idx in top_idx]

        hit1.append(1.0 if retrieved_docs[:1] and retrieved_docs[0] in expected_docs else 0.0)
        hit3.append(1.0 if any(d in expected_docs for d in retrieved_docs[:3]) else 0.0)
        hit5.append(1.0 if any(d in expected_docs for d in retrieved_docs[:5]) else 0.0)

        rr = 0.0
        for rank, d in enumerate(retrieved_docs[:5], start=1):
            if d in expected_docs:
                rr = 1.0 / rank
                break
        mrr5.append(rr)

        matched = len(set(retrieved_docs[:5]) & expected_docs)
        recall5.append(matched / max(1, len(expected_docs)))

    return {
        "num_queries": len(queries),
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
    md_files = sorted(input_root.rglob("*.md"))
    return md_files, q_matches[0]


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    md_files, queries_path = resolve_inputs()
    print(f"Found {len(md_files)} cleaned Markdown files. Queries: {queries_path}")

    strategies = {
        "1_Fixed_500": chunk_fixed_tokens,
        "2_Recursive_MD": chunk_recursive_markdown,
        "3_AST_Contextual": chunk_ast_aware_contextual,
    }

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Loading {EMBED_MODEL_NAME} on {device}...")
    tokenizer = AutoTokenizer.from_pretrained(EMBED_MODEL_NAME, padding_side="left")
    model = AutoModel.from_pretrained(EMBED_MODEL_NAME).to(device).eval()

    queries = json.loads(queries_path.read_text(encoding="utf-8"))
    results = {}

    for name, fn in strategies.items():
        print(f"\n=== Running {name} ===")
        all_chunks = []
        for f in md_files:
            all_chunks.extend(fn(f.read_text(encoding="utf-8", errors="ignore"), f.stem))
        struct_metrics = audit_chunks(all_chunks)
        ret_metrics = evaluate_retrieval(all_chunks, queries, tokenizer, model, device)
        if device == "cuda":
            torch.cuda.empty_cache()
        results[name] = {"structure": struct_metrics, "retrieval": ret_metrics}
        print(json.dumps(results[name], indent=2, ensure_ascii=False))

    out_path = OUTPUT_DIR / "chunking_benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    main()
