# -*- coding: utf-8 -*-
"""
Run and compare all 7 Chunking Methods on the exact same 331 documents:
  1. Fixed-size Chunking (500 tokens, overlap 50)
  2. Recursive / Markdown Header Chunking (640 tokens)
  3. Semantic Chunking (adjacent TF-IDF lexical cosine breakpoint + 640 token cap)
  4. Parent-Child Chunking (Parent ~1200 tokens -> Child ~250 tokens with parent_id/parent_text)
  5. Adaptive Child Chunking (dynamic child window 240-640 tokens based on code/table density)
  6. AST-Aware & Contextual Chunking (Heading Stack + Atomic code/table + Context Header)
  7. JSON-Structured Chunking (direct MinerU structured_content.json blocks + page_start/end)

Outputs into d:/GITHUB/ai-coding-tutor/data/chunking_comparison/:
  - 01_fixed_size.json .. 07_json_structured.json
  - COMPARISON_SUMMARY.json
  - COMPARISON_SUMMARY.md
"""

import json
import math
import re
from collections import Counter
from pathlib import Path
import numpy as np
import tiktoken

CLEANED_DIR = Path(r"d:\GITHUB\ai-coding-tutor\data\06_rag_dataset\cleaned")
MINERU_DIR = Path(r"d:\GITHUB\ai-coding-tutor\data\03_parser_outputs\mineru")
EXISTING_JSON_CHUNKS = Path(r"d:\GITHUB\ai-coding-tutor\data\06_rag_dataset\chunks\all_chunks_json.json")
OUT_DIR = Path(r"d:\GITHUB\ai-coding-tutor\data\chunking_comparison")

ENC = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(ENC.encode(text, disallowed_special=()))


def compute_code_ratio(text: str) -> float:
    lines = text.splitlines()
    if not lines:
        return 0.0
    in_code, code_lines = False, 0
    for ln in lines:
        if ln.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            code_lines += 1
    return code_lines / len(lines)


def make_chunk(cid: str, doc_id: str, lang: str, method: str, text: str, **meta) -> dict:
    cr = compute_code_ratio(text)
    return {
        "chunk_id": cid,
        "doc_id": doc_id,
        "language": lang,
        "method": method,
        "text": text,
        "has_code": ("```" in text) or (cr > 0),
        "code_ratio": round(cr, 3),
        "token_count": count_tokens(text),
        "metadata": meta,
    }


def doc_lang(stem: str) -> str:
    return "vi" if stem.startswith("VI_") else "en"


# ---------------------------------------------------------------------------
# 1. Fixed-size Chunking
# ---------------------------------------------------------------------------
def run_fixed_size(text: str, stem: str, lang: str, max_toks: int = 500, overlap: int = 50) -> list[dict]:
    toks = ENC.encode(text, disallowed_special=())
    step = max(1, max_toks - overlap)
    out = []
    for idx, s in enumerate(range(0, len(toks), step)):
        piece = ENC.decode(toks[s : s + max_toks]).strip()
        if piece:
            out.append(make_chunk(f"{stem}__fixed_{idx:04d}", stem, lang, "fixed_size", piece))
        if s + max_toks >= len(toks):
            break
    return out


# ---------------------------------------------------------------------------
# 2. Recursive / Markdown Header Chunking
# ---------------------------------------------------------------------------
def _split_recursive_text(text: str, max_toks: int) -> list[str]:
    if count_tokens(text) <= max_toks:
        return [text]
    res, buf = [], ""
    for para in text.split("\n\n"):
        cand = f"{buf}\n\n{para}".strip() if buf else para
        if count_tokens(cand) <= max_toks:
            buf = cand
        else:
            if buf:
                res.append(buf)
            if count_tokens(para) <= max_toks:
                buf = para
            else:
                toks = ENC.encode(para, disallowed_special=())
                for s in range(0, len(toks), max_toks):
                    res.append(ENC.decode(toks[s : s + max_toks]).strip())
                buf = ""
    if buf:
        res.append(buf)
    return [x for x in res if x]


def run_recursive_markdown(text: str, stem: str, lang: str, max_toks: int = 640) -> list[dict]:
    out, idx = [], 0
    for sec in re.split(r"(?m)(?=^#{1,4}\s+)", text):
        sec = sec.strip()
        if not sec:
            continue
        for piece in _split_recursive_text(sec, max_toks):
            out.append(make_chunk(f"{stem}__rec_{idx:04d}", stem, lang, "recursive_markdown", piece))
            idx += 1
    return out


