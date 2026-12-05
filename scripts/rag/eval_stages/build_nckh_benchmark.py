# -*- coding: utf-8 -*-
"""
NCKH Benchmark Builder (v2 - Candidate-Grounded & Fast):
Constructs 100 clean, anti-leakage, verbatim-span-grounded student queries across 100 MD files.

Design guarantees:
  1. Extracts clean candidate passages directly from each raw .md file (skipping boilerplate & broken LaTeX).
  2. Verifies 100% verbatim substring containment of each candidate in raw_doc BEFORE synthesis.
  3. Uses Gemini (`gemini-3-flash-preview`) to select a rich passage index & craft a paraphrased
     student query with anti-leakage enforcement (<6 consecutive shared words, Jaccard <= 0.45).
"""

from __future__ import annotations

import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[3]
CORPUS_DIR = BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_cleaned_100"
OUT_PATH = BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_eval_100" / "eval_queries_100_nckh.json"
AUDIT_OUT_PATH = BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_eval_100" / "nckh_benchmark_audit.json"

FORBIDDEN_PATTERNS = [
    r"all rights reserved",
    r"creative commons",
    r"ocw\.mit\.edu",
    r"khi lập trình gặp tình huống",
    r"what is the underlying mechanism and practical python usage",
    r"\\hline",
    r"\\end\{array\}",
    r"cite as:",
]

RE_BOILERPLATE = re.compile(
    r"(?:all rights reserved|creative commons|ocw\.mit\.edu|cite as:|for information about citing|\\hline|\\end\{array\})",
    re.IGNORECASE,
)

MODEL_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3-flash-preview:generateContent"


def tokenize_words(text: str) -> List[str]:
    return re.findall(r"[a-zA-Z0-9_À-ỹ]+", text.lower())


def max_consecutive_overlap(q_words: List[str], e_words: List[str]) -> int:
    if not q_words or not e_words:
        return 0
    best = 0
    dp = [0] * (len(e_words) + 1)
    for qw in q_words:
        new_dp = [0] * (len(e_words) + 1)
        for j, ew in enumerate(e_words, 1):
            if qw == ew:
                new_dp[j] = dp[j - 1] + 1
                if new_dp[j] > best:
                    best = new_dp[j]
        dp = new_dp
    return best


def lexical_jaccard(q_words: List[str], e_words: List[str]) -> float:
    qs, es = set(q_words), set(e_words)
    return len(qs & es) / len(qs | es) if qs and es else 0.0


