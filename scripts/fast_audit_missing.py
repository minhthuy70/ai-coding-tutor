# -*- coding: utf-8 -*-
import json
import re
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

t0 = time.time()
with open(BASE_DIR / "data/06_rag_dataset/chunks/all_chunks.json", "r", encoding="utf-8") as f:
    all_chunks = json.load(f)
all_ids = {c["id"]: c for c in all_chunks}
print(f"all_chunks.json: {len(all_ids):,} chunks loaded in {time.time()-t0:.2f}s")

rx = re.compile(r'"chunk_id":\s*"([^"]+)"')

qwen_ids = set()
with open(BASE_DIR / "data/08_rag_dataset/embeddings/qwen3_text/qwen3_text_vectors.jsonl", "r", encoding="utf-8") as f:
    for line in f:
        m = rx.search(line[:250])
        if m:
            qwen_ids.add(m.group(1))

jina_ids = set()
with open(BASE_DIR / "data/08_rag_dataset/embeddings/jina_code/jina_code_vectors.jsonl", "r", encoding="utf-8") as f:
    for line in f:
        m = rx.search(line[:250])
        if m:
            jina_ids.add(m.group(1))

print(f"Qwen IDs: {len(qwen_ids):,}, Jina IDs: {len(jina_ids):,}")
embedded_ids = qwen_ids | jina_ids
missing_ids = set(all_ids.keys()) - embedded_ids
print(f"Total embedded: {len(embedded_ids):,}, Missing: {len(missing_ids):,}")

missing_sources = {}
for mid in missing_ids:
    src = all_ids[mid].get("metadata", {}).get("source_file", "unknown")
    missing_sources[src] = missing_sources.get(src, 0) + 1

print("Missing chunks breakdown by source:")
for src, cnt in sorted(missing_sources.items(), key=lambda x: -x[1])[:10]:
    print(f"  • {src}: {cnt:,} chunks")
