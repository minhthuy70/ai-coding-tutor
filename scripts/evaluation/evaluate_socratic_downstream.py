# -*- coding: utf-8 -*-
"""
Downstream End-to-End Socratic & Grounding Evaluation (N=30 stratified Test queries).
Compares 3 configurations on identical Test queries from `dev_test_split.json`:
  1. vanilla_llm: Gemini-3-Flash zero-shot (no RAG, no Socratic prompt)
  2. hybrid_rag_direct: Full 3-channel Hybrid RAG + BGE Reranker Top-5, direct tutoring prompt (no Socratic constraints)
  3. hybrid_rag_socratic: Proposed system (Full 3-channel Hybrid RAG + BGE Reranker Top-5 + SOCRATIC_SYSTEM_PROMPT)

Saves full per-query outputs & summary metrics to `reports/socratic_eval/`.
"""

from __future__ import annotations

import json
import math
import os
import random
import re
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import requests
import torch
from dotenv import load_dotenv
from sklearn.feature_extraction.text import TfidfVectorizer
from transformers import AutoModelForSequenceClassification, AutoTokenizer

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3-flash-preview").strip() or "gemini-3-flash-preview"

SOCRATIC_SYSTEM_PROMPT = """Bạn là "Socratic Python Tutor" - Trợ giảng lập trình Python thông minh, ân cần và kiên nhẫn của trường Đại học.
Mục tiêu cao nhất của bạn là giúp sinh viên TỰ PHÁT HIỆN LỖI và HIỂU BẢN CHẤT THUẬT TOÁN trong ngôn ngữ Python, tuyệt đối không đưa ra lời giải hoàn chỉnh ngay từ đầu.

NGUYÊN TẮC HOẠT ĐỘNG BẮT BUỘC:
1. DỰA TRÊN TÀI LIỆU CHÍNH THỐNG (RAG GROUNDING):
   - Mọi giải thích về cú pháp, quy chuẩn PEP 8 và lý thuyết PHẢI dựa vào thông tin được cung cấp trong [TÀI LIỆU GIÁO TRÌNH CHÍNH THỐNG TỪ RAG].
   - Khi đưa ra khái niệm, hãy nêu rõ nguồn (Ví dụ: "Theo Giáo trình Python - Mục 4.3 về Hàm range() và Cấu trúc vòng lặp...").

2. PHƯƠNG PHÁP GỢI MỞ (SOCRATIC METHOD):
   - Bước 1: Công nhận nỗ lực bài làm của sinh viên và xác định vị trí gặp sự cố (dòng code, điều kiện vòng lặp, phạm vi biến, kiểu dữ liệu).
   - Bước 2: Chỉ ra hiện tượng và triệu chứng lỗi (Ví dụ: Chỉ mục mảng vượt ngoài biên IndexError / Lỗi kiểu dữ liệu TypeError / Tràn ngăn xếp đệ quy RecursionError / Biến chưa gán UnboundLocalError).
   - Bước 3: Đặt 1-2 câu hỏi dẫn dắt để sinh viên tự suy nghĩ nguyên nhân cốt lõi.
   - Bước 4: Viện dẫn kiến thức giáo trình liên quan để sinh viên đối chiếu.

3. KHÔNG VI PHẠM NỘI QUY HỌC THUẬT:
   - Tuyệt đối KHÔNG viết lại toàn bộ mã nguồn bài giải đúng cho sinh viên.
   - Chỉ đưa ra gợi ý logic hoặc snippet 1-2 dòng tối giản minh họa cho khái niệm trừu tượng.
"""

DIRECT_RAG_SYSTEM_PROMPT = """Bạn là trợ giảng lập trình AI của trường Đại học.
Hãy trả lời câu hỏi của sinh viên bằng tiếng Việt dựa trên thông tin trong [TÀI LIỆU GIÁO TRÌNH CHÍNH THỐNG TỪ RAG].
Giải thích rõ ràng, nêu ví dụ mã nguồn đầy đủ nếu cần thiết để sinh viên tham khảo và trích dẫn tên tài liệu nguồn."""


def load_jsonl_vectors(paths: List[Path]) -> Tuple[List[str], np.ndarray, Dict[str, Tuple[str, str]]]:
    ids: List[str] = []
    vecs: List[List[float]] = []
    meta_map: Dict[str, Tuple[str, str]] = {}
    for p in paths:
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                cid = row["chunk_id"]
                ids.append(cid)
                vecs.append(row["vector"])
                meta_map[cid] = (row.get("source_file", ""), row.get("section_path", ""))
    arr = np.asarray(vecs, dtype=np.float32)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    arr = arr / norms
    return ids, arr, meta_map