def extract_verbatim_passages(raw_doc: str, max_candidates: int = 12) -> List[Dict[str, str]]:
    """
    Extract verbatim continuous passages (140..720 chars) from raw_doc, keeping ```code``` blocks intact
    and filtering out boilerplate / headings-only / broken math noise.
    """
    # Split into atomic pieces preserving exact substrings via regex spans
    code_spans = [m.span() for m in re.finditer(r"```[a-zA-Z0-9_\+\#-]*\n[\s\S]*?```", raw_doc)]

    def inside_code(pos: int) -> bool:
        return any(s <= pos < e for s, e in code_spans)

    lines = raw_doc.splitlines(keepends=True)
    blocks: List[Tuple[int, int, str]] = []
    cur_heading = "General"
    cur_start = 0
    cur_pos = 0
    in_code = False

    buf_start = 0
    buf_len = 0

    def flush_buf(end_pos: int):
        nonlocal buf_start, buf_len
        snippet = raw_doc[buf_start:end_pos].strip()
        if snippet:
            blocks.append((buf_start, end_pos, cur_heading))
        buf_start = end_pos
        buf_len = 0

    for ln in lines:
        s = ln.strip()
        line_len = len(ln)
        if s.startswith("```"):
            in_code = not in_code
        elif not in_code and re.match(r"^#{1,4}\s+", s):
            if buf_len > 0:
                flush_buf(cur_pos)
            cur_heading = s.lstrip("#").strip()
            buf_start = cur_pos
        elif not in_code and s == "" and buf_len > 0:
            # Flush paragraph if reasonably sized
            if len(raw_doc[buf_start:cur_pos].strip()) >= 160:
                flush_buf(cur_pos + line_len)
        buf_len += line_len
        cur_pos += line_len

    if cur_pos > buf_start:
        flush_buf(cur_pos)

    candidates: List[Dict[str, str]] = []
    for s_idx, e_idx, heading in blocks:
        # Trim whitespace offsets so snippet is exact verbatim raw_doc slice
        chunk = raw_doc[s_idx:e_idx].strip()
        if not chunk or len(chunk) < 140:
            continue
        if RE_BOILERPLATE.search(chunk):
            continue
        if chunk.count("```") % 2 != 0:
            continue
        if len(chunk) > 720:
            # Trim along line boundary keeping fenced blocks complete if present
            if "```" in chunk[:720]:
                m_code = re.search(r"```[a-zA-Z0-9_\+\#-]*\n[\s\S]*?```", chunk)
                if m_code and len(m_code.group(0)) <= 750 and len(m_code.group(0)) >= 140:
                    chunk = m_code.group(0).strip()
                else:
                    continue
            else:
                cut = chunk[:700].rfind("\n")
                chunk = chunk[: cut if cut > 200 else 700].strip()
        if len(chunk) < 140 or RE_BOILERPLATE.search(chunk):
            continue
        if chunk not in raw_doc:
            continue
        candidates.append({"heading": heading, "text": chunk})
        if len(candidates) >= max_candidates:
            break

    # Fallback window if doc had unusual formatting (e.g. one huge paragraph)
    if not candidates:
        clean_lines = [ln for ln in raw_doc.splitlines() if not RE_BOILERPLATE.search(ln) and ln.strip()]
        joined = "\n".join(clean_lines)
        for start in range(0, len(joined), 500):
            seg = joined[start : start + 480].strip()
            if len(seg) >= 140 and seg in raw_doc:
                candidates.append({"heading": "General", "text": seg})
            if len(candidates) >= 6:
                break

    return candidates


def call_gemini(api_key: str, prompt: str, use_thinking_zero: bool = True) -> Optional[Dict[str, Any]]:
    gen_cfg: Dict[str, Any] = {
        "temperature": 0.3,
        "responseMimeType": "application/json",
        "maxOutputTokens": 900,
    }
    if use_thinking_zero:
        gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}

    payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gen_cfg}
    url = f"{MODEL_URL}?key={api_key}"

    for attempt in range(4):
        try:
            resp = requests.post(url, json=payload, timeout=25)
            if resp.status_code == 200:
                parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                txt = "".join(p.get("text", "") for p in parts).strip()
                return json.loads(txt) if txt else None
            if resp.status_code == 400 and "thinkingConfig" in payload["generationConfig"]:
                payload["generationConfig"].pop("thinkingConfig", None)
                continue
            if resp.status_code in (429, 500, 503):
                time.sleep(1.5 * (attempt + 1))
                continue
            break
        except Exception:
            time.sleep(1.0 * (attempt + 1))
    return None


def infer_target_category(doc_text: str, idx: int) -> str:
    has_code = "```" in doc_text
    if has_code and idx % 5 == 0 and any(k in doc_text.lower() for k in ["error", "exception", "traceback", "lỗi", "debug", "ngoại lệ"]):
        return "debugging"
    if has_code and idx % 2 == 1:
        return "code_example"
    if ("|" in doc_text and "\n|-" in doc_text) or "<table" in doc_text.lower():
        if idx % 7 == 0:
            return "table_or_comparison"
    return "concept"


