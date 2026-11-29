# -*- coding: utf-8 -*-
"""
Monitor Kaggle GPU Dual-Model Embedding Kernel V2 and Ingest into ChromaDB:
1. Polls minhthuy70/ai-coding-tutor-embedding-v2 until COMPLETE.
2. Downloads and unpacks vectors into data/08_rag_dataset/embeddings/.
3. Ingests all vectors into ChromaDB (data/09_chromadb/).
4. Runs RAG retrieval benchmark (evaluate_retrieval.py).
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
KERNEL_TARGET = "minhthuy70/ai-coding-tutor-embedding-v2"
OUTPUT_DIR = BASE_DIR / "data" / "08_rag_dataset" / "downloaded_v2"
EMBEDDINGS_DIR = BASE_DIR / "data" / "08_rag_dataset" / "embeddings"
REPORTS_DIR = BASE_DIR / "data" / "08_rag_dataset" / "reports"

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
    return res.stdout

def main():
    log("=" * 70)
    log(f"🚀 MONITORING KAGGLE GPU EMBEDDING PIPELINE: {KERNEL_TARGET}")
    log("=" * 70)

    api = KaggleApi()
    api.authenticate()

    start_time = time.time()
    last_status = None
    poll_count = 0

    # Phase 1: Wait for embedding kernel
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

            if status_str != last_status or poll_count % 5 == 0:
                log(f"Embedding Status: {status_str} (Poll #{poll_count}, Elapsed: {elapsed_min}m {elapsed_sec}s)")
                last_status = status_str

            if "COMPLETE" in status_str.upper():
                log(f"🎉 Embedding Kernel finished successfully! (Wait time: {elapsed_min}m {elapsed_sec}s)")
                break
            elif "ERROR" in status_str.upper() or "FAIL" in status_str.upper() or failure:
                log(f"❌ Kernel failed: {status_str}, Failure: {failure}")
                sys.exit(1)
        except Exception as e:
            log(f"Warning while polling status: {e}")

        time.sleep(30)

    # Phase 2: Download output
    log("📥 Downloading precomputed vectors from Kaggle...")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    api.kernels_output(KERNEL_TARGET, path=str(OUTPUT_DIR))

    # Phase 3: Unpack vectors and reports
    tar_files = list(OUTPUT_DIR.glob("*.tar.gz"))
    if tar_files:
        tar_path = tar_files[0]
        log(f"Unpacking {tar_path.name}...")
        with tarfile.open(tar_path, "r:gz") as tar:
            tar.extractall(path=str(BASE_DIR / "data" / "08_rag_dataset"))
        log("Unpacked vectors and reports successfully!")
    else:
        # Check if loose jsonl vectors were downloaded directly
        log("Checking for loose downloaded vector files...")
        for jsonl in OUTPUT_DIR.rglob("*vectors.jsonl"):
            if "qwen3_text" in jsonl.name:
                dest = EMBEDDINGS_DIR / "qwen3_text" / jsonl.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(jsonl, dest)
                log(f"Copied {jsonl.name} to {dest}")
            elif "jina_code" in jsonl.name:
                dest = EMBEDDINGS_DIR / "jina_code" / jsonl.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(jsonl, dest)
                log(f"Copied {jsonl.name} to {dest}")

    # Phase 4: Ingestion into ChromaDB
    log("💾 Starting ChromaDB Ingestion Pipeline...")
    run_cmd([sys.executable, "scripts/ingest_to_chromadb.py"], "Ingest to ChromaDB")

    # Phase 5: Retrieval Evaluation
    eval_script = BASE_DIR / "scripts" / "rag" / "evaluate_retrieval.py"
    if eval_script.exists():
        log("📊 Running RAG Retrieval Evaluation...")
        run_cmd([sys.executable, str(eval_script)], "Evaluate Retrieval")

    log("🎉 ALL STEPS COMPLETED SUCCESSFULLY!")

if __name__ == "__main__":
    main()
