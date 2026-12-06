"""
ChromaDB Retriever Module.
Provides single-collection vector retrieval alongside Hybrid Dense + Lexical RRF
and optional Cross-Encoder Reranking (BAAI/bge-reranker-v2-m3).
"""

import json
import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .chroma_manager import ChromaManager
from .config import VectorStoreConfig

logger = logging.getLogger("vector_store.retriever")


@dataclass
class RetrievalResult:
    """Represents a single retrieved document chunk from ChromaDB or hybrid search."""

    chunk_id: str
    document: str
    metadata: Dict[str, Any]
    distance: float
    similarity: float  # For cosine distance, similarity = 1.0 - distance
    collection_name: str
    rrf_score: float = 0.0
    rerank_score: Optional[float] = None
    final_score: float = 0.0


class LexicalTfidfIndex:
    """Lazy TF-IDF (n-gram 1-2, sublinear TF) lexical index over chunk documents."""

    def __init__(
        self,
        chunks_path: Optional[Path] = None,
        chunks: Optional[Sequence[Dict[str, Any]]] = None,
        ngram_range: Tuple[int, int] = (1, 2),
        max_features: int = 250000,
    ):
        self.chunks_path = Path(chunks_path) if chunks_path else None
        self._raw_chunks = list(chunks) if chunks is not None else None
        self.ngram_range = ngram_range
        self.max_features = max_features

        self._vectorizer = None
        self._matrix = None
        self._cids: List[str] = []
        self._texts: List[str] = []
        self._metas: List[Dict[str, Any]] = []
        self._langs: List[str] = []
        self._meta_by_id: Dict[str, Dict[str, Any]] = {}

    def _ensure_built(self) -> bool:
        if self._matrix is not None:
            return True

        records = self._raw_chunks
        if records is None:
            if not self.chunks_path or not self.chunks_path.exists():
                logger.warning("Lexical chunk source missing: %s", self.chunks_path)
                return False
            with open(self.chunks_path, "r", encoding="utf-8") as fh:
                records = json.load(fh)

        if not records:
            return False

        from sklearn.feature_extraction.text import TfidfVectorizer

        cids, texts, metas, langs = [], [], [], []
        meta_by_id: Dict[str, Dict[str, Any]] = {}
        for rec in records:
            cid = str(rec.get("chunk_id") or rec.get("id") or "")
            if not cid:
                continue
            txt = rec.get("text") or ""
            meta = dict(rec.get("metadata") or {})
            if rec.get("doc_id") and "doc_id" not in meta:
                meta["doc_id"] = rec["doc_id"]
            if rec.get("doc_id") and "source_file" not in meta:
                meta["source_file"] = rec["doc_id"]
            if rec.get("language") and "language" not in meta:
                meta["language"] = rec["language"]
            if "has_code" in rec and "has_code" not in meta:
                meta["has_code"] = rec["has_code"]

            cids.append(cid)
            texts.append(txt)
            metas.append(meta)
            langs.append(str(meta.get("language") or rec.get("language") or "").lower())
            meta_by_id[cid] = meta

        if not cids:
            return False

        self._vectorizer = TfidfVectorizer(
            lowercase=True,
            sublinear_tf=True,
            ngram_range=self.ngram_range,
            max_features=self.max_features,
            token_pattern=r"(?u)\b\w+\b",
        )
        self._matrix = self._vectorizer.fit_transform(texts)
        self._cids = cids
        self._texts = texts
        self._metas = metas
        self._langs = langs
        self._meta_by_id = meta_by_id
        self._raw_chunks = None  # Free raw JSON dicts once vectorized
        logger.info("Built LexicalTfidfIndex over %d chunks.", len(self._cids))
        return True

    def get_chunk_metadata(self, chunk_id: str) -> Dict[str, Any]:
        """Return cached chunk metadata if index is loaded."""
        return self._meta_by_id.get(chunk_id, {})

    def search(
        self,
        query: str,
        top_k: int = 100,
        allowed_languages: Optional[Sequence[str]] = None,
    ) -> List[RetrievalResult]:
        """Return top-k lexical matches sorted by descending TF-IDF cosine similarity."""
        if not query or not query.strip() or top_k <= 0:
            return []
        if not self._ensure_built():
            return []

        q_vec = self._vectorizer.transform([query])
        sims = (q_vec @ self._matrix.T).toarray().ravel()
        if sims.size == 0:
            return []

        cand_mask = sims > 0.0
        if allowed_languages:
            lang_set = {lang.lower() for lang in allowed_languages}
            lang_mask = np.array([lg in lang_set for lg in self._langs], dtype=bool)
            filtered_mask = cand_mask & lang_mask
            if np.any(filtered_mask):
                cand_mask = filtered_mask

        pos_indices = np.flatnonzero(cand_mask)
        if pos_indices.size == 0:
            return []

        k = min(top_k, pos_indices.size)
        if pos_indices.size > k:
            part = np.argpartition(-sims[pos_indices], k - 1)[:k]
            top_indices = pos_indices[part]
        else:
            top_indices = pos_indices
        top_indices = top_indices[np.argsort(-sims[top_indices])]

        results: List[RetrievalResult] = []
        for idx in top_indices:
            sim = float(sims[idx])
            results.append(
                RetrievalResult(
                    chunk_id=self._cids[idx],
                    document=self._texts[idx],
                    metadata=self._metas[idx],
                    distance=max(0.0, 1.0 - sim),
                    similarity=sim,
                    collection_name="lexical_tfidf",
                )
            )
        return results