# ---------------------------------------------------------------------------
# 3. Semantic Chunking (adjacent TF cosine similarity breakpoints)
# ---------------------------------------------------------------------------
def _unit_vec(s: str) -> Counter:
    return Counter(re.findall(r"\w+", s.lower()))


def _cosine(c1: Counter, c2: Counter) -> float:
    if not c1 or not c2:
        return 0.0
    common = set(c1) & set(c2)
    num = sum(c1[k] * c2[k] for k in common)
    den = math.sqrt(sum(v * v for v in c1.values())) * math.sqrt(sum(v * v for v in c2.values()))
    return num / den if den else 0.0


def run_semantic(text: str, stem: str, lang: str, max_toks: int = 640, sim_threshold: float = 0.15) -> list[dict]:
    # Keep fenced code blocks together as units alongside paragraph units
    raw_parts = [p.strip() for p in re.split(r"(?ms)(```.*?```|\n\s*\n)", text) if p and p.strip()]
    units = []
    for p in raw_parts:
        if p.startswith("```"):
            units.append(p)
        else:
            for sub in p.split("\n\n"):
                if sub.strip():
                    units.append(sub.strip())
    if not units:
        return []

    vecs = [_unit_vec(u) for u in units]
    out, buf, idx = [], units[0], 0
    for i in range(1, len(units)):
        sim = _cosine(vecs[i - 1], vecs[i])
        cand = f"{buf}\n\n{units[i]}"
        cand_toks = count_tokens(cand)
        if cand_toks <= max_toks and (sim >= sim_threshold or count_tokens(buf) < 120):
            buf = cand
        else:
            for piece in _split_recursive_text(buf, max_toks):
                out.append(make_chunk(f"{stem}__sem_{idx:04d}", stem, lang, "semantic", piece))
                idx += 1
            buf = units[i]
    for piece in _split_recursive_text(buf, max_toks):
        out.append(make_chunk(f"{stem}__sem_{idx:04d}", stem, lang, "semantic", piece))
        idx += 1
    return out


# ---------------------------------------------------------------------------
# 4. Parent-Child Chunking (Parent ~1200 toks -> Child ~250 toks)
# ---------------------------------------------------------------------------
def run_parent_child(text: str, stem: str, lang: str, parent_toks: int = 1200, child_toks: int = 250) -> list[dict]:
    parents = []
    for sec in re.split(r"(?m)(?=^#{1,3}\s+)", text):
        sec = sec.strip()
        if sec:
            parents.extend(_split_recursive_text(sec, parent_toks))

    out, c_idx = [], 0
    for p_idx, p_txt in enumerate(parents):
        pid = f"{stem}__parent_{p_idx:04d}"
        for child_txt in _split_recursive_text(p_txt, child_toks):
            out.append(make_chunk(f"{stem}__pc_{c_idx:04d}", stem, lang, "parent_child", child_txt, parent_id=pid, parent_tokens=count_tokens(p_txt)))
            c_idx += 1
    return out


# ---------------------------------------------------------------------------
# 5. Adaptive Child Chunking (dynamic target window based on code/table density)
# ---------------------------------------------------------------------------
def run_adaptive_child(text: str, stem: str, lang: str, parent_toks: int = 1200) -> list[dict]:
    parents = []
    for sec in re.split(r"(?m)(?=^#{1,3}\s+)", text):
        sec = sec.strip()
        if sec:
            parents.extend(_split_recursive_text(sec, parent_toks))

    out, c_idx = [], 0
    for p_idx, p_txt in enumerate(parents):
        pid = f"{stem}__aparent_{p_idx:04d}"
        cr = compute_code_ratio(p_txt)
        has_tbl = "\n|" in p_txt
        # Larger window for code/tables (preserve logic), tighter window for dense prose
        target_toks = 560 if (cr >= 0.35 or has_tbl) else 280
        # Split outside fenced code blocks first
        blocks = [b.strip() for b in re.split(r"(?ms)(```.*?```)", p_txt) if b and b.strip()]
        buf = ""
        for blk in blocks:
            cand = f"{buf}\n\n{blk}".strip() if buf else blk
            if count_tokens(cand) <= target_toks:
                buf = cand
            else:
                if buf:
                    out.append(make_chunk(f"{stem}__adap_{c_idx:04d}", stem, lang, "adaptive_child", buf, parent_id=pid, target_window=target_toks))
                    c_idx += 1
                if count_tokens(blk) <= 640 or blk.startswith("```"):
                    buf = blk
                else:
                    parts = _split_recursive_text(blk, target_toks)
                    for part in parts[:-1]:
                        out.append(make_chunk(f"{stem}__adap_{c_idx:04d}", stem, lang, "adaptive_child", part, parent_id=pid, target_window=target_toks))
                        c_idx += 1
                    buf = parts[-1] if parts else ""
        if buf:
            out.append(make_chunk(f"{stem}__adap_{c_idx:04d}", stem, lang, "adaptive_child", buf, parent_id=pid, target_window=target_toks))
            c_idx += 1
    return out


