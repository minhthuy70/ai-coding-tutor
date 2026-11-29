# -*- coding: utf-8 -*-
"""
Monitor Kaggle GPU Delta Embedding for EN_PDF_191:
1. Polls minhthuy70/ai-coding-tutor-embedding-delta-191 until COMPLETE.
2. Downloads and unpacks delta vectors.
3. Merges delta vectors with master files:
   - qwen3_text_vectors.jsonl (46,032 + 1,291 = 47,323 or exact count)
   - jina_code_vectors.jsonl (19,621 + 2,001 = 21,622 or exact count)
   Total: 68,945 vectors (100% complete corpus).
4. Runs ChromaDB Ingestion (ingest_to_chromadb.py).
5. Runs RAG Retrieval Evaluation (evaluate_retrieval.py).
"""
import time
import sys
import os
import shutil
import tarfile
import subprocess
from datetime import datetime
from pathlib import Path
from kaggle.api.kaggle_api_extended import KaggleApi

BASE_DIR = Path(__file__).resolve().parent.parent
KERNEL_TARGET = "minhthuy70/ai-coding-tutor-191-fast"
OUTPUT_DIR = BASE_DIR / "data" / "08_rag_dataset" / "delta_191_download"
EMBEDDINGS_DIR = BASE_DIR / "data" / "08_rag_dataset" / "embeddings"
QWEN_MASTER = EMBEDDINGS_DIR / "qwen3_text" / "qwen3_text_vectors.jsonl"
JINA_MASTER = EMBEDDINGS_DIR / "jina_code" / "jina_code_vectors.jsonl"
ALL_CHUNKS_FILE = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "all_chunks.json"

try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

def log(msg):
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)

