# -*- coding: utf-8 -*-
"""
Stage 4 (Optional End-to-End Downstream RAG & Socratic Faithfulness Judge):
Compares baseline (`2_Recursive_MD_640`) vs proposed (`5_AST_Contextual_640`) on a
stratified subset (N=30: 15 VI + 15 EN) through the Socratic Tutor prompt and scores:
  1. Context Key-Fact Recall (how many gold_key_facts appear in retrieved Top-3 chunks)
  2. Answer Faithfulness (grounded strictly in retrieved context, 0.0-1.0)
  3. Socratic Pedagogical Quality (guides student without dumping full solution, 0.0-1.0)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import requests
from dotenv import load_dotenv

from stage3_statistical_report import tokenize_bm25, wilcoxon_paired_pvalue

BASE_DIR = Path(__file__).resolve().parents[3]
MODEL_NAME = "gemini-3-flash-preview"


def retrieve_top_k_bm25(query: str, chunks: List[Dict[str, Any]], k: int = 3) -> List[Dict[str, Any]]:
    import math
    doc_tokens = [tokenize_bm25(c["text"]) for c in chunks]
    N = len(doc_tokens)
    avgdl = sum(len(t) for t in doc_tokens) / max(1, N)
    df: Counter[str] = Counter()
    tf_list = []
    for toks in doc_tokens:
        cnt = Counter(toks)
        tf_list.append(cnt)
        for t in cnt:
            df[t] += 1
    idf = {t: math.log((N - n + 0.5) / (n + 0.5) + 1.0) for t, n in df.items()}
    scores = np.zeros(N, dtype=np.float64)
    for qt in tokenize_bm25(query):
        if qt not in idf:
            continue
        for i in range(N):
            f = tf_list[i].get(qt, 0)
            if f:
                scores[i] += idf[qt] * ((f * 2.5) / (f + 1.5 * (0.25 + 0.75 * len(doc_tokens[i]) / max(1.0, avgdl))))
    return [chunks[i] for i in np.argsort(-scores)[:k]]


def call_gemini(api_key: str, prompt: str, json_mode: bool = False) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL_NAME}:generateContent?key={api_key}"
    payload: Dict[str, Any] = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 900},
    }
    if json_mode:
        payload["generationConfig"]["responseMimeType"] = "application/json"
    for attempt in range(3):
        try:
            r = requests.post(url, json=payload, timeout=45)
            if r.status_code == 200:
                parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                return "".join(p.get("text", "") for p in parts).strip()
            time.sleep(1.5 * (attempt + 1))
        except Exception:
            time.sleep(1.0 * (attempt + 1))
    return ""


def evaluate_query_e2e(api_key: str, q: Dict[str, Any], top_chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    ctx_str = "\n\n---\n\n".join(f"[Chunk {i+1} | {c['id']}]\n{c['text']}" for i, c in enumerate(top_chunks))
    tutor_prompt = f"""You are a Socratic AI Programming Tutor. Answer ONLY using the provided Context chunks.
Guide the student with clear reasoning and 1-2 Socratic check questions rather than dumping a whole program.
If context is insufficient, state clearly what is missing.

Question: {q['query']}

Context:
{ctx_str}
"""
    answer = call_gemini(api_key, tutor_prompt, json_mode=False)
    judge_prompt = f"""Score this RAG Tutor response strictly as JSON with keys:
- "context_key_fact_recall": float 0.0..1.0 (fraction of gold_key_facts supported by the retrieved Context chunks)
- "answer_faithfulness": float 0.0..1.0 (fraction of tutor claims directly grounded in Context without hallucination)
- "socratic_pedagogical_score": float 0.0..1.0 (helpful technical guidance + Socratic question without full code dump)

Question: {q['query']}
Gold Key Facts: {json.dumps(q.get('gold_key_facts', []), ensure_ascii=False)}
Retrieved Context:
{ctx_str}

Tutor Response:
{answer}
"""
    raw_judge = call_gemini(api_key, judge_prompt, json_mode=True)
    try:
        scores = json.loads(raw_judge)
    except Exception:
        scores = {"context_key_fact_recall": 0.0, "answer_faithfulness": 0.0, "socratic_pedagogical_score": 0.0}
    return {
        "id": q["id"],
        "context_key_fact_recall": float(scores.get("context_key_fact_recall", 0.0)),
        "answer_faithfulness": float(scores.get("answer_faithfulness", 0.0)),
        "socratic_pedagogical_score": float(scores.get("socratic_pedagogical_score", 0.0)),
    }


def main():
    parser = argparse.ArgumentParser(description="Stage 4: Downstream End-to-End Socratic RAG Eval")
    parser.add_argument("--out-dir", default=str(BASE_DIR / "data" / "kaggle_chunking_eval" / "eval_stages_out"))
    parser.add_argument("--queries-path", default=str(BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_eval_100" / "eval_queries_100_nckh.json"))
    parser.add_argument("--sample-n", type=int, default=20, help="Stratified subset size (half VI, half EN)")
    args = parser.parse_args()

    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    assert api_key, "GEMINI_API_KEY required in .env"

    out_dir = Path(args.out_dir)
    queries = json.loads(Path(args.queries_path).read_text(encoding="utf-8"))
    vi_q = [q for q in queries if q.get("language") == "vi"][: args.sample_n // 2]
    en_q = [q for q in queries if q.get("language") == "en"][: args.sample_n - len(vi_q)]
    subset = vi_q + en_q

    strategies = ["2_Recursive_MD_640", "5_AST_Contextual_640"]
    all_scores: Dict[str, List[Dict[str, Any]]] = {}
    for st in strategies:
        chunks = json.loads((out_dir / f"chunks_{st}.json").read_text(encoding="utf-8"))
        all_scores[st] = []
        for q in subset:
            top3 = retrieve_top_k_bm25(q["query"], chunks, k=3)
            all_scores[st].append(evaluate_query_e2e(api_key, q, top3))

    summary: Dict[str, Any] = {"sample_n": len(subset), "strategies": {}, "paired_wilcoxon": {}}
    metrics = ["context_key_fact_recall", "answer_faithfulness", "socratic_pedagogical_score"]
    for st in strategies:
        summary["strategies"][st] = {
            m: round(float(np.mean([r[m] for r in all_scores[st]])), 4) for m in metrics
        }
    for m in metrics:
        a = [r[m] for r in all_scores["5_AST_Contextual_640"]]
        b = [r[m] for r in all_scores["2_Recursive_MD_640"]]
        summary["paired_wilcoxon"][m] = wilcoxon_paired_pvalue(a, b)

    (out_dir / "stage4_downstream_rag_eval.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Stage 4 DONE:", json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
