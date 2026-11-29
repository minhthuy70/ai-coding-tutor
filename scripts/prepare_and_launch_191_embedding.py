# -*- coding: utf-8 -*-
"""
Prepare and launch Kaggle GPU kernel to compute dual-model embeddings for EN_PDF_191 (3,292 chunks).
"""
import shutil
import json
import time
from pathlib import Path
from kaggle.api.kaggle_api_extended import KaggleApi

BASE_DIR = Path(__file__).resolve().parent.parent
SRC_DELTA = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "chunks_191_delta.json"
UPLOAD_DIR = BASE_DIR / "scratch" / "kaggle_delta_191_upload"
KERNEL_DIR = BASE_DIR / "scratch" / "kaggle_delta_191_kernel"
DATASET_SLUG = "chunks-191-delta"
KERNEL_SLUG = "ai-coding-tutor-embedding-delta-191"

def main():
    print("=" * 70)
    print("🚀 PREPARING & LAUNCHING EMBEDDING FOR EN_PDF_191 (3,292 CHUNKS)")
    print("=" * 70)

    # 1. Prepare upload folder
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest_json = UPLOAD_DIR / "chunks_191_delta.json"
    shutil.copy2(SRC_DELTA, dest_json)
    print(f"Copied {dest_json.name} ({dest_json.stat().st_size:,} bytes) to {UPLOAD_DIR}")

    ds_meta = {
        "title": "chunks-191-delta",
        "id": f"minhthuy70/{DATASET_SLUG}",
        "licenses": [{"name": "CC0-1.0"}]
    }
    with open(UPLOAD_DIR / "dataset-metadata.json", "w", encoding="utf-8") as f:
        json.dump(ds_meta, f, indent=2)

    api = KaggleApi()
    api.authenticate()
    print("Kaggle user:", api.get_config_value("username"))

    # Create or update dataset
    ds_ref = f"minhthuy70/{DATASET_SLUG}"
    try:
        print(f"Attempting to create new dataset {ds_ref}...")
        api.dataset_create_new(
            folder=str(UPLOAD_DIR),
            dir_mode="zip",
            quiet=False
        )
        print("Dataset created successfully!")
    except Exception as e:
        print(f"Dataset might already exist ({e}), updating new version...")
        api.dataset_create_version(
            folder=str(UPLOAD_DIR),
            version_notes="EN_PDF_191 delta chunks: 3,292 chunks",
            dir_mode="zip",
            quiet=False
        )

    print("Waiting for dataset to be ready...")
    for i in range(30):
        try:
            status = api.dataset_status(ds_ref)
            print(f"  Check #{i+1}: {status}")
            if status == "ready":
                break
        except Exception as e:
            print(f"  Check #{i+1}: Waiting... {e}")
        time.sleep(4)

    # 2. Build modified notebook
    KERNEL_DIR.mkdir(parents=True, exist_ok=True)
    template_nb_path = BASE_DIR / "scratch" / "kaggle_embedding_v2" / "Kaggle_Embedding_Pipeline_GPU.ipynb"
    with open(template_nb_path, "r", encoding="utf-8") as f:
        nb_data = json.load(f)

    # Update Cell 3 to locate chunks_191_delta.json
    for cell in nb_data.get("cells", []):
        src_text = "".join(cell.get("source", []))
        if "priority_paths = [" in src_text:
            new_source = [
                "# =============================================================================\n",
                "# 3. THIẾT LẬP ĐƯỜNG DẪN INPUT & OUTPUT (TỰ ĐỘNG DÒ TÌM FILE CHUNKS)\n",
                "# =============================================================================\n",
                "import os\n",
                "from pathlib import Path\n",
                "\n",
                "INPUT_CHUNK_FILE = None\n",
                "\n",
                "priority_paths = [\n",
                f'    Path("/kaggle/input/{DATASET_SLUG}/chunks_191_delta.json"),\n',
                f'    Path("/kaggle/input/datasets/minhthuy70/{DATASET_SLUG}/chunks_191_delta.json"),\n',
                '    Path("/kaggle/input/chunks_191_delta.json"),\n',
                '    Path("data/06_rag_dataset/chunks/chunks_191_delta.json")\n',
                "]\n",
                "\n",
                "for pp in priority_paths:\n",
                "    if pp.exists() and pp.is_file():\n",
                "        INPUT_CHUNK_FILE = pp\n",
                "        break\n",
                "\n",
                'if INPUT_CHUNK_FILE is None and Path("/kaggle/input").exists():\n',
                '    candidates = list(Path("/kaggle/input").rglob("*191*.json")) + list(Path("/kaggle/input").rglob("*delta*.json"))\n',
                "    if candidates:\n",
                "        INPUT_CHUNK_FILE = candidates[0]\n",
                "\n",
                "if INPUT_CHUNK_FILE is None:\n",
                '    raise FileNotFoundError("Không tìm thấy chunks_191_delta.json!")\n',
                "\n",
                'print(f"📂 Đã xác định thành công file đầu vào: {INPUT_CHUNK_FILE} ({INPUT_CHUNK_FILE.stat().st_size:,} bytes)")\n',
                "\n",
                'WORKING_DIR = Path("/kaggle/working") if Path("/kaggle/working").exists() else Path("data/08_rag_dataset")\n',
                'CHECKPOINT_DIR = WORKING_DIR / "checkpoints"\n',
                'EMBEDDINGS_DIR = WORKING_DIR / "embeddings"\n',
                'REPORTS_DIR = WORKING_DIR / "reports"\n',
                "\n",
                "CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)\n",
                "EMBEDDINGS_DIR.mkdir(parents=True, exist_ok=True)\n",
                "REPORTS_DIR.mkdir(parents=True, exist_ok=True)\n"
            ]
            cell["source"] = new_source
            break

    target_nb = KERNEL_DIR / "Kaggle_Embedding_Delta_191.ipynb"
    with open(target_nb, "w", encoding="utf-8") as f:
        json.dump(nb_data, f, ensure_ascii=False, indent=2)

    meta_kernel = {
        "id": f"minhthuy70/{KERNEL_SLUG}",
        "title": "AI Coding Tutor Embedding Delta 191",
        "code_file": "Kaggle_Embedding_Delta_191.ipynb",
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
    with open(KERNEL_DIR / "kernel-metadata.json", "w", encoding="utf-8") as f:
        json.dump(meta_kernel, f, indent=2)

    # 3. Push kernel
    print(f"\n🚀 Pushing kernel {KERNEL_SLUG} to Kaggle (GPU)...")
    res = api.kernels_push(str(KERNEL_DIR))
    print("Kernel push response:", vars(res) if hasattr(res, "__dict__") else res)

    time.sleep(3)
    k_status = api.kernels_status(f"minhthuy70/{KERNEL_SLUG}")
    print(f"Initial kernel status: {k_status}")
    print(f"✅ Successfully launched Kaggle GPU Delta Embedding: minhthuy70/{KERNEL_SLUG}")

if __name__ == "__main__":
    main()