class CrossEncoderReranker:
    """Lazy Cross-Encoder reranker returning sigmoid(logit) scores in (0, 1)."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        max_length: int = 384,
        device: str = "auto",
        score_fn: Optional[Callable[[str, Sequence[str]], Sequence[float]]] = None,
    ):
        self.model_name = model_name
        self.max_length = max_length
        self.device = device
        self._score_fn = score_fn
        self._tokenizer = None
        self._model = None
        self._resolved_device: Optional[str] = None

    def _ensure_loaded(self) -> None:
        if self._score_fn is not None or (self._model is not None and self._tokenizer is not None):
            return

        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        if self.device == "auto":
            self._resolved_device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self._resolved_device = self.device

        self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self._model = (
            AutoModelForSequenceClassification.from_pretrained(self.model_name)
            .to(self._resolved_device)
            .eval()
        )
        logger.info("Loaded CrossEncoderReranker %s on %s", self.model_name, self._resolved_device)

    def score_pairs(self, query: str, documents: Sequence[str], batch_size: int = 16) -> List[float]:
        """Return sigmoid-normalized relevance probabilities for (query, doc) pairs."""
        if not documents:
            return []
        if self._score_fn is not None:
            raw = [float(s) for s in self._score_fn(query, documents)]
            return [1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, s)))) for s in raw]

        import torch

        self._ensure_loaded()
        probs: List[float] = []
        with torch.no_grad():
            for start in range(0, len(documents), batch_size):
                batch_docs = [d[:2000] for d in documents[start : start + batch_size]]
                encoded = self._tokenizer(
                    [query] * len(batch_docs),
                    batch_docs,
                    padding=True,
                    truncation=True,
                    max_length=self.max_length,
                    return_tensors="pt",
                )
                encoded = {k: v.to(self._resolved_device) for k, v in encoded.items()}
                logits = self._model(**encoded).logits.view(-1).detach().cpu().tolist()
                if isinstance(logits, float):
                    logits = [logits]
                for logit in logits:
                    clamped = max(-50.0, min(50.0, float(logit)))
                    probs.append(1.0 / (1.0 + math.exp(-clamped)))
        return probs


def weighted_rrf_fuse(
    channels: Sequence[Tuple[str, Sequence[RetrievalResult], float]],
    k0: int = 40,
    top_k: int = 25,
) -> List[RetrievalResult]:
    """Fuse multiple ranked channels using weighted Reciprocal Rank Fusion."""
    rrf_scores: Dict[str, float] = {}
    best_by_id: Dict[str, RetrievalResult] = {}

    for channel_name, items, weight in channels:
        if not items or weight <= 0:
            continue
        for rank, item in enumerate(items, start=1):
            cid = item.chunk_id
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (weight / (k0 + rank))
            if cid not in best_by_id:
                best_by_id[cid] = RetrievalResult(
                    chunk_id=cid,
                    document=item.document,
                    metadata=dict(item.metadata),
                    distance=item.distance,
                    similarity=item.similarity,
                    collection_name=item.collection_name or channel_name,
                )
            else:
                cur = best_by_id[cid]
                if not cur.document and item.document:
                    cur.document = item.document
                if not cur.metadata and item.metadata:
                    cur.metadata = dict(item.metadata)
                if item.distance < cur.distance:
                    cur.distance = item.distance
                    cur.similarity = item.similarity
                    if cur.collection_name == "lexical_tfidf" and item.collection_name != "lexical_tfidf":
                        cur.collection_name = item.collection_name

    ranked_cids = sorted(
        rrf_scores.keys(),
        key=lambda cid: (-rrf_scores[cid], best_by_id[cid].distance, cid),
    )

    fused: List[RetrievalResult] = []
    for cid in ranked_cids[:top_k]:
        res = best_by_id[cid]
        res.rrf_score = rrf_scores[cid]
        res.final_score = rrf_scores[cid]
        fused.append(res)
    return fused


def blend_rerank_and_rrf(
    query: str,
    candidates: Sequence[RetrievalResult],
    reranker: Optional[CrossEncoderReranker],
    top_k_rerank: int = 25,
    reranker_weight: float = 0.85,
    rrf_blend_weight: float = 0.15,
    final_top_k: int = 5,
) -> List[RetrievalResult]:
    """Rerank top RRF candidates and blend sigmoid(logit) with normalized RRF rank score."""
    if not candidates:
        return []
    if reranker is None or top_k_rerank <= 0:
        return list(candidates[:final_top_k])

    pool = list(candidates[:top_k_rerank])
    probs = reranker.score_pairs(query, [c.document for c in pool])

    blended: List[RetrievalResult] = []
    for rrf_rank, (cand, prob) in enumerate(zip(pool, probs), start=1):
        rrf_norm = (1.0 / (10.0 + rrf_rank)) / (1.0 / 11.0)
        final_score = reranker_weight * float(prob) + rrf_blend_weight * rrf_norm
        blended.append(
            RetrievalResult(
                chunk_id=cand.chunk_id,
                document=cand.document,
                metadata=cand.metadata,
                distance=cand.distance,
                similarity=cand.similarity,
                collection_name=cand.collection_name,
                rrf_score=cand.rrf_score,
                rerank_score=float(prob),
                final_score=final_score,
            )
        )

    blended.sort(key=lambda r: (-r.final_score, -r.rrf_score, r.chunk_id))
    return blended[:final_top_k]


class ChromaRetriever:
    """
    Query interface for retrieving relevant chunks from ChromaDB collections.
    Supports both raw single-collection vector queries and 3-stage Hybrid + Rerank search.
    """

    def __init__(
        self,
        chroma_manager: Optional[ChromaManager] = None,
        config: Optional[VectorStoreConfig] = None,
        lexical_index: Optional[LexicalTfidfIndex] = None,
        reranker: Optional[CrossEncoderReranker] = None,
    ):
        self.config = config or VectorStoreConfig()
        self.manager = chroma_manager or ChromaManager(self.config)
        self._lexical_index = lexical_index
        self._reranker = reranker

    def _get_lexical_index(self) -> LexicalTfidfIndex:
        if self._lexical_index is None:
            self._lexical_index = LexicalTfidfIndex(
                chunks_path=self.config.all_chunks_path,
                ngram_range=self.config.lexical_ngram_range,
                max_features=self.config.lexical_max_features,
            )
        return self._lexical_index

    def _get_reranker(self) -> Optional[CrossEncoderReranker]:
        if not self.config.enable_reranker:
            return None
        if self._reranker is None:
            self._reranker = CrossEncoderReranker(
                model_name=self.config.reranker_model,
                max_length=self.config.reranker_max_length,
                device=self.config.reranker_device,
            )
        return self._reranker

    def query_by_vector(
        self,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 5,
        where: Optional[Dict[str, Any]] = None,
        where_document: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievalResult]:
        """Query top-k nearest neighbors in a collection using a pre-computed embedding vector."""
        collection = self.manager.get_collection(collection_name)

        query_kwargs: Dict[str, Any] = {
            "query_embeddings": [query_vector],
            "n_results": top_k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            query_kwargs["where"] = where
        if where_document:
            query_kwargs["where_document"] = where_document

        raw_results = collection.query(**query_kwargs)

        results: List[RetrievalResult] = []
        ids = raw_results.get("ids", [[]])[0]
        docs = raw_results.get("documents", [[]])[0]
        metas = raw_results.get("metadatas", [[]])[0]
        dists = raw_results.get("distances", [[]])[0]

        for cid, doc, meta, dist in zip(ids, docs, metas, dists):
            cos_dist = float(dist)
            cos_sim = max(0.0, min(1.0, 1.0 - cos_dist))
            results.append(
                RetrievalResult(
                    chunk_id=cid,
                    document=doc or "",
                    metadata=meta or {},
                    distance=cos_dist,
                    similarity=cos_sim,
                    collection_name=collection_name,
                )
            )

        return results

    def _safe_query_collection(
        self,
        collection_name: str,
        query_vector: Optional[List[float]],
        top_k: int,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievalResult]:
        if not query_vector or top_k <= 0:
            return []
        try:
            res = self.query_by_vector(
                collection_name=collection_name,
                query_vector=query_vector,
                top_k=top_k,
                where=where,
            )
            if where and not res:
                res = self.query_by_vector(
                    collection_name=collection_name,
                    query_vector=query_vector,
                    top_k=top_k,
                )
            return res
        except Exception as exc:
            logger.warning("Dense query failed on '%s': %s", collection_name, exc)
            return []

    def hybrid_search(
        self,
        query_text: str,
        qwen3_vector: Optional[List[float]] = None,
        jina_vector: Optional[List[float]] = None,
        top_k: Optional[int] = None,
        where: Optional[Dict[str, Any]] = None,
        allowed_languages: Optional[Sequence[str]] = None,
        enable_reranker: Optional[bool] = None,
        top_k_rerank: Optional[int] = None,
    ) -> List[RetrievalResult]:
        """
        Execute 3-stage Hybrid + Rerank retrieval across qwen3_text, jina_code, and TF-IDF:
        1. Dense Top-100 from qwen3_text and jina_code + Lexical Top-100 (TF-IDF ngram 1-2).
        2. Weighted RRF fusion (k0=40, dense=1.0, lexical=0.8) -> Top-25 candidates.
        3. Optional Cross-Encoder reranking -> 0.85 * sigmoid(logit) + 0.15 * rrf_norm -> Top-K.
        """
        if not query_text or not query_text.strip():
            return []

        cfg = self.config
        final_k = top_k if top_k is not None else cfg.final_top_k
        use_reranker = cfg.enable_reranker if enable_reranker is None else enable_reranker
        rerank_k = top_k_rerank if top_k_rerank is not None else cfg.top_k_rerank

        qwen_hits = self._safe_query_collection(cfg.qwen3.name, qwen3_vector, cfg.dense_top_k, where=where)
        jina_hits = self._safe_query_collection(cfg.jina.name, jina_vector, cfg.dense_top_k, where=where)
        lex_hits = self._get_lexical_index().search(
            query_text,
            top_k=cfg.lexical_top_k,
            allowed_languages=allowed_languages,
        )

        rrf_top = max(cfg.rrf_candidate_top_k, rerank_k if use_reranker else final_k, final_k)
        fused = weighted_rrf_fuse(
            channels=[
                (cfg.qwen3.name, qwen_hits, cfg.dense_weight),
                (cfg.jina.name, jina_hits, cfg.dense_weight),
                ("lexical_tfidf", lex_hits, cfg.lexical_weight),
            ],
            k0=cfg.rrf_k0,
            top_k=rrf_top,
        )

        # Enrich missing metadata from chunk source when available
        lex_idx = self._lexical_index
        if lex_idx is not None:
            for item in fused:
                chunk_meta = lex_idx.get_chunk_metadata(item.chunk_id)
                if chunk_meta:
                    merged = dict(chunk_meta)
                    merged.update(item.metadata)
                    item.metadata = merged

        if not use_reranker:
            return fused[:final_k]

        reranker = self._get_reranker()
        return blend_rerank_and_rrf(
            query=query_text,
            candidates=fused,
            reranker=reranker,
            top_k_rerank=rerank_k,
            reranker_weight=cfg.reranker_weight,
            rrf_blend_weight=cfg.rrf_blend_weight,
            final_top_k=final_k,
        )

    def query_by_chunk_id(
        self,
        collection_name: str,
        chunk_id: str,
        top_k: int = 5,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievalResult]:
        """Query top-k nearest neighbors using an existing chunk's stored vector as the query."""
        collection = self.manager.get_collection(collection_name)
        chunk_data = collection.get(ids=[chunk_id], include=["embeddings"])
        embeddings = chunk_data.get("embeddings")
        if embeddings is None or len(embeddings) == 0:
            raise KeyError(f"Chunk ID '{chunk_id}' not found in collection '{collection_name}'")

        query_vector = embeddings[0]
        if hasattr(query_vector, "tolist"):
            query_vector = query_vector.tolist()

        return self.query_by_vector(
            collection_name=collection_name,
            query_vector=query_vector,
            top_k=top_k,
            where=where,
        )

    def get_by_id(
        self,
        collection_name: str,
        chunk_id: str,
    ) -> Optional[RetrievalResult]:
        """Fetch a specific document and its metadata by chunk ID."""
        collection = self.manager.get_collection(collection_name)
        data = collection.get(
            ids=[chunk_id],
            include=["documents", "metadatas"],
        )
        ids = data.get("ids", [])
        if not ids:
            return None
        return RetrievalResult(
            chunk_id=ids[0],
            document=data.get("documents", [""])[0],
            metadata=data.get("metadatas", [{}])[0],
            distance=0.0,
            similarity=1.0,
            collection_name=collection_name,
        )