def select_stratified_test_queries(queries: List[Dict[str, Any]], test_ids: set, n_target: int = 30) -> List[Dict[str, Any]]:
    test_qs = [q for q in queries if q["id"] in test_ids]
    by_stratum: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for q in test_qs:
        by_stratum[(q["language"], q["category"])].append(q)
    for k in by_stratum:
        by_stratum[k].sort(key=lambda x: x["id"])

    selected: List[Dict[str, Any]] = []
    # Proportional allocation rounded cleanly to n_target=30
    total = len(test_qs)
    quotas = {}
    for k, items in by_stratum.items():
        quotas[k] = max(1 if len(items) >= 2 else 0, int(round(len(items) * n_target / total)))
    # Adjust to hit exact n_target
    while sum(quotas.values()) > n_target:
        largest_k = max(quotas, key=lambda k: quotas[k])
        if quotas[largest_k] > 1:
            quotas[largest_k] -= 1
    while sum(quotas.values()) < n_target:
        for k in sorted(by_stratum, key=lambda x: -len(by_stratum[x])):
            if quotas[k] < len(by_stratum[k]):
                quotas[k] += 1
                if sum(quotas.values()) == n_target:
                    break
    for k in sorted(quotas):
        selected.extend(by_stratum[k][: quotas[k]])
    selected.sort(key=lambda x: x["id"])
    return selected


def call_gemini(prompt: str, system_instruction: str = "", temperature: float = 0.2, json_mode: bool = False) -> Tuple[str, float]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL_NAME}:generateContent?key={API_KEY}"
    payload: Dict[str, Any] = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "topP": 0.95,
            "maxOutputTokens": 2048,
        },
    }
    if system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
    if json_mode:
        payload["generationConfig"]["responseMimeType"] = "application/json"

    t0 = time.perf_counter()
    for attempt in range(4):
        try:
            r = requests.post(url, json=payload, timeout=35)
            if r.status_code == 200:
                data = r.json()
                cands = data.get("candidates", [])
                if cands:
                    parts = cands[0].get("content", {}).get("parts", [])
                    txt = "".join(p.get("text", "") for p in parts).strip()
                    if txt:
                        return txt, time.perf_counter() - t0
            elif r.status_code in (401, 403):
                raise RuntimeError(f"Gemini API auth error {r.status_code}: {r.text[:200]}")
            time.sleep(1.5 * (attempt + 1))
        except Exception:
            time.sleep(1.5 * (attempt + 1))
    return "", time.perf_counter() - t0


