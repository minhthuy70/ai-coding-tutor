# -*- coding: utf-8 -*-
import tarfile
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
tar_path = BASE_DIR / "data" / "08_rag_dataset" / "downloaded_v2" / "ai_coding_tutor_embeddings_bundle.tar.gz"
dest_dir = BASE_DIR / "data" / "08_rag_dataset"

print("📦 Extracting embeddings and reports from tarball...")
with tarfile.open(tar_path, "r:gz") as tar:
    members = [m for m in tar.getmembers() if m.name.startswith(("embeddings", "reports"))]
    print(f"Extracting {len(members)} items...")
    tar.extractall(path=str(dest_dir), members=members)

print("✅ Extracted embeddings and reports successfully!")

qwen_file = dest_dir / "embeddings" / "qwen3_text" / "qwen3_text_vectors.jsonl"
jina_file = dest_dir / "embeddings" / "jina_code" / "jina_code_vectors.jsonl"
report_file = dest_dir / "reports" / "kaggle_embedding_benchmark_report.json"

print(f"Qwen file exists: {qwen_file.exists()} ({qwen_file.stat().st_size:,} bytes)")
print(f"Jina file exists: {jina_file.exists()} ({jina_file.stat().st_size:,} bytes)")
print(f"Report file exists: {report_file.exists()}")

q_count = 0
with open(qwen_file, "r", encoding="utf-8") as f:
    for line in f:
        if line.strip():
            q_count += 1
            if q_count == 1:
                sample = json.loads(line)
                print(f"Sample Qwen vector dim: {len(sample['vector'])}")

j_count = 0
with open(jina_file, "r", encoding="utf-8") as f:
    for line in f:
        if line.strip():
            j_count += 1
            if j_count == 1:
                sample = json.loads(line)
                print(f"Sample Jina vector dim: {len(sample['vector'])}")

print(f"\n🎉 TOTAL VECTORS: Qwen {q_count:,} + Jina {j_count:,} = {q_count + j_count:,}")

if report_file.exists():
    with open(report_file, "r", encoding="utf-8") as f:
        rep = json.load(f)
    print("\n📊 KAGGLE BENCHMARK REPORT:")
    print(json.dumps(rep, indent=2, ensure_ascii=False))