def run_cmd(cmd_list, desc):
    log(f"Running: {desc} ({' '.join(cmd_list)})...")
    res = subprocess.run(cmd_list, cwd=str(BASE_DIR), capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        log(f"❌ Error in {desc}: Exit code {res.returncode}")
        log(f"Stdout:\n{res.stdout[-1500:]}")
        log(f"Stderr:\n{res.stderr[-1500:]}")
        raise RuntimeError(f"Step failed: {desc}")
    log(f"✅ Finished: {desc}")
    print(res.stdout)
    return res.stdout

def main():
    log("=" * 70)
    log(f"🚀 MONITORING DELTA EMBEDDING KERNEL: {KERNEL_TARGET}")
    log("=" * 70)

    api = KaggleApi()
    api.authenticate()

    start_time = time.time()
    last_status = None
    poll_count = 0

    while True:
        poll_count += 1
        try:
            status_obj = api.kernels_status(KERNEL_TARGET)
            status = getattr(status_obj, "status", None)
            failure = getattr(status_obj, "failure_message", None)
            status_str = str(status)

            elapsed = int(time.time() - start_time)
            elapsed_min = elapsed // 60
            elapsed_sec = elapsed % 60

            if status_str != last_status or poll_count % 3 == 0:
                log(f"Delta Embedding Status: {status_str} (Poll #{poll_count}, Elapsed: {elapsed_min}m {elapsed_sec}s)")
                last_status = status_str

            if "COMPLETE" in status_str.upper():
                log(f"🎉 Delta Embedding Kernel finished successfully! (Wait time: {elapsed_min}m {elapsed_sec}s)")
                break
            elif "ERROR" in status_str.upper() or "FAIL" in status_str.upper() or failure:
                log(f"❌ Kernel failed: {status_str}, Failure: {failure}")
                sys.exit(1)
        except Exception as e:
            log(f"Warning while polling status: {e}")

        time.sleep(20)

    # 2. Download delta output
    log("📥 Downloading delta vectors from Kaggle...")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    api.kernels_output(KERNEL_TARGET, path=str(OUTPUT_DIR))

    # 3. Unpack delta vectors
    tar_files = list(OUTPUT_DIR.glob("*.tar.gz"))
    delta_unpack_dir = OUTPUT_DIR / "unpacked"
    delta_unpack_dir.mkdir(parents=True, exist_ok=True)

    if tar_files:
        tar_path = tar_files[0]
        log(f"Unpacking {tar_path.name}...")
        with tarfile.open(tar_path, "r:gz") as tar:
            tar.extractall(path=str(delta_unpack_dir))
    else:
        log("No tarball found, copying directly from output dir...")
        for p in OUTPUT_DIR.rglob("*.jsonl"):
            shutil.copy2(p, delta_unpack_dir)

    # 4. Find delta vector files
    qwen_delta_files = list(delta_unpack_dir.rglob("*qwen3*vectors*.jsonl"))
    jina_delta_files = list(delta_unpack_dir.rglob("*jina*vectors*.jsonl"))

    log(f"Found Qwen delta files: {[f.name for f in qwen_delta_files]}")
    log(f"Found Jina delta files: {[f.name for f in jina_delta_files]}")

    # 5. Append to master files
    existing_qwen_ids = set()
    with open(QWEN_MASTER, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                # fast chunk_id extraction
                part = line[:250]
                idx = part.find('"chunk_id"')
                if idx != -1:
                    sub = part[idx:]
                    first_q = sub.find('"', sub.find(':'))
                    second_q = sub.find('"', first_q + 1)
                    existing_qwen_ids.add(sub[first_q+1:second_q])

    existing_jina_ids = set()
    with open(JINA_MASTER, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                part = line[:250]
                idx = part.find('"chunk_id"')
                if idx != -1:
                    sub = part[idx:]
                    first_q = sub.find('"', sub.find(':'))
                    second_q = sub.find('"', first_q + 1)
                    existing_jina_ids.add(sub[first_q+1:second_q])

    log(f"Existing in master: Qwen {len(existing_qwen_ids):,}, Jina {len(existing_jina_ids):,}")

    added_qwen = 0
    if qwen_delta_files:
        with open(qwen_delta_files[0], "r", encoding="utf-8") as in_f, open(QWEN_MASTER, "a", encoding="utf-8") as out_f:
            for line in in_f:
                if not line.strip():
                    continue
                part = line[:250]
                idx = part.find('"chunk_id"')
                if idx != -1:
                    sub = part[idx:]
                    first_q = sub.find('"', sub.find(':'))
                    second_q = sub.find('"', first_q + 1)
                    cid = sub[first_q+1:second_q]
                    if cid not in existing_qwen_ids:
                        out_f.write(line.strip() + "\n")
                        existing_qwen_ids.add(cid)
                        added_qwen += 1

    added_jina = 0
    if jina_delta_files:
        with open(jina_delta_files[0], "r", encoding="utf-8") as in_f, open(JINA_MASTER, "a", encoding="utf-8") as out_f:
            for line in in_f:
                if not line.strip():
                    continue
                part = line[:250]
                idx = part.find('"chunk_id"')
                if idx != -1:
                    sub = part[idx:]
                    first_q = sub.find('"', sub.find(':'))
                    second_q = sub.find('"', first_q + 1)
                    cid = sub[first_q+1:second_q]
                    if cid not in existing_jina_ids:
                        out_f.write(line.strip() + "\n")
                        existing_jina_ids.add(cid)
                        added_jina += 1

    total_final = len(existing_qwen_ids) + len(existing_jina_ids)
    log(f"✅ Added to Qwen: {added_qwen:,} (Total Qwen: {len(existing_qwen_ids):,})")
    log(f"✅ Added to Jina: {added_jina:,} (Total Jina: {len(existing_jina_ids):,})")
    log(f"🎉 GRAND TOTAL EMBEDDED VECTORS: {total_final:,} (Target: 68,945)")

    # 6. Ingest into ChromaDB
    log("💾 Starting Full ChromaDB Ingestion Pipeline (68,945 chunks)...")
    run_cmd([sys.executable, "scripts/ingest_to_chromadb.py"], "Ingest to ChromaDB")

    # 7. Run Retrieval Evaluation
    eval_script = BASE_DIR / "scripts" / "rag" / "evaluate_retrieval.py"
    if eval_script.exists():
        log("📊 Running RAG Retrieval Evaluation Benchmark...")
        run_cmd([sys.executable, str(eval_script)], "Evaluate Retrieval")

    log("🎉 ALL STEPS COMPLETED 100% SUCCESSFULLY!")

if __name__ == "__main__":
    main()
