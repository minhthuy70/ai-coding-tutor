# -*- coding: utf-8 -*-
"""
Step 3 of Image RAG Integration:
Ingest 1,955 image semantic vectors (Qwen3-Embedding-0.6B, 1024-dim, cosine)
into a dedicated 3rd collection 'book_images' in data/09_chromadb/
WITHOUT touching existing 'qwen3_text' (47,291) or 'jina_code' (21,654).
"""

import json
import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

# Windows gRPC telemetry patch (same as ingest_to_chromadb.py)
if "grpc" not in sys.modules:
    try:
        import grpc
    except (ImportError, OSError):
        dummy_grpc = MagicMock()
        dummy_grpc.__version__ = "1.85.3"
        sys.modules["grpc"] = dummy_grpc
        sys.modules["grpc._compression"] = dummy_grpc
        sys.modules["grpc._cython"] = dummy_grpc
        sys.modules["grpc._cython.cygrpc"] = dummy_grpc

import chromadb

CHUNKS_FILE = Path("data/06_rag_dataset/chunks/image_chunks.json")
VECTORS_FILE = Path("data/08_rag_dataset/embeddings/book_images/book_images_vectors.jsonl")
DB_PATH = Path("data/09_chromadb")
COLLECTION_NAME = "book_images"
BATCH_SIZE = 250


def sanitize_metadata(raw_meta: dict) -> dict:
    clean = {}
    for k, v in raw_meta.items():
        if v is None:
            clean[k] = ""
        elif isinstance(v, (str, int, float, bool)):
            clean[k] = v
        elif isinstance(v, (list, dict)):
            clean[k] = json.dumps(v, ensure_ascii=False)
        else:
            clean[k] = str(v)
    return clean


def main():
    assert CHUNKS_FILE.exists(), f"Missing: {CHUNKS_FILE}"
    assert VECTORS_FILE.exists(), f"Missing: {VECTORS_FILE}"
    DB_PATH.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    with open(CHUNKS_FILE, "r", encoding="utf-8") as f:
        chunks_data = json.load(f)
    chunks_map = {c["id"]: c for c in chunks_data}
    print(f"Loaded {len(chunks_map):,} image chunks from {CHUNKS_FILE}")

    records = []
    with open(VECTORS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    print(f"Loaded {len(records):,} vectors from {VECTORS_FILE}")

    client = chromadb.PersistentClient(path=str(DB_PATH))

    # Only recreate 'book_images'; leave qwen3_text and jina_code untouched
    try:
        client.delete_collection(name=COLLECTION_NAME)
        print(f"Cleared previous '{COLLECTION_NAME}' collection.")
    except Exception:
        pass

    coll = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine", "description": "Qwen3-Embedding-0.6B 1024-dim semantic image collection"},
    )

    for i in range(0, len(records), BATCH_SIZE):
        batch = records[i : i + BATCH_SIZE]
        ids, embeddings, documents, metadatas = [], [], [], []
        for rec in batch:
            cid = rec["chunk_id"]
            chunk = chunks_map[cid]
            ids.append(cid)
            embeddings.append(rec["vector"])
            documents.append(chunk["text"])
            metadatas.append(sanitize_metadata(chunk.get("metadata", {})))

        coll.add(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)

    print(f"\nIngested '{COLLECTION_NAME}' in {time.time() - t0:.2f}s")

    # Verify all 3 collections via fresh PersistentClient
    verify_client = chromadb.PersistentClient(path=str(DB_PATH))
    print("=== CHROMADB COLLECTIONS VERIFICATION ===")
    total = 0
    for c in sorted(verify_client.list_collections(), key=lambda x: x.name):
        cnt = c.count()
        total += cnt
        print(f"  {c.name:15s}: {cnt:,} records")
    print(f"  TOTAL          : {total:,} records")

    # Sample nearest-neighbor query on book_images
    sample_vec = records[100]["vector"] if len(records) > 100 else records[0]["vector"]
    res = verify_client.get_collection(COLLECTION_NAME).query(query_embeddings=[sample_vec], n_results=2)
    print("Sample query top-1:", res["ids"][0][0], "| dist:", round(res["distances"][0][0], 4))


if __name__ == "__main__":
    main()