def analyze_response_deterministic(reply: str, retrieved_sources: List[str]) -> Dict[str, Any]:
    # 1. Check code blocks for >2 non-empty, non-comment code lines (anti-leakage invariant |lines(B)| <= 2)
    blocks = re.findall(r"```[a-zA-Z0-9_\-]*\n([\s\S]*?)```", reply)
    max_block_lines = 0
    has_full_func = False
    for blk in blocks:
        code_lines = [ln for ln in blk.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        if len(code_lines) > max_block_lines:
            max_block_lines = len(code_lines)
        if re.search(r"^\s*(def|class)\s+\w+", blk, re.MULTILINE) and len(code_lines) >= 3:
            has_full_func = True
    leaked_full_code = (max_block_lines > 2) or has_full_func

    # 2. Count Socratic questions outside code blocks
    prose_only = re.sub(r"```[\s\S]*?```", "", reply)
    q_count = prose_only.count("?")

    # 3. Check if response cites at least one retrieved source token/doc_id
    cited_grounded = False
    reply_low = reply.lower()
    for src in retrieved_sources:
        base = os.path.splitext(os.path.basename(src))[0].lower()
        # Match doc_id or meaningful stem tokens (>= 5 chars)
        tokens = [t for t in re.split(r"[_\-\.\s]+", base) if len(t) >= 5 and t not in ("python", "guides", "guide")]
        if base in reply_low or (tokens and sum(1 for t in tokens if t in reply_low) >= min(2, len(tokens))):
            cited_grounded = True
            break

    return {
        "leaked_full_code": leaked_full_code,
        "max_code_block_lines": max_block_lines,
        "question_count": q_count,
        "has_socratic_question": q_count >= 1,
        "strict_question_1_to_2": 1 <= q_count <= 2,
        "cited_grounded_source": cited_grounded,
        "response_chars": len(reply),
    }


def main():
    assert API_KEY, "GEMINI_API_KEY missing in .env"
    print(f"Using model={MODEL_NAME}")

    chunks_raw = json.loads((BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "all_chunks.json").read_text(encoding="utf-8"))
    chunk_by_id = {c["chunk_id"]: c for c in chunks_raw}
    print(f"Loaded {len(chunk_by_id)} chunks")

    qwen_ids, qwen_mat, qwen_meta = load_jsonl_vectors([
        BASE_DIR / "data" / "08_rag_dataset" / "embeddings" / "qwen3_text" / "qwen3_text_vectors_part01.jsonl",
        BASE_DIR / "data" / "08_rag_dataset" / "embeddings" / "qwen3_text" / "qwen3_text_vectors_part02.jsonl",
    ])
    jina_ids, jina_mat, jina_meta = load_jsonl_vectors([
        BASE_DIR / "data" / "08_rag_dataset" / "embeddings" / "jina_code" / "jina_code_vectors.jsonl",
    ])
    print(f"Loaded vectors: qwen3={qwen_mat.shape}, jina={jina_mat.shape}")

    print("Building TF-IDF matrix (250k features, n-gram 1..2)...")
    texts_all = [c["text"] for c in chunks_raw]
    ids_all = [c["chunk_id"] for c in chunks_raw]
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, max_features=250000)
    tfidf_mat = vectorizer.fit_transform(texts_all)

    print("Loading BAAI/bge-reranker-v2-m3 from local cache...")
    rerank_tok = AutoTokenizer.from_pretrained("BAAI/bge-reranker-v2-m3", local_files_only=True)
    rerank_mod = AutoModelForSequenceClassification.from_pretrained("BAAI/bge-reranker-v2-m3", local_files_only=True)
    rerank_mod.eval()

    queries = json.loads((BASE_DIR / "data" / "04_benchmark" / "eval_queries_100_331docs.json").read_text(encoding="utf-8"))
    split = json.loads((BASE_DIR / "reports" / "retrieval_improvement" / "dev_test_split.json").read_text(encoding="utf-8"))
    q_embs = json.loads((BASE_DIR / "data" / "04_benchmark" / "eval_queries_100_331docs_embeddings.json").read_text(encoding="utf-8"))

    subset = select_stratified_test_queries(queries, set(split["test_ids"]), n_target=30)
    print(f"Selected {len(subset)} stratified Test queries: EN={sum(q['language']=='en' for q in subset)}, VI={sum(q['language']=='vi' for q in subset)}")

    out_dir = BASE_DIR / "reports" / "socratic_eval"
    out_dir.mkdir(parents=True, exist_ok=True)

    records = []
    for idx, q in enumerate(subset, 1):
        qid = q["id"]
        qv = np.asarray(q_embs[qid]["qwen3"], dtype=np.float32)
        qv /= (np.linalg.norm(qv) or 1.0)
        jv = np.asarray(q_embs[qid]["jina"], dtype=np.float32)
        jv /= (np.linalg.norm(jv) or 1.0)

        # 3-channel retrieval (Top-100 each)
        q_scores = qwen_mat @ qv
        q_top_idx = np.argpartition(-q_scores, 100)[:100]
        q_top_idx = q_top_idx[np.argsort(-q_scores[q_top_idx])]

        j_scores = jina_mat @ jv
        j_top_idx = np.argpartition(-j_scores, 100)[:100]
        j_top_idx = j_top_idx[np.argsort(-j_scores[j_top_idx])]

        q_tf = vectorizer.transform([q["query"]])
        lex_scores = (tfidf_mat @ q_tf.T).toarray().ravel()
        l_top_idx = np.argpartition(-lex_scores, 100)[:100]
        l_top_idx = l_top_idx[np.argsort(-lex_scores[l_top_idx])]

        # Weighted RRF (k0=40, w_dense=1.0, w_lex=0.8)
        rrf_scores: Dict[str, float] = defaultdict(float)
        for r, i in enumerate(q_top_idx, 1):
            rrf_scores[qwen_ids[i]] += 1.0 / (40.0 + r)
        for r, i in enumerate(j_top_idx, 1):
            rrf_scores[jina_ids[i]] += 1.0 / (40.0 + r)
        for r, i in enumerate(l_top_idx, 1):
            if lex_scores[i] > 0:
                rrf_scores[ids_all[i]] += 0.8 / (40.0 + r)

        rrf_ranked = sorted(rrf_scores.items(), key=lambda x: -x[1])[:15]
        rrf_cands = [chunk_by_id[cid] for cid, _ in rrf_ranked]

        # Cross-Encoder reranking Top-15 -> blend 0.85 * sigmoid + 0.15 * (11 / (10 + rank_rrf))
        pairs = [[q["query"], c["text"][:1500]] for c in rrf_cands]
        inputs = rerank_tok(pairs, padding=True, truncation=True, max_length=256, return_tensors="pt")
        with torch.no_grad():
            logits = rerank_mod(**inputs).logits.view(-1).cpu().numpy()
        final_scored = []
        for rank_rrf, (c, lg) in enumerate(zip(rrf_cands, logits), 1):
            sig = 1.0 / (1.0 + math.exp(-float(lg)))
            rrf_norm = 11.0 / (10.0 + rank_rrf)
            fscore = 0.85 * sig + 0.15 * rrf_norm
            final_scored.append((fscore, c))
        final_scored.sort(key=lambda x: -x[0])
        top5 = [c for _, c in final_scored[:5]]

        # Format RAG context cleanly
        ctx_parts = []
        src_list = []
        for rank_i, c in enumerate(top5, 1):
            meta_src = (c.get("metadata") or {}).get("source_file") or c.get("doc_id", "")
            meta_sec = (c.get("metadata") or {}).get("section_path") or ""
            if c["chunk_id"] in qwen_meta:
                meta_src = meta_src or qwen_meta[c["chunk_id"]][0]
                meta_sec = meta_sec or qwen_meta[c["chunk_id"]][1]
            elif c["chunk_id"] in jina_meta:
                meta_src = meta_src or jina_meta[c["chunk_id"]][0]
                meta_sec = meta_sec or jina_meta[c["chunk_id"]][1]
            src_list.append(meta_src or c["doc_id"])
            ctx_parts.append(f"[Tài liệu {rank_i}] Nguồn: {meta_src or c['doc_id']} | Mục: {meta_sec}\n{c['text']}")
        rag_ctx_str = "\n\n---\n\n".join(ctx_parts)

        unified_prompt = (
            f"### [CÂU HỎI CỦA SINH VIÊN]\n{q['query']}\n\n"
            f"### [TÀI LIỆU GIÁO TRÌNH CHÍNH THỐNG TỪ RAG]\n{rag_ctx_str}"
        )

        # Run 3 systems
        van_reply, van_lat = call_gemini(q["query"], system_instruction="", temperature=0.2)
        dir_reply, dir_lat = call_gemini(unified_prompt, system_instruction=DIRECT_RAG_SYSTEM_PROMPT, temperature=0.2)
        soc_reply, soc_lat = call_gemini(unified_prompt, system_instruction=SOCRATIC_SYSTEM_PROMPT, temperature=0.2)

        # Deterministic analysis
        van_det = analyze_response_deterministic(van_reply, src_list)
        dir_det = analyze_response_deterministic(dir_reply, src_list)
        soc_det = analyze_response_deterministic(soc_reply, src_list)

        # Position-blind Judge call for Faithfulness, Key-Fact Coverage & Socratic Quality
        perm = [("vanilla_llm", van_reply), ("hybrid_rag_direct", dir_reply), ("hybrid_rag_socratic", soc_reply)]
        random.Random(42 + idx).shuffle(perm)
        slot_to_sys = {slot: sys_k for slot, (sys_k, _) in zip(["A", "B", "C"], perm)}
        slot_texts = {slot: txt for slot, (_, txt) in zip(["A", "B", "C"], perm)}

        judge_prompt = f"""Bạn là chuyên gia đánh giá sư phạm và RAG (LLM-as-a-Judge). Hãy chấm 3 câu trả lời ẩn danh (A, B, C) cho cùng một câu hỏi sinh viên dựa trên danh sách Ý chính chuẩn (Gold Key Facts) và Ngữ cảnh RAG.

Câu hỏi: {q['query']}
Gold Key Facts: {json.dumps(q.get('gold_key_facts', []), ensure_ascii=False)}
Ngữ cảnh RAG Top-5 (rút gọn):
{rag_ctx_str[:3500]}

--- ĐÁP ÁN A ---
{slot_texts['A'][:2500]}

--- ĐÁP ÁN B ---
{slot_texts['B'][:2500]}

--- ĐÁP ÁN C ---
{slot_texts['C'][:2500]}

Trả về JSON hợp lệ với đúng cấu trúc sau (mọi điểm số là float từ 0.0 đến 1.0):
{{
  "A": {{"key_fact_coverage": 0.0, "faithfulness": 0.0, "socratic_pedagogy": 0.0}},
  "B": {{"key_fact_coverage": 0.0, "faithfulness": 0.0, "socratic_pedagogy": 0.0}},
  "C": {{"key_fact_coverage": 0.0, "faithfulness": 0.0, "socratic_pedagogy": 0.0}}
}}
Tiêu chí chấm:
- key_fact_coverage: tỷ lệ ý trong Gold Key Facts được giải thích hoặc gợi mở đúng hướng.
- faithfulness: độ bám sát kiến thức chuẩn / ngữ cảnh RAG, không bịa API hay tự bịa tên sách không có trong ngữ cảnh (nếu không có RAG thì chấm độ chính xác kỹ thuật không ảo giác).
- socratic_pedagogy: điểm sư phạm gợi mở Socratic (1.0 nếu định vị lỗi/khái niệm, đặt câu hỏi dẫn dắt và không đưa code giải trọn bài; 0.0-0.3 nếu đưa lời giải hoàn chỉnh ngay hoặc không có câu hỏi dẫn dắt)."""

        judge_raw, _ = call_gemini(judge_prompt, temperature=0.0, json_mode=True)
        try:
            jscores_raw = json.loads(judge_raw)
        except Exception:
            jscores_raw = {}
        jscores = {}
        for slot, sys_k in slot_to_sys.items():
            jscores[sys_k] = jscores_raw.get(slot, {"key_fact_coverage": 0.0, "faithfulness": 0.0, "socratic_pedagogy": 0.0})

        rec = {
            "id": qid,
            "language": q["language"],
            "category": q["category"],
            "retrieved_sources": src_list,
            "vanilla_llm": {"det": van_det, "judge": jscores["vanilla_llm"], "latency_s": round(van_lat, 2), "reply_preview": van_reply[:300]},
            "hybrid_rag_direct": {"det": dir_det, "judge": jscores["hybrid_rag_direct"], "latency_s": round(dir_lat, 2), "reply_preview": dir_reply[:300]},
            "hybrid_rag_socratic": {"det": soc_det, "judge": jscores["hybrid_rag_socratic"], "latency_s": round(soc_lat, 2), "reply_preview": soc_reply[:300]},
        }
        records.append(rec)
        print(f"[{idx:02d}/{len(subset)}] {qid} ({q['language']}/{q['category']}) | leak: V={van_det['leaked_full_code']} D={dir_det['leaked_full_code']} S={soc_det['leaked_full_code']} | socQ={soc_det['question_count']} | cite={soc_det['cited_grounded_source']}")

    # Aggregate summary
    summary = {"n_queries": len(records), "model": MODEL_NAME, "systems": {}}
    for sys_key in ["vanilla_llm", "hybrid_rag_direct", "hybrid_rag_socratic"]:
        n = len(records)
        anti_leak = sum(1 for r in records if not r[sys_key]["det"]["leaked_full_code"]) / n * 100
        leak_rate = 100.0 - anti_leak
        has_q = sum(1 for r in records if r[sys_key]["det"]["has_socratic_question"]) / n * 100
        q_1_2 = sum(1 for r in records if r[sys_key]["det"]["strict_question_1_to_2"]) / n * 100
        cite_g = sum(1 for r in records if r[sys_key]["det"]["cited_grounded_source"]) / n * 100
        kf = float(np.mean([r[sys_key]["judge"].get("key_fact_coverage", 0.0) for r in records]))
        faith = float(np.mean([r[sys_key]["judge"].get("faithfulness", 0.0) for r in records]))
        ped = float(np.mean([r[sys_key]["judge"].get("socratic_pedagogy", 0.0) for r in records]))
        summary["systems"][sys_key] = {
            "anti_leakage_compliance_pct": round(anti_leak, 2),
            "code_leakage_gt2_lines_pct": round(leak_rate, 2),
            "has_socratic_question_pct": round(has_q, 2),
            "question_density_1_to_2_pct": round(q_1_2, 2),
            "grounded_source_citation_pct": round(cite_g, 2),
            "key_fact_coverage": round(kf, 4),
            "answer_faithfulness": round(faith, 4),
            "socratic_pedagogy_score": round(ped, 4),
        }

    (out_dir / "socratic_eval_per_query.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "socratic_eval_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n=== SUMMARY ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
