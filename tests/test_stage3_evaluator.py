# -*- coding: utf-8 -*-
"""
Meta-Evaluation Tests for Stage 3 Evaluator (Vector Space, ChromaDB & Runtime Consistency)
========================================================================================
Verifies that scripts/evaluation/evaluate_stage3.py accurately audits:
  1. Fault Injection (Recall):
     - Unnormalized L2 norms, zero-norm vectors, dimension mismatches, NaN/Inf corruption
     - Collapsed isotropic vector spaces & failed HNSW Self-Query Rank-1 lookup
     - Runtime MD5 Gaussian projection orthogonality vs offline Transformer query vectors
     - RAGService runtime hazards (1 - dist/2 >= 0.40 gate bug, substring cache hijack, missing coll_code filter)
     - Multimodal book_images Keyword '$contains' vs Dense Qwen3 comparison
  2. False-Positive Resistance (Precision):
     - Clean L2-normalized collections in HNSW cosine space pass Pillars 1-3 at 100%
     - Duplicate vector ties still register zero cosine distance (100% top-5 tie recall)
  3. Research-Grade Verification:
     - Monotonic DQI-S3 degradation across 0% -> 25% -> 50% -> 100% corruption
     - Metamorphic orthogonal Householder rotation invariance on L2 norms & isotropy
"""

import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.evaluation.evaluate_stage3 import (
    RAGService,
    audit_book_images_multimodal_retrieval,
    audit_chroma_metadata_and_cross_lingual_geometry,
    audit_collection_vector_integrity,
    audit_hnsw_ann_recall_and_calibration,
    audit_rag_service_runtime_contracts,
    audit_runtime_vs_offline_embedding_gap,
    compute_dqi_stage3,
    evaluate_stage3_system,
    inspect_knowledge_router_contracts,
)


