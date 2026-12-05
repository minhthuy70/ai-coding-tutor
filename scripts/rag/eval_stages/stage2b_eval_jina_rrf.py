# -*- coding: utf-8 -*-
"""Stage 2B (GPU): Encode code chunks (code_ratio >= 0.5) with Jina Code, fuse with Stage 2A via RRF (k0=60)."""
import json
from pathlib import Path
import numpy as np
import torch
from transformers import AutoConfig, AutoModel, AutoTokenizer

OUT_DIR = Path("/kaggle/working/eval_stages")
JINA_MODEL = "jinaai/jina-embeddings-v2-base-code"
BATCH_SIZE = 8
RRF_K0 = 60


@torch.no_grad()
def encode_jina(texts: list[str], tok, mod, device: str) -> np.ndarray:
    if not texts:
        return np.zeros((0, 768), dtype=np.float32)
    vecs_list = []
    for i in range(0, len(texts), BATCH_SIZE):
        inp = tok(texts[i : i + BATCH_SIZE], padding=True, truncation=True, max_length=1024, return_token_type_ids=False, return_tensors="pt").to(device)
        inp["token_type_ids"] = torch.zeros_like(inp["input_ids"])
        inp["position_ids"] = torch.arange(inp["input_ids"].shape[1], device=device).unsqueeze(0).expand_as(inp["input_ids"])
        out = mod(**inp).last_hidden_state
        mask = inp["attention_mask"].unsqueeze(-1).expand(out.size()).float()
        v = torch.sum(out * mask, 1) / torch.clamp(mask.sum(1), min=1e-9)
        vecs_list.append(torch.nn.functional.normalize(v, p=2, dim=1).float().cpu().numpy())
    return np.vstack(vecs_list)


def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    q_path = list(Path("/kaggle/input").rglob("eval_queries_100_hard.json"))[0]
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

    q_vecs = encode_jina([q["query"] for q in queries], tok, mod, device)
    final_results = {}

    for name in ["1_Fixed_500", "2_Recursive_MD", "3_AST_Contextual"]:
        chunks = [c for c in json.loads((OUT_DIR / f"chunks_{name}.json").read_text(encoding="utf-8")) if c["code_ratio"] >= 0.5]
        c_vecs = encode_jina([c["text"] for c in chunks], tok, mod, device)
        sims = q_vecs @ c_vecs.T if chunks else np.zeros((len(queries), 0))
        qwen_top20 = json.loads((OUT_DIR / f"qwen_top20_{name}.json").read_text(encoding="utf-8"))

        h1, h3, h5, mrr5 = [], [], [], []
        for qi, q in enumerate(queries):
            exp = set(q["expected_doc_ids"])
            scores, doc_map = {}, {}
            for r, (cid, did) in enumerate(qwen_top20[qi], 1):
                doc_map[cid] = did
                scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K0 + r)
            if chunks:
                for r, idx in enumerate(np.argsort(-sims[qi])[:20], 1):
                    cid, did = chunks[idx]["id"], chunks[idx]["doc_id"]
                    doc_map[cid] = did
                    scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K0 + r)
            top5_docs = [doc_map[cid] for cid in sorted(scores, key=lambda x: -scores[x])[:5]]
            h1.append(1.0 if top5_docs[:1] and top5_docs[0] in exp else 0.0)
            h3.append(1.0 if any(d in exp for d in top5_docs[:3]) else 0.0)
            h5.append(1.0 if any(d in exp for d in top5_docs[:5]) else 0.0)
            mrr5.append(next((1.0 / r for r, d in enumerate(top5_docs, 1) if d in exp), 0.0))

        final_results[name] = {
            "hit_rate@1": round(100.0 * float(np.mean(h1)), 2),
            "hit_rate@3": round(100.0 * float(np.mean(h3)), 2),
            "hit_rate@5": round(100.0 * float(np.mean(h5)), 2),
            "mrr@5": round(float(np.mean(mrr5)), 4),
        }

    (OUT_DIR / "dual_encoder_rrf_results.json").write_text(json.dumps(final_results, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Stage 2B DONE:", json.dumps(final_results, indent=2))


if __name__ == "__main__":
    main()