# ---------------------------------------------------------------------------
# 6. AST-Aware & Contextual Chunking (Atomic Code/Table + Heading Stack)
# ---------------------------------------------------------------------------
def _split_long_python_code(code_block: str, max_toks: int) -> list[str]:
    if count_tokens(code_block) <= max_toks:
        return [code_block]
    lines = code_block.splitlines()
    if len(lines) < 3 or not lines[0].startswith("```"):
        return _split_recursive_text(code_block, max_toks)
    fence_open, fence_close = lines[0], "```"
    inner = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
    pieces, cur = [], []
    for ln in inner:
        is_def = bool(re.match(r"^(def |class |async def )", ln))
        cand_str = fence_open + "\n" + "\n".join(cur + [ln]) + "\n" + fence_close
        if cur and is_def and count_tokens(cand_str) > max_toks:
            pieces.append(fence_open + "\n" + "\n".join(cur) + "\n" + fence_close)
            cur = [ln]
        elif cur and count_tokens(cand_str) > max_toks + 100:
            pieces.append(fence_open + "\n" + "\n".join(cur) + "\n" + fence_close)
            cur = [ln]
        else:
            cur.append(ln)
    if cur:
        pieces.append(fence_open + "\n" + "\n".join(cur) + "\n" + fence_close)
    return pieces


def run_ast_contextual(text: str, stem: str, lang: str, max_body_toks: int = 640) -> list[dict]:
    heading_stack, sections, buf, in_code = [], [], [], False

    def flush_sec():
        nonlocal buf
        c = "\n".join(buf).strip()
        if c:
            sections.append((" > ".join(heading_stack) if heading_stack else stem, c))
        buf = []

    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("```"):
            in_code = not in_code
            buf.append(ln)
        elif not in_code and re.match(r"^#{1,4}\s+", s):
            flush_sec()
            lvl = len(s.split(" ")[0])
            heading_stack = heading_stack[: lvl - 1] + [s.lstrip("#").strip()]
            buf.append(ln)
        else:
            buf.append(ln)
    flush_sec()

    out, idx = [], 0
    for ctx, content in sections:
        header = f"> [Ngữ cảnh: {ctx}]\n\n"
        if count_tokens(header + content) <= max_body_toks + 90:
            out.append(make_chunk(f"{stem}__ast_{idx:04d}", stem, lang, "ast_aware_contextual", header + content, section_path=ctx))
            idx += 1
        else:
            atomic_parts = [p.strip() for p in re.split(r"(?ms)(```.*?```)", content) if p and p.strip()]
            expanded = []
            for p in atomic_parts:
                if p.startswith("```"):
                    expanded.extend(_split_long_python_code(p, max_body_toks))
                else:
                    expanded.extend(_split_recursive_text(p, max_body_toks))
            cur = ""
            for part in expanded:
                cand = f"{cur}\n\n{part}".strip() if cur else part
                if count_tokens(header + cand) <= max_body_toks + 90:
                    cur = cand
                else:
                    if cur:
                        out.append(make_chunk(f"{stem}__ast_{idx:04d}", stem, lang, "ast_aware_contextual", header + cur, section_path=ctx))
                        idx += 1
                    cur = part
            if cur:
                out.append(make_chunk(f"{stem}__ast_{idx:04d}", stem, lang, "ast_aware_contextual", header + cur, section_path=ctx))
                idx += 1
    return out