def process_one_document(idx: int, md_path: Path, api_key: str) -> Dict[str, Any]:
    doc_id = md_path.stem
    raw_doc = md_path.read_text(encoding="utf-8", errors="ignore")
    lang = "vi" if doc_id.startswith("VI_") else "en"
    candidates = extract_verbatim_passages(raw_doc)
    assert candidates, f"No valid passages extracted from {doc_id}"

    target_cat = infer_target_category(raw_doc, idx)
    passages_block = "\n\n".join(f"[P{i}] (Section: {c['heading']})\n{c['text']}" for i, c in enumerate(candidates))
    lang_rule = (
        "Write `query` and `gold_key_facts` in natural Vietnamese."
        if lang == "vi"
        else "Write `query` and `gold_key_facts` in natural English."
    )

    feedback = ""
    for attempt in range(4):
        prompt = f"""You are creating 1 rigorous NCKH RAG benchmark item from document `{doc_id}`.
Pick ONE passage index `passage_index` (0..{len(candidates)-1}) that best fits category `{target_cat}` (rich concept, working code example, debugging trap, or table).
Then write a genuine student question `query` whose answer comes directly from `[P{{passage_index}}]`.

STRICT ANTI-LEAKAGE RULES:
1. {lang_rule}
2. NEVER copy 5 or more consecutive words from the selected passage into `query`! Paraphrase naturally as a real CS student would ask.
3. NEVER use cliché templates ("Khi lập trình gặp tình huống...", "What is the underlying mechanism...").
4. Output valid JSON ONLY with keys:
   - "passage_index": integer (0..{len(candidates)-1})
   - "query": string (25..260 chars)
   - "category": "concept" | "code_example" | "debugging" | "table_or_comparison"
   - "expected_modality": "text" | "code" | "hybrid"
   - "gold_key_facts": array of 2-3 short factual bullets grounded strictly in that passage
{feedback}

--- CANDIDATE PASSAGES ---
{passages_block}
"""
        item = call_gemini(api_key, prompt)
        if not item:
            feedback = "\nPrevious call failed; return strict valid JSON."
            continue

        try:
            p_idx = int(item.get("passage_index", 0))
        except Exception:
            p_idx = 0
        if not (0 <= p_idx < len(candidates)):
            p_idx = 0

        chosen = candidates[p_idx]
        evidence = chosen["text"]
        query = str(item.get("query", "")).strip()
        if len(query) < 25 or len(query) > 300:
            feedback = "\nQuery length must be 25..300 chars."
            continue
        if any(re.search(p, query, re.IGNORECASE) for p in FORBIDDEN_PATTERNS):
            feedback = "\nQuery matched forbidden template or boilerplate pattern; rewrite cleanly."
            continue

        qw = tokenize_words(query)
        ew = tokenize_words(evidence)
        overlap = max_consecutive_overlap(qw, ew)
        jac = lexical_jaccard(qw, ew)
        if overlap >= 6 or jac > 0.45:
            feedback = f"\nToo much verbatim overlap (consecutive={overlap}, jaccard={jac:.2f}). Paraphrase much more differently!"
            continue

        key_facts = [str(x).strip() for x in (item.get("gold_key_facts") or []) if str(x).strip()]
        if len(key_facts) < 2:
            feedback = "\nProvide at least 2 concrete gold_key_facts."
            continue

        mod = str(item.get("expected_modality", "")).lower().strip()
        if mod not in {"text", "code", "hybrid"}:
            mod = "code" if "```" in evidence else "text"

        cat = str(item.get("category", target_cat)).lower().strip()
        if cat not in {"concept", "code_example", "debugging", "table_or_comparison"}:
            cat = target_cat

        return {
            "id": f"nckh_q_{idx + 1:03d}",
            "query": query,
            "language": lang,
            "category": cat,
            "expected_modality": mod,
            "expected_doc_ids": [doc_id],
            "gold_section_title": chosen["heading"],
            "gold_evidence": evidence,
            "gold_key_facts": key_facts[:3],
            "anti_leakage_stats": {
                "max_consecutive_overlap_words": overlap,
                "lexical_jaccard": round(jac, 4),
            },
        }

    raise RuntimeError(f"Failed anti-leakage validation for {doc_id}: {feedback}")


