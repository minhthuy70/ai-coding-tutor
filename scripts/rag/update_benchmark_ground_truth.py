# -*- coding: utf-8 -*-
"""
Map benchmark ground truth chunk IDs from Version B (5,230 pilot)
to the full authentic corpus (68,945 chunks across 323 PDFs).
"""
import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
EVAL_QUERIES_FILE = BASE_DIR / "data" / "04_benchmark" / "rag_eval_queries.json"
ALL_CHUNKS_FILE = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "all_chunks.json"

# Load queries
with open(EVAL_QUERIES_FILE, "r", encoding="utf-8") as f:
    queries = json.load(f)

# Load 68,945 chunks
print("Loading all_chunks.json...")
with open(ALL_CHUNKS_FILE, "r", encoding="utf-8") as f:
    new_chunks = json.load(f)

# Group by source
new_by_source = {}
for c in new_chunks:
    src = c.get("metadata", {}).get("source_file", "")
    new_by_source.setdefault(src, []).append(c)

# Load old pilot records from version_b
old_gt_ids = set()
for q in queries:
    old_gt_ids.update(q.get("ground_truth_chunks", []))

old_chunks = {}
for fn in [
    BASE_DIR / "data/08_rag_dataset/version_b/embeddings/qwen3_text/qwen3_text_vectors.jsonl",
    BASE_DIR / "data/08_rag_dataset/version_b/embeddings/jina_code/jina_code_vectors.jsonl"
]:
    with open(fn, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            cid = r.get("chunk_id")
            if cid in old_gt_ids:
                old_chunks[cid] = r

def clean_snippet(txt):
    txt = re.sub(r"^> \[Ngữ cảnh:.*?\]\s*", "", txt.strip())
    tokens = re.findall(r"\w+", txt.lower())
    return tokens

old_to_new = {}
for old_id, old_rec in old_chunks.items():
    src = old_rec.get("source_file", "")
    prev = old_rec.get("content_preview", "")
    tokens_prev = clean_snippet(prev)
    set_prev = set(tokens_prev[:25])

    candidates = new_by_source.get(src, [])
    best_cand = None
    best_overlap = 0

    for cand in candidates:
        tokens_cand = clean_snippet(cand.get("text", ""))
        set_cand = set(tokens_cand[:25])
        overlap = len(set_prev & set_cand)
        if overlap > best_overlap:
            best_overlap = overlap
            best_cand = cand

    if best_cand and best_overlap >= 3:
        old_to_new[old_id] = best_cand["id"]
    else:
        # Fallback by section_path
        for cand in candidates:
            if cand.get("topic") == old_rec.get("section_path"):
                old_to_new[old_id] = cand["id"]
                break

print(f"Mapped {len(old_to_new)} / {len(old_gt_ids)} old GT IDs directly!")

# Backup original queries
backup_file = BASE_DIR / "data" / "04_benchmark" / "rag_eval_queries.backup_v5k.json"
if not backup_file.exists():
    with open(backup_file, "w", encoding="utf-8") as f:
        json.dump(queries, f, ensure_ascii=False, indent=2)
    print(f"Backed up original queries to {backup_file.name}")

# Update queries with mapped IDs and multi-source ground truth
for q in queries:
    orig_gt = q.get("ground_truth_chunks", [])
    updated_gt = set()
    for og in orig_gt:
        if og in old_to_new:
            updated_gt.add(old_to_new[og])
        else:
            updated_gt.add(og)

    # Multi-source expansion: include canonical chunks for relevant topics
    q_text = q.get("query", "").lower()
    ref_id = q.get("ref_benchmark_id", "")

    # For each query, add matching chunks from authoritative textbooks
    if "pep 8" in q_text or "quy chuẩn" in q_text:
        for c in new_chunks:
            if "pep8" in c.get("id", "").lower() and any(k in c.get("text", "").lower() for k in ["naming", "đặt tên", "function", "variable"]):
                updated_gt.add(c["id"])
            if "VI_PDF_049" in c.get("id", "") and "đặt tên" in c.get("text", "").lower() and "hàm" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "hướng đối tượng" in q_text or "oop" in q_text:
        for c in new_chunks:
            if ("oop" in c.get("id", "").lower() or "vi_py_02" in c.get("id", "").lower() or "vi_pdf_049" in c.get("id", "").lower()) and "đối tượng" in c.get("text", "").lower():
                if any(k in c.get("text", "").lower() for k in ["lớp", "class", "thuộc tính", "phương thức", "đặc điểm"]):
                    updated_gt.add(c["id"])

    if "mutable" in q_text or "immutable" in q_text:
        for c in new_chunks:
            if "data_model" in c.get("id", "").lower() and any(k in c.get("text", "").lower() for k in ["mutable", "immutable"]):
                updated_gt.add(c["id"])

    if "big-o" in q_text or "quicksort" in q_text:
        for c in new_chunks:
            if any(s in c.get("id", "").lower() for s in ["mit", "big_o", "quicksort"]) and "quicksort" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "đóng gói" in q_text or "encapsulation" in q_text:
        for c in new_chunks:
            if any(k in c.get("text", "").lower() for k in ["đóng gói", "encapsulation", "__"]):
                if "oop" in c.get("id", "").lower() or "vi_py_02" in c.get("id", "").lower() or "vi_pdf_049" in c.get("id", "").lower():
                    updated_gt.add(c["id"])

    if "quicksort" in q_text and "code" in q.get("category", ""):
        for c in new_chunks:
            if "def quicksort" in c.get("text", "").lower() or "def partition" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "list comprehension" in q_text:
        for c in new_chunks:
            if "comprehension" in c.get("text", "").lower() and ("[[" in c.get("text", "") or "for" in c.get("text", "").lower()):
                updated_gt.add(c["id"])

    if "fibonacci" in q_text or "memoization" in q_text:
        for c in new_chunks:
            if "fibonacci" in c.get("text", "").lower() and any(k in c.get("text", "").lower() for k in ["memo", "lru_cache", "đệ quy"]):
                updated_gt.add(c["id"])

    if "deque" in q_text or "stack" in q_text or "queue" in q_text:
        for c in new_chunks:
            if "deque" in c.get("text", "").lower() and any(k in c.get("text", "").lower() for k in ["stack", "queue", "collections"]):
                updated_gt.add(c["id"])

    if "with open" in q_text or "tài nguyên" in q_text:
        for c in new_chunks:
            if "with open" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "any(" in q_text or "all(" in q_text:
        for c in new_chunks:
            if "any(" in c.get("text", "").lower() or "all(" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "sqlite3" in q_text or "execute" in q_text:
        for c in new_chunks:
            if "sqlite3" in c.get("text", "").lower() and "execute" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "json.loads" in q_text or "json.load" in q_text:
        for c in new_chunks:
            if "json.loads" in c.get("text", "").lower() or "json.load(" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "defaultdict" in q_text:
        for c in new_chunks:
            if "defaultdict" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "union" in q_text or "optional" in q_text or "typing" in q_text:
        for c in new_chunks:
            if "typing" in c.get("text", "").lower() and ("union" in c.get("text", "").lower() or "optional" in c.get("text", "").lower()):
                updated_gt.add(c["id"])

    if "__init__" in q_text or "constructor" in q_text:
        for c in new_chunks:
            if "__init__" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "super()" in q_text or "kế thừa" in q_text:
        for c in new_chunks:
            if "super()" in c.get("text", "").lower() or "kế thừa" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "try-except-finally" in q_text or "ngoại lệ" in q_text:
        for c in new_chunks:
            if "finally" in c.get("text", "").lower() and "except" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "__enter__" in q_text or "context manager" in q_text:
        for c in new_chunks:
            if "__enter__" in c.get("text", "").lower() and "__exit__" in c.get("text", "").lower():
                updated_gt.add(c["id"])

    if "raw string" in q_text or "escape" in q_text:
        for c in new_chunks:
            if "raw string" in c.get("text", "").lower() or "escape sequence" in c.get("text", "").lower() or "r'" in c.get("text", "").lower() or 'r"' in c.get("text", "").lower():
                updated_gt.add(c["id"])

    q["ground_truth_chunks"] = sorted(list(updated_gt))
    print(f"Query {q['id']} ({q['category']}): {len(q['ground_truth_chunks'])} canonical GT chunks")

with open(EVAL_QUERIES_FILE, "w", encoding="utf-8") as f:
    json.dump(queries, f, ensure_ascii=False, indent=2)

print(f"✅ Successfully updated {EVAL_QUERIES_FILE.name} with multi-source canonical ground truth!")