def _unit_vecs(n: int, dim: int, seed: int = 10) -> np.ndarray:
    rng = np.random.default_rng(seed)
    mat = rng.standard_normal((n, dim)).astype(np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    return mat / np.where(norms < 1e-9, 1.0, norms)


class _MockCollection:
    """Lightweight mock ChromaDB collection for testing corrupted NaN/Inf/dim states EphemeralClient forbids at insert."""

    def __init__(self, name: str, ids: List[str], embeddings: List[Any], docs: List[str] = None, metas: List[Dict[str, Any]] = None, space: str = "cosine", force_broken_query: bool = False):
        self.name = name
        self._ids = ids
        self._embs = embeddings
        self._docs = docs or ["doc " + i for i in ids]
        self._metas = metas or [{"source": "S.md"} for _ in ids]
        self.metadata = {"hnsw:space": space}
        self._force_broken = force_broken_query

    def count(self) -> int:
        return len(self._ids)

    def get(self, ids: List[str] = None, limit: int = 5000, offset: int = 0, include: List[str] = None, where: Dict[str, Any] = None, where_document: Dict[str, Any] = None, **kwargs):
        if ids is not None:
            id_to_idx = {id_: i for i, id_ in enumerate(self._ids)}
            sel = [id_to_idx[id_] for id_ in ids if id_ in id_to_idx]
            return {
                "ids": [self._ids[i] for i in sel],
                "embeddings": [self._embs[i] for i in sel],
                "documents": [self._docs[i] for i in sel],
                "metadatas": [self._metas[i] for i in sel],
            }
        if where_document and "$contains" in where_document:
            kw = where_document["$contains"]
            sel = [i for i, d in enumerate(self._docs) if kw.lower() in d.lower()][:limit]
            return {
                "ids": [self._ids[i] for i in sel],
                "documents": [self._docs[i] for i in sel],
                "metadatas": [self._metas[i] for i in sel],
            }
        if where:
            sel = []
            for i, meta in enumerate(self._metas):
                ok = True
                for k, v in where.items():
                    if isinstance(v, dict) and "$in" in v:
                        if meta.get(k) not in v["$in"]:
                            ok = False
                            break
                    elif meta.get(k) != v:
                        ok = False
                        break
                if ok:
                    sel.append(i)
            sel = sel[offset:offset + limit]
            return {
                "ids": [self._ids[i] for i in sel],
                "embeddings": [self._embs[i] for i in sel],
                "documents": [self._docs[i] for i in sel],
                "metadatas": [self._metas[i] for i in sel],
            }
        sl = slice(offset, offset + limit)
        return {
            "ids": self._ids[sl],
            "embeddings": self._embs[sl],
            "documents": self._docs[sl],
            "metadatas": self._metas[sl],
        }

    def query(self, query_embeddings: List[List[float]], n_results: int = 5, include: List[str] = None, **kwargs):
        q = np.asarray(query_embeddings[0], dtype=np.float64)
        qn = np.linalg.norm(q)
        if self._force_broken:
            return {
                "ids": [["wrong_chunk_id"]],
                "documents": [["wrong"]],
                "metadatas": [[{"source": "wrong.md"}]],
                "distances": [[0.85]],
            }
        dists = []
        for idx, e in enumerate(self._embs):
            v = np.asarray(e, dtype=np.float64)
            vn = np.linalg.norm(v)
            if np.isnan(v).any() or np.isinf(v).any() or len(v) != len(q) or vn < 1e-9 or qn < 1e-9:
                cos = 0.0
            else:
                cos = float(np.dot(q, v) / (qn * vn))
            dists.append((1.0 - cos, idx))
        dists.sort(key=lambda x: x[0])
        top = dists[:n_results]
        return {
            "ids": [[self._ids[i] for _, i in top]],
            "documents": [[self._docs[i] for _, i in top]],
            "metadatas": [[self._metas[i] for _, i in top]],
            "distances": [[float(d) for d, _ in top]],
        }


class _MockClient:
    def __init__(self, collections: Dict[str, _MockCollection]):
        self._cols = collections

    def get_collection(self, name: str):
        return self._cols[name]


class TestStage3FaultInjection:
    def test_catches_nan_inf_zero_norm_unnormalized_and_dim_mismatch(self):
        vecs = _unit_vecs(12, 64, seed=1).tolist()
        vecs[0] = [float("nan")] * 64
        vecs[1] = [float("inf")] * 64
        vecs[2] = [0.0] * 64
        vecs[3] = (np.asarray(vecs[3]) * 3.5).tolist()  # Unnormalized L2=3.5
        vecs[4] = [0.1] * 32  # Wrong dimension (32 != 64)

        col = _MockCollection("qwen3_text", [f"id_{i}" for i in range(12)], vecs)
        rep = audit_collection_vector_integrity(col, expected_dim=64, expected_count=12, self_query_n=5)
        assert rep["nan_vectors_count"] == 1
        assert rep["inf_vectors_count"] == 1
        assert rep["zero_norm_vectors_count"] == 1
        assert rep["unnormalized_vectors_count"] >= 2  # zero-norm + scaled 3.5
        assert rep["dim_mismatch_count"] == 1

    def test_catches_isotropy_collapse_and_failed_self_query(self):
        base = _unit_vecs(1, 64, seed=7)[0]
        # Collapse all vectors closely around `base` -> pairwise cosine ~ 0.99
        rng = np.random.default_rng(7)
        collapsed = []
        for _ in range(20):
            v = base + 0.02 * rng.standard_normal(64)
            v = v / np.linalg.norm(v)
            collapsed.append(v.tolist())

        col = _MockCollection("qwen3_text", [f"c_{i}" for i in range(20)], collapsed, force_broken_query=True)
        rep = audit_collection_vector_integrity(col, expected_dim=64, self_query_n=8)
        assert rep["isotropy_mean_abs_pairwise_cos"] > 0.90
        assert rep["self_query_rank1_exact_rate_pct"] == 0.0
        assert rep["self_query_rank1_zero_dist_rate_pct"] == 0.0

    def test_catches_runtime_md5_hash_orthogonality_and_040_gate_bug(self):
        rng = np.random.default_rng(123)
        q_vecs = _unit_vecs(15, 1024, seed=11)
        j_vecs = _unit_vecs(10, 768, seed=22)

        col_t = _MockCollection("qwen3_text", [f"t_{i}" for i in range(15)], q_vecs.tolist(), docs=["OOP encapsulation Python"] * 15)
        col_c = _MockCollection("jina_code", [f"c_{i}" for i in range(10)], j_vecs.tolist(), docs=["def quicksort(arr): pass"] * 10)

        bench_embs = {
            "Q01": {"query": "Lập trình hướng đối tượng OOP là gì?", "qwen3_vector": q_vecs[0].tolist(), "jina_vector": j_vecs[0].tolist()},
            "Q02": {"query": "Thuật toán sắp xếp nhanh quicksort hoạt động thế nào?", "qwen3_vector": q_vecs[3].tolist(), "jina_vector": j_vecs[2].tolist()},
            "Q03": {"query": "Python list comprehension nâng cao", "qwen3_vector": q_vecs[5].tolist(), "jina_vector": j_vecs[4].tolist()},
        }
        gap = audit_runtime_vs_offline_embedding_gap(col_t, col_c, bench_embs, top_k=5)
        assert abs(gap["qwen3_real_vs_hash_mean_cos"]) < 0.15
        assert abs(gap["jina_real_vs_hash_mean_cos"]) < 0.15
        # Orthogonal noise vectors get similarity = 1 - ~1.0/2 = ~0.50 >= 0.40!
        assert gap["hash_queries_silently_passing_040_pct"] == 100.0
        assert gap["hash_top1_similarity_mean"] < gap["real_top1_similarity_mean"]
        _ = rng

    def test_catches_rag_service_runtime_hazards(self, tmp_path: Path):
        svc = RAGService(chroma_dir=str(tmp_path / "empty_db"))
        # Inject synthetic benchmark entry to test substring hijack cleanly without depending on external files
        svc._benchmark_embeddings = {
            "Q02": {"query": "Bản chất của kỹ thuật lập trình hướng đối tượng (OOP) là gì?", "qwen3_vector": [0.1] * 8, "jina_vector": [0.1] * 8}
        }
        ctr = audit_rag_service_runtime_contracts(rag_svc=svc)
        assert ctr["orthogonal_cos0_similarity_score"] == 0.5
        assert ctr["min_similarity_040_passes_orthogonal_noise"] is True
        assert "oop" in ctr["cache_hijacked_short_tokens"]
        assert ctr["coll_code_applies_language_where_filter"] is False

    def test_book_images_keyword_vs_dense_audits_empty_captions(self):
        vecs = _unit_vecs(6, 1024, seed=99)
        img_col = _MockCollection(
            "book_images",
            ids=["im0", "im1", "im2", "im3", "im4", "im5"],
            embeddings=vecs.tolist(),
            docs=["Diagram of binary search tree traversal", "QuickSort pivot partition diagram", "Logo", "Tree figure", "Hash table", "Graph BFS"],
            metas=[
                {"caption": ""},  # Empty caption hit!
                {"caption": "Figure 2: QuickSort"},
                {"caption": ""},
                {"caption": ""},
                {"caption": "Figure 5: Hash"},
                {"caption": "Figure 6: BFS"},
            ],
        )
        bench = {
            "Q1": {"query": "binary search tree traversal", "qwen3_vector": vecs[0].tolist()},
            "Q2": {"query": "recursion stack frame memory overflow", "qwen3_vector": vecs[3].tolist()},  # No keyword match, only dense match!
        }
        img_rep = audit_book_images_multimodal_retrieval(img_col, bench, rag_svc=None, top_k=2)
        assert img_rep["evaluated"] is True
        assert img_rep["keyword_hit_queries_pct"] == 50.0  # Q1 hits, Q2 misses keyword
        assert img_rep["dense_hit_queries_pct"] == 100.0  # Dense hits both!
        assert img_rep["keyword_empty_caption_hits"] >= 1


class TestStage3PrecisionAndResearchValidation:
    def test_clean_normalized_collections_pass_pillars_1_to_3_at_100pct(self, tmp_path: Path):
        qt = _unit_vecs(12, 1024, seed=31)
        jc = _unit_vecs(8, 768, seed=32)
        bi = _unit_vecs(5, 1024, seed=33)

        client = _MockClient({
            "qwen3_text": _MockCollection("qwen3_text", [f"t_{i}" for i in range(12)], qt.tolist()),
            "jina_code": _MockCollection("jina_code", [f"c_{i}" for i in range(8)], jc.tolist()),
            "book_images": _MockCollection("book_images", [f"im_{i}" for i in range(5)], bi.tolist()),
        })
        isolated_svc = RAGService(chroma_dir=str(tmp_path / "empty_db"))
        rep = evaluate_stage3_system(
            client=client,
            rag_svc=isolated_svc,
            expected_counts={"qwen3_text": 12, "jina_code": 8, "book_images": 5},
            all_chunks_ids={f"t_{i}" for i in range(12)} | {f"c_{i}" for i in range(8)},
            image_chunks_ids={f"im_{i}" for i in range(5)},
            self_query_n=5,
        )
        p = rep["dqi_s3"]["pillars"]
        assert p["index_completeness_parity_20pct"] == 100.0
        assert p["numerical_health_l2_20pct"] == 100.0
        assert p["hnsw_self_query_isotropy_20pct"] == 100.0

    def test_duplicate_vectors_still_pass_zero_distance_tie_recall(self):
        qt = _unit_vecs(6, 64, seed=41).tolist()
        qt[1] = list(qt[0])  # Exact duplicate vector!
        col = _MockCollection("qwen3_text", [f"dup_{i}" for i in range(6)], qt)
        rep = audit_collection_vector_integrity(col, expected_dim=64, self_query_n=6)
        assert rep["self_query_rank1_zero_dist_rate_pct"] == 100.0
        assert rep["self_query_top5_or_tie_rate_pct"] == 100.0

    def test_dqi_stage3_monotonic_degradation(self):
        parity_ok = {"text_code_overlap_ids": 0, "images_vs_json_missing": 0}
        gap_empty = {"queries_evaluated": 0}
        ctr_clean = {"min_similarity_040_passes_orthogonal_noise": False, "cache_hijacked_short_tokens": [], "coll_code_applies_language_where_filter": True}
        img_clean = {"evaluated": False}
        scores = []
        for bad in (0, 25, 50, 100):
            cols_sim = {
                "qwen3_text": {
                    "count": 100,
                    "count_matches_expected": True,
                    "dim_mismatch_count": 0,
                    "hnsw_space": "cosine",
                    "nan_vectors_count": 0,
                    "inf_vectors_count": 0,
                    "zero_norm_vectors_count": 0,
                    "unnormalized_vectors_count": bad,
                    "isotropy_mean_abs_pairwise_cos": 0.05,
                    "self_query_top5_or_tie_rate_pct": 100.0 - bad,
                    "self_query_rank1_zero_dist_rate_pct": 100.0 - bad,
                }
            }
            scores.append(compute_dqi_stage3(cols_sim, parity_ok, gap_empty, ctr_clean, img_clean)["overall_dqi_s3"])
        assert scores[0] > scores[1] > scores[2] > scores[3]

    def test_metamorphic_householder_rotation_invariance(self):
        mat = _unit_vecs(15, 64, seed=55)
        rng = np.random.default_rng(55)
        u = rng.standard_normal((64, 1)).astype(np.float32)
        u = u / np.linalg.norm(u)
        householder = np.eye(64, dtype=np.float32) - 2.0 * (u @ u.T)
        rotated = (mat @ householder).tolist()

        col_a = _MockCollection("qwen3_text", [f"a_{i}" for i in range(15)], mat.tolist())
        col_b = _MockCollection("qwen3_text", [f"a_{i}" for i in range(15)], rotated)
        rep_a = audit_collection_vector_integrity(col_a, expected_dim=64, self_query_n=8)
        rep_b = audit_collection_vector_integrity(col_b, expected_dim=64, self_query_n=8)

        assert rep_a["unnormalized_vectors_count"] == rep_b["unnormalized_vectors_count"] == 0
        assert abs(rep_a["isotropy_mean_abs_pairwise_cos"] - rep_b["isotropy_mean_abs_pairwise_cos"]) < 1e-4
        assert rep_a["self_query_rank1_exact_rate_pct"] == rep_b["self_query_rank1_exact_rate_pct"] == 100.0

    def test_real_chromadb_ephemeral_parity_and_runtime_drift_smoke(self):
        import chromadb

        chroma_sqlite = BASE_DIR / "data" / "09_chromadb" / "chroma.sqlite3"
        if not chroma_sqlite.exists():
            pytest.skip("data/09_chromadb not present")
        client = chromadb.PersistentClient(path=str(chroma_sqlite.parent))
        col_img = client.get_collection("book_images")
        assert col_img.count() == 1955
        rep_img = audit_collection_vector_integrity(col_img, expected_dim=1024, expected_count=1955, batch_size=2000, self_query_n=5)
        assert rep_img["nan_vectors_count"] == 0
        assert rep_img["unnormalized_vectors_count"] == 0
        assert rep_img["self_query_rank1_zero_dist_rate_pct"] == 100.0
        assert rep_img["spectral_participation_ratio"] > 5.0

    def test_spectral_svd_detects_low_rank_anisotropy_collapse(self):
        rng = np.random.default_rng(77)
        # Rank-2 subspace in 64 dims -> severe spectral collapse
        basis = _unit_vecs(2, 64, seed=78)
        coords = rng.standard_normal((40, 2)).astype(np.float32)
        coords[:, 0] *= 4.0  # Dominant top-1 axis
        mat = coords @ basis
        mat = mat / np.linalg.norm(mat, axis=1, keepdims=True)
        col_low = _MockCollection("qwen3_text", [f"r_{i}" for i in range(40)], mat.tolist())
        rep_low = audit_collection_vector_integrity(col_low, expected_dim=64, self_query_n=5)
        assert rep_low["spectral_participation_ratio"] < 4.0
        assert rep_low["spectral_top1_pca_variance_pct"] > 45.0
        assert rep_low["spectral_dims_for_90pct_var"] <= 2

        # Full-rank random unit vectors should have much higher participation ratio
        mat_full = _unit_vecs(60, 64, seed=79)
        col_full = _MockCollection("qwen3_text", [f"f_{i}" for i in range(60)], mat_full.tolist())
        rep_full = audit_collection_vector_integrity(col_full, expected_dim=64, self_query_n=5)
        assert rep_full["spectral_participation_ratio"] > 20.0
        assert rep_full["spectral_top1_pca_variance_pct"] < 15.0

    def test_lexical_fallback_and_hubness_skew_detection(self):
        q_vecs = _unit_vecs(12, 1024, seed=91)
        j_vecs = _unit_vecs(8, 768, seed=92)
        docs_t = [
            "Lập trình hướng đối tượng encapsulation OOP trong Python",
            "Thuật toán sắp xếp nhanh quicksort chia để trị",
            "Cấu trúc dữ liệu cây nhị phân tìm kiếm binary tree",
            "Đệ quy và ngăn xếp lời gọi recursion stack",
            "Danh sách liên kết đơn linked list",
        ] + [f"Generic doc {i}" for i in range(7)]

        # Make docs matching benchmark queries also align with q_vecs[0..2] AND test hubness
        bench_embs = {
            "Q01": {"query": "Lập trình hướng đối tượng OOP encapsulation", "qwen3_vector": q_vecs[0].tolist(), "jina_vector": j_vecs[0].tolist()},
            "Q02": {"query": "Thuật toán sắp xếp nhanh quicksort", "qwen3_vector": q_vecs[1].tolist(), "jina_vector": j_vecs[1].tolist()},
            "Q03": {"query": "Cấu trúc dữ liệu cây nhị phân tìm kiếm", "qwen3_vector": q_vecs[2].tolist(), "jina_vector": j_vecs[2].tolist()},
            "Q04": {"query": "Đệ quy và ngăn xếp recursion stack", "qwen3_vector": q_vecs[3].tolist(), "jina_vector": j_vecs[3].tolist()},
        }
        col_t = _MockCollection("qwen3_text", [f"t_{i}" for i in range(12)], q_vecs.tolist(), docs=docs_t)
        col_c = _MockCollection("jina_code", [f"c_{i}" for i in range(8)], j_vecs.tolist(), docs=["def fn(): pass"] * 8)

        gap = audit_runtime_vs_offline_embedding_gap(col_t, col_c, bench_embs, top_k=5, include_lexical_comparison=True)
        assert len(gap["lexical_top5_overlap_bootstrap_ci_95"]) == 2
        assert gap["lexical_top5_mean_overlap_recall_pct"] >= 20.0
        assert gap["real_max_top5_hub_occurrence"] >= 1
        assert gap["hash_max_top5_hub_occurrence"] >= 2

    def test_unaccented_vi_expansion_math_cs_exclusion_and_ghost_upload_logs(self, tmp_path: Path):
        svc = RAGService(chroma_dir=str(tmp_path))
        # Write 3 ghost upload log entries whose IDs are NOT in coll_text_ids or coll_code_ids
        log_path = tmp_path / "instructor_uploaded_log.jsonl"
        log_path.write_text(
            '{"id": "inst_ghost_1", "title": "A"}\n'
            '{"id": "inst_ghost_2", "title": "B"}\n'
            '{"id": "inst_ghost_3", "title": "C"}\n',
            encoding="utf-8",
        )
        vecs = _unit_vecs(4, 1024, seed=105)
        col_t = _MockCollection(
            "qwen3_text",
            ids=["t0", "t1", "t2", "t3"],
            embeddings=vecs.tolist(),
            metas=[
                {"language": "python"},
                {"language": "general"},
                {"language": "math_cs"},
                {"language": "math_cs"},
            ],
        )
        ctr = audit_rag_service_runtime_contracts(
            rag_svc=svc,
            coll_text_ids={"t0", "t1", "t2", "t3"},
            coll_code_ids=set(),
            coll_text=col_t,
            chroma_dir=tmp_path,
        )
        assert ctr["unaccented_vi_expansion_miss_count"] == 5
        assert ctr["math_cs_chunks_blindly_excluded_by_default_filter"] == 2
        assert ctr["instructor_log_entries_count"] == 3
        assert ctr["ghost_instructor_upload_missing_from_db"] == 3

    def test_hnsw_ann_recall_and_roc_threshold_calibration(self):
        corpus = _unit_vecs(80, 64, seed=201)
        rng = np.random.default_rng(202)
        sig_q = {}
        null_q = {}
        for idx in range(8):
            noisy = corpus[idx * 5] + 0.04 * rng.standard_normal(64)
            sig_q[f"Q{idx}"] = (noisy / np.linalg.norm(noisy)).tolist()
            rv = _unit_vecs(1, 64, seed=300 + idx)[0]
            null_q[f"N{idx}"] = rv.tolist()

        col_ok = _MockCollection("qwen3_text", [f"v_{i}" for i in range(80)], corpus.tolist())
        rep_ok = audit_hnsw_ann_recall_and_calibration(col_ok, expected_dim=64, signal_queries=sig_q, null_queries=null_q, top_k=10)
        assert rep_ok["hnsw_ann_recall_at_5_pct"] == 100.0
        assert rep_ok["hnsw_ann_recall_at_10_pct"] == 100.0
        assert rep_ok["roc_auc_signal_vs_null"] == 1.0
        assert rep_ok["cohens_d_signal_vs_null"] > 5.0
        assert 0.30 < rep_ok["optimal_cos_threshold_f1"] < 0.999
        assert rep_ok["optimal_cos_f1_score"] == 1.0

        col_broken = _MockCollection("qwen3_text", [f"v_{i}" for i in range(80)], corpus.tolist(), force_broken_query=True)
        rep_bad = audit_hnsw_ann_recall_and_calibration(col_broken, expected_dim=64, signal_queries=sig_q, null_queries=null_q, top_k=10)
        assert rep_bad["hnsw_ann_recall_at_5_pct"] == 0.0

    def test_cross_lingual_geometry_and_metadata_schema_audit(self):
        rng = np.random.default_rng(401)
        centers = _unit_vecs(4, 32, seed=402)
        vecs, docs, metas, ids = [], [], [], []
        lang_names = ("vi", "en", "python", "math_cs")
        for li, lang in enumerate(lang_names):
            for j in range(6):
                v = centers[li] + 0.05 * rng.standard_normal(32)
                v = v / np.linalg.norm(v)
                vecs.append(v.tolist())
                ids.append(f"{lang}_{j}")
                docs.append("" if (lang == "vi" and j == 0) else f"sample text {lang} {j}")
                metas.append({"language": lang})

        col_t = _MockCollection("qwen3_text", ids, vecs, docs=docs, metas=metas)
        col_im = _MockCollection(
            "book_images",
            ids=["im0", "im1", "im2"],
            embeddings=_unit_vecs(3, 32, seed=403).tolist(),
            docs=["fig 0", "fig 1", ""],
            metas=[{"caption": ""}, {"caption": "Valid caption"}, {"caption": "   "}],
        )
        geom = audit_chroma_metadata_and_cross_lingual_geometry(
            coll_text=col_t,
            coll_images=col_im,
            qwen_ids={"VI_PDF_001_c1", "EN_PDF_001_c1"},
            jina_ids=set(),
            all_chunks_ids={"EN_PDF_001_c1", "EN_PY_002_c1", "EN_PY_002_c2"},
        )
        assert geom["book_images_empty_caption_count"] == 2
        assert geom["book_images_empty_doc_count"] == 1
        assert geom["text_sampled_empty_docs_count"] == 1
        assert geom["json_missing_top_prefixes"] == {"EN_PY": 2}
        assert geom["chroma_orphan_top_prefixes"] == {"VI_PDF": 1}
        assert geom["centroid_cos_vi_en"] is not None
        assert geom["inter_to_intra_language_separability"] > 1.0

    def test_md5_avalanche_collapse_and_knowledge_py_ast_hazards(self, tmp_path: Path):
        svc = RAGService(chroma_dir=str(tmp_path / "empty"))
        ctr = audit_rag_service_runtime_contracts(rag_svc=svc, knowledge_py_path=None)
        assert ctr["md5_avalanche_pairs_tested"] == 5
        assert ctr["md5_avalanche_mean_abs_cos"] < 0.30
        assert ctr["md5_avalanche_max_abs_cos"] < 0.40

        bad_py = tmp_path / "knowledge_bad.py"
        bad_py.write_text(
            "def split_into_chunks(content: str, chunk_size: int = 800, overlap: int = 100):\n"
            "    return [content[:chunk_size]]\n"
            "def generate_embedding(text: str):\n"
            "    return RAGService.generate_dense_embedding(text)\n",
            encoding="utf-8",
        )
        res_bad = inspect_knowledge_router_contracts(bad_py)
        assert res_bad["knowledge_contract_checked"] is True
        assert res_bad["knowledge_split_ignores_overlap"] is True
        assert res_bad["knowledge_upload_uses_md5_hash"] is True

        good_py = tmp_path / "knowledge_good.py"
        good_py.write_text(
            "def split_into_chunks(content: str, chunk_size: int = 800, overlap: int = 100):\n"
            "    step = max(1, chunk_size - overlap)\n"
            "    return [content[i:i+chunk_size] for i in range(0, len(content), step)]\n"
            "def generate_embedding(text: str):\n"
            "    return encode_real_embedding(text)\n",
            encoding="utf-8",
        )
        res_good = inspect_knowledge_router_contracts(good_py)
        assert res_good["knowledge_split_ignores_overlap"] is False
        assert res_good["knowledge_upload_uses_md5_hash"] is False

    def test_real_chromadb_hnsw_ann_recall_and_calibration_smoke(self):
        import chromadb
        import json as _json

        chroma_sqlite = BASE_DIR / "data" / "09_chromadb" / "chroma.sqlite3"
        bench_path = BASE_DIR / "data" / "04_benchmark" / "benchmark_36q_query_embeddings.json"
        if not chroma_sqlite.exists() or not bench_path.exists():
            pytest.skip("data/09_chromadb or benchmark embeddings not present")

        bench = _json.loads(bench_path.read_text(encoding="utf-8"))
        sig_q = {k: v["qwen3_vector"] for k, v in list(bench.items())[:5]}
        null_q = {k: RAGService.generate_dense_embedding(v["query"], dim=1024) for k, v in list(bench.items())[:5]}
        client = chromadb.PersistentClient(path=str(chroma_sqlite.parent))
        col_img = client.get_collection("book_images")
        rep = audit_hnsw_ann_recall_and_calibration(col_img, expected_dim=1024, signal_queries=sig_q, null_queries=null_q, top_k=5, batch_size=2000)
        assert rep["hnsw_ann_recall_at_5_pct"] >= 90.0
        assert rep["roc_auc_signal_vs_null"] == 1.0
