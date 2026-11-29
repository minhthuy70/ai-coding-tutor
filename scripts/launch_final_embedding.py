# -*- coding: utf-8 -*-
"""
Upload complete 68,945 chunks (100% of 323 PDFs) to Kaggle dataset minhthuy70/embedding
and launch Kaggle GPU Dual-Model Embedding Kernel V2.
"""
import shutil
import json
import time
from pathlib import Path
from kaggle.api.kaggle_api_extended import KaggleApi

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_CHUNK_DIR = BASE_DIR / "scratch" / "kaggle_embedding_upload"
CHUNKS_FILE = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "all_chunks.json"
EMBEDDING_DIR = BASE_DIR / "scratch" / "kaggle_embedding_v2"
DATASET_SLUG = "embedding"
KERNEL_SLUG = "ai-coding-tutor-embedding-v2"

def main():
    print("=" * 70)
    print("🚀 UPLOADING 100% COMPLETE CHUNKS & LAUNCHING EMBEDDING KERNEL V2")
    print("=" * 70)

    # 1. Prepare Upload Folder
    UPLOAD_CHUNK_DIR.mkdir(parents=True, exist_ok=True)
    dest_chunks = UPLOAD_CHUNK_DIR / "all_chunks.json"
    print(f"Copying {CHUNKS_FILE.name} ({CHUNKS_FILE.stat().st_size:,} bytes) to {UPLOAD_CHUNK_DIR}...")
    shutil.copy2(CHUNKS_FILE, dest_chunks)

    ds_meta = {
        "title": "embedding",
        "id": f"minhthuy70/{DATASET_SLUG}",
        "licenses": [{"name": "CC0-1.0"}]
    }
    with open(UPLOAD_CHUNK_DIR / "dataset-metadata.json", "w", encoding="utf-8") as f:
        json.dump(ds_meta, f, indent=2)

    # 2. Authenticate Kaggle API
    api = KaggleApi()
    api.authenticate()
    print("Authenticated Kaggle user:", api.get_config_value("username"))

    ds_ref = f"minhthuy70/{DATASET_SLUG}"
    print(f"📦 Uploading new version for dataset {ds_ref}...")
    api.dataset_create_version(
        folder=str(UPLOAD_CHUNK_DIR),
        version_notes="100% complete corpus: 68,945 chunks covering all 323 PDFs",
        dir_mode="zip",
        quiet=False
    )

    print("Waiting for Kaggle dataset to be ready...")
    for i in range(60):
        try:
            status = api.dataset_status(ds_ref)
            print(f"Dataset status check #{i+1}: {status}")
            if status == "ready":
                break
        except Exception as e:
            print(f"Check #{i+1}: Waiting for dataset processing...", e)
        time.sleep(5)

    # 3. Prepare & Push Embedding Kernel V2
    EMBEDDING_DIR.mkdir(parents=True, exist_ok=True)
    src_nb = BASE_DIR / "notebooks" / "Kaggle_Embedding_Pipeline_GPU.ipynb"
    dest_nb = EMBEDDING_DIR / "Kaggle_Embedding_Pipeline_GPU.ipynb"
    shutil.copy2(src_nb, dest_nb)

    meta_embed = {
        "id": f"minhthuy70/{KERNEL_SLUG}",
        "title": "AI Coding Tutor Embedding V2",
        "code_file": "Kaggle_Embedding_Pipeline_GPU.ipynb",
        "language": "python",
        "kernel_type": "notebook",
        "is_private": False,
        "enable_gpu": True,
        "enable_tpu": False,
        "enable_internet": True,
        "keywords": ["gpu", "nlp"],
        "dataset_sources": [ds_ref],
        "kernel_sources": [],
        "competition_sources": [],
        "model_sources": []
    }
    with open(EMBEDDING_DIR / "kernel-metadata.json", "w", encoding="utf-8") as f:
        json.dump(meta_embed, f, indent=2)

    print(f"\n🚀 Pushing kernel {KERNEL_SLUG} to Kaggle (GPU)...")
    res = api.kernels_push(str(EMBEDDING_DIR))
    print("Kernel push response:", vars(res) if hasattr(res, "__dict__") else res)

    time.sleep(3)
    k_status = api.kernels_status(f"minhthuy70/{KERNEL_SLUG}")
    print(f"Initial kernel status: {k_status}")
    print(f"✅ Successfully launched Kaggle GPU Embedding kernel: minhthuy70/{KERNEL_SLUG}")

if __name__ == "__main__":
    main()