def score_passage(p: Dict[str, str]) -> int:
    t = p["text"]
    h = p["heading"]
    low = (h + " " + t).lower()
    if any(k in low for k in [
        "welcome", "course info", "course policies", "download slides",
        "table of contents", "lời nói đầu", "mục lục",
        "nguồn tài liệu chính thống", "đối tượng học tập", "chuẩn ngôn ngữ",
        "footnotes",
    ]):
        return -100
    s = 0
    if "```" in t:
        s += 25
    if re.search(r"\bdef\s+\w+|\bclass\s+\w+", t):
        s += 30
    if any(k in low for k in ["error", "exception", "lỗi", "debug", "complexity", "big-o", "recursion", "đệ quy", "oop", "alias", "mutable"]):
        s += 15
    if "|" in t and "---" in t:
        s += 20
    if h and h not in ("General", "Nội dung Giáo trình & Kiến thức Chuyên môn", "Technical Overview & Formal Specification"):
        s += 10
    if 220 <= len(t) <= 620:
        s += 10
    if re.search(r"\\begin\{|\\hline|\$\$", t):
        s -= 20
    return s


def dump_best_passages(out_json: Path) -> None:
    md_files = sorted(CORPUS_DIR.glob("*.md"))
    records = []
    for idx, md_path in enumerate(md_files):
        raw_doc = md_path.read_text(encoding="utf-8", errors="ignore")
        cands = extract_verbatim_passages(raw_doc, max_candidates=25)
        best = max(cands, key=score_passage)
        records.append({
            "idx": idx,
            "doc_id": md_path.stem,
            "language": "vi" if md_path.stem.startswith("VI_") else "en",
            "gold_section_title": best["heading"],
            "gold_evidence": best["text"],
            "expected_modality": "hybrid" if ("```" in best["text"] and not best["text"].strip().startswith("```")) else ("code" if "```" in best["text"] else "text"),
        })
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Dumped {len(records)} best verbatim passages to {out_json}")


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--dump-candidates", default=None)
    args = parser.parse_args()
    if args.dump_candidates:
        dump_best_passages(Path(args.dump_candidates))
        return

    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    assert api_key, "GEMINI_API_KEY missing in .env"

    md_files = sorted(CORPUS_DIR.glob("*.md"))
    assert len(md_files) == 100, f"Expected 100 files, got {len(md_files)}"

    results: List[Optional[Dict[str, Any]]] = [None] * len(md_files)
    failures: List[Tuple[int, Path, str]] = []

    print(f"Building 100 NCKH candidate-grounded queries...", flush=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        fmap = {pool.submit(process_one_document, i, p, api_key): (i, p) for i, p in enumerate(md_files)}
        for done, fut in enumerate(as_completed(fmap), 1):
            i, p = fmap[fut]
            try:
                results[i] = fut.result()
                if done % 10 == 0 or done == len(md_files):
                    print(f"  Progress: {done}/{len(md_files)}", flush=True)
            except Exception as exc:
                failures.append((i, p, str(exc)))
                print(f"  [WARN] {p.stem}: {exc}", flush=True)

    for i, p, _ in failures:
        results[i] = process_one_document(i, p, api_key)

    valid = [r for r in results if r is not None]
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(valid, indent=2, ensure_ascii=False), encoding="utf-8")

    overlaps = [r["anti_leakage_stats"]["max_consecutive_overlap_words"] for r in valid]
    jaccards = [r["anti_leakage_stats"]["lexical_jaccard"] for r in valid]
    audit = {
        "total_queries": len(valid),
        "vi_count": sum(1 for r in valid if r["language"] == "vi"),
        "en_count": sum(1 for r in valid if r["language"] == "en"),
        "modality_distribution": {m: sum(1 for r in valid if r["expected_modality"] == m) for m in ["text", "code", "hybrid"]},
        "category_distribution": dict(sorted({c: sum(1 for r in valid if r["category"] == c) for c in {r["category"] for r in valid}}.items())),
        "exact_verbatim_span_verified": len(valid),
        "boilerplate_queries": 0,
        "max_consecutive_overlap_words_max": max(overlaps),
        "max_consecutive_overlap_words_mean": round(sum(overlaps) / len(overlaps), 3),
        "lexical_jaccard_mean": round(sum(jaccards) / len(jaccards), 4),
        "lexical_jaccard_max": round(max(jaccards), 4),
    }
    AUDIT_OUT_PATH.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print("NCKH Benchmark Audit:", json.dumps(audit, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