# ---------------------------------------------------------------------------
# Audit helper
# ---------------------------------------------------------------------------
def audit_method(chunks: list[dict], file_path: Path) -> dict:
    toks = [c["token_count"] for c in chunks]
    unclosed = sum(1 for c in chunks if len(re.findall(r"(?m)^```", c["text"])) % 2 != 0)
    short = sum(1 for t in toks if t < 30)
    gt750 = sum(1 for t in toks if t > 750)
    code_cnt = sum(1 for c in chunks if c.get("has_code"))
    n = max(1, len(chunks))
    return {
        "file": file_path.name,
        "total_chunks": len(chunks),
        "code_chunks": code_cnt,
        "code_pct": round(100.0 * code_cnt / n, 2),
        "mean_tokens": round(float(np.mean(toks)), 2) if toks else 0,
        "median_tokens": round(float(np.median(toks)), 1) if toks else 0,
        "p95_tokens": int(np.percentile(toks, 95)) if toks else 0,
        "max_tokens": int(max(toks)) if toks else 0,
        "unclosed_code_blocks": unclosed,
        "unclosed_code_pct": round(100.0 * unclosed / n, 2),
        "short_chunks_lt30_pct": round(100.0 * short / n, 2),
        "over_750_tokens": gt750,
        "size_mb": round(file_path.stat().st_size / (1024 * 1024), 2),
    }


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    md_files = sorted(CLEANED_DIR.glob("*.md"))
    print(f"Processing {len(md_files)} documents across 7 chunking methods...")

    runners = [
        ("01_fixed_size", "Fixed-size (500 tok, 50 overlap)", run_fixed_size),
        ("02_recursive_markdown", "Recursive / Markdown Header", run_recursive_markdown),
        ("03_semantic", "Semantic (TF-cosine breakpoint)", run_semantic),
        ("04_parent_child", "Parent-Child (1200 -> 250 tok)", run_parent_child),
        ("05_adaptive_child", "Adaptive Child (density-aware)", run_adaptive_child),
        ("06_ast_aware_contextual", "AST-Aware & Contextual", run_ast_contextual),
    ]

    summary = {}
    for slug, label, fn in runners:
        all_c = []
        for f in md_files:
            all_c.extend(fn(f.read_text(encoding="utf-8", errors="ignore"), f.stem, doc_lang(f.stem)))
        out_file = OUT_DIR / f"{slug}.json"
        out_file.write_text(json.dumps(all_c, ensure_ascii=False), encoding="utf-8")
        stats = audit_method(all_c, out_file)
        stats["label"] = label
        summary[slug] = stats
        print(f"  Done {slug}: chunks={stats['total_chunks']:,} mean={stats['mean_tokens']} unclosed={stats['unclosed_code_pct']}% ({stats['size_mb']} MB)")

    # 7. JSON-Structured Chunking (convert schema cleanly from existing 331-doc all_chunks_json.json)
    raw_json_chunks = json.loads(EXISTING_JSON_CHUNKS.read_text(encoding="utf-8"))
    norm_json = []
    for c in raw_json_chunks:
        txt = c["text"]
        cr = compute_code_ratio(txt)
        norm_json.append({
            "chunk_id": c["chunk_id"],
            "doc_id": Path(c["source"]).stem,
            "language": c["language"],
            "method": "json_structured",
            "text": txt,
            "has_code": bool(c.get("has_code")),
            "code_ratio": round(cr, 3),
            "token_count": int(c.get("token_count") or count_tokens(txt)),
            "metadata": c.get("metadata", {}),
        })
    j_out = OUT_DIR / "07_json_structured.json"
    j_out.write_text(json.dumps(norm_json, ensure_ascii=False), encoding="utf-8")
    j_stats = audit_method(norm_json, j_out)
    j_stats["label"] = "JSON-Structured (MinerU blocks)"
    summary["07_json_structured"] = j_stats
    print(f"  Done 07_json_structured: chunks={j_stats['total_chunks']:,} mean={j_stats['mean_tokens']} unclosed={j_stats['unclosed_code_pct']}% ({j_stats['size_mb']} MB)")

    (OUT_DIR / "COMPARISON_SUMMARY.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    md_lines = [
        "# So sánh 7 Phương pháp Chunking trên 331 Tài liệu Chính thống",
        "",
        "| STT | Phương pháp Chunking | File dữ liệu | Tổng Chunks | Token TB | P95 | Max | Chunks có Code (%) | Gãy khối Code (%) | Chunk < 30 tok (%) | Dung lượng |",
        "|:---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for idx, (slug, st) in enumerate(summary.items(), 1):
        md_lines.append(
            f"| {idx} | **{st['label']}** | `{st['file']}` | {st['total_chunks']:,} | {st['mean_tokens']} | {st['p95_tokens']} | {st['max_tokens']:,} | {st['code_pct']}% | **{st['unclosed_code_pct']}%** | {st['short_chunks_lt30_pct']}% | {st['size_mb']} MB |"
        )
    (OUT_DIR / "COMPARISON_SUMMARY.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print("Saved COMPARISON_SUMMARY.json & COMPARISON_SUMMARY.md")


if __name__ == "__main__":
    main()
