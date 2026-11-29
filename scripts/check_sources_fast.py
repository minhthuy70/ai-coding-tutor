# -*- coding: utf-8 -*-
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

rx_source = re.compile(r'"source_file":\s*"([^"]+)"')
sources = set()

with open(BASE_DIR / "data/08_rag_dataset/embeddings/qwen3_text/qwen3_text_vectors.jsonl", "r", encoding="utf-8") as f:
    for line in f:
        m = rx_source.search(line[:250])
        if m:
            sources.add(m.group(1))

with open(BASE_DIR / "data/08_rag_dataset/embeddings/jina_code/jina_code_vectors.jsonl", "r", encoding="utf-8") as f:
    for line in f:
        m = rx_source.search(line[:250])
        if m:
            sources.add(m.group(1))

print(f"Total unique sources in 65,653 vectors: {len(sources)}")
all_mds = set(p.name for p in (BASE_DIR / "data/06_rag_dataset/cleaned").glob("*.md"))
print(f"Total cleaned markdowns: {len(all_mds)}")
missing = all_mds - sources
print(f"Missing sources ({len(missing)}):")
for m in sorted(missing):
    print(f"  • {m}")
