# -*- coding: utf-8 -*-
"""Stage 2A (GPU): Encode text chunks (code_ratio < 0.5) with Qwen3 & save Top-20 rankings."""
import json
from pathlib import Path
import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

OUT_DIR = Path("/kaggle/working/eval_stages")
QWEN_MODEL = "Qwen/Qwen3-Embedding-0.6B"
BATCH_SIZE = 8


@torch.no_grad()
def encode_qwen(texts: list[str], tok, mod, device: str) -> np.ndarray:
    if not texts:
        return np.zeros((0, 1024), dtype=np.float32)
    vecs_list = []
    for i in range(0, len(texts), BATCH_SIZE):
        inp = tok(texts[i : i + BATCH_SIZE], padding=True, truncation=True, max_length=1024, return_tensors="pt").to(device)
        v = mod(**inp).last_hidden_state[:, -1, :]
        vecs_list.append(torch.nn.functional.normalize(v, p=2, dim=1).float().cpu().numpy())
    return np.vstack(vecs_list)


def main():
    device = "cuda" if torch.cuda.is_available() else "cpu"
    q_path = list(Path("/kaggle/input").rglob("eval_queries_100_hard.json"))[0]
    queries = json.loads(q_path.read_text(encoding="utf-8"))

    tok = AutoTokenizer.from_pretrained(QWEN_MODEL, padding_side="left")
    mod = AutoModel.from_pretrained(QWEN_MODEL).to(device).eval()
    q_vecs = encode_qwen([q["query"] for q in queries], tok, mod, device)

    for name in ["1_Fixed_500", "2_Recursive_MD", "3_AST_Contextual"]:
        chunks = [c for c in json.loads((OUT_DIR / f"chunks_{name}.json").read_text(encoding="utf-8")) if c["code_ratio"] < 0.5]
        c_vecs = encode_qwen([c["text"] for c in chunks], tok, mod, device)
        sims = q_vecs @ c_vecs.T
        top20 = [[(chunks[idx]["id"], chunks[idx]["doc_id"]) for idx in np.argsort(-sims[qi])[:20]] for qi in range(len(queries))]
        (OUT_DIR / f"qwen_top20_{name}.json").write_text(json.dumps(top20, ensure_ascii=False), encoding="utf-8")
        if device == "cuda":
            torch.cuda.empty_cache()
        print(f"Stage 2A DONE: {name} ({len(chunks)} text chunks)")


if __name__ == "__main__":
    main()
