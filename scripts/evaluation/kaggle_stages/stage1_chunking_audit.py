# -*- coding: utf-8 -*-
"""
Stage 1 (CPU): NCKH-Grade 5-Way Controlled Chunking Ablation & Structural/AST Audit.

Controlled Token Budget (ALL strategies matched at body max_tokens=640, DoD ceiling<=750):
  1. 1_Fixed_640                  : Fixed token sliding window (640 tokens, overlap=64)
  2. 2_Recursive_MD_640           : Fence-aware Markdown heading + paragraph/sentence splitter
  3. 3_Recursive_MD_Contextual_640: Strategy 2 + Anthropic Contextual Header (isolates Header effect)
  4. 4_AST_Only_640               : Production AST/Table atomic splitter WITHOUT Contextual Header (isolates AST/Table effect)
  5. 5_AST_Contextual_640         : Full Production Chunker v3.0 (AST/Table + Contextual Header)

Audits per strategy:
  - Token distribution (min, mean, median, p95, max, exceeding_750_pct, body_short_lt30_pct)
  - Code structural integrity (unclosed_code_pct, python_ast_valid_pct, mid_function_severed_pct)
  - Context Header token overhead %
  - Gold Evidence Span Intactness % (+ 95% Wilson CI) when NCKH query benchmark is available
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import os
import re
import sys
import textwrap
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

try:
    import tiktoken
    ENC = tiktoken.get_encoding("cl100k_base")
except Exception:
    ENC = None

BASE_DIR = Path(__file__).resolve().parents[3]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Import production chunker when available locally so 4/5 match production 100%.
PROD_CHUNKER = None
try:
    from scripts.chunking import chunking_engine as PROD_CHUNKER  # type: ignore
except Exception:
    PROD_CHUNKER = None

MAX_BODY_TOKENS = 640
MAX_TOTAL_TOKENS = 750
MIN_CHUNK_CHARS = 40

RE_CONTEXT_PREFIX = re.compile(r"^[ \t]*>[ \t]*\[(?:Ngữ cảnh|Tài liệu|Context):[^\n]*\](?:[ \t]*\r?\n)*", re.IGNORECASE)
RE_FENCED_BLOCK = re.compile(r"(```[a-zA-Z0-9_\+\#-]*\n[\s\S]*?```)", re.MULTILINE)
RE_SEVERED_START = re.compile(r"^[ \t]{4,}(?:return|yield|self\.|raise|break|continue|elif\b|else:|except\b|finally:)", re.MULTILINE)
RE_SEVERED_END = re.compile(r"^(?:def\s+\w+\s*\(.*\)|async\s+def\s+\w+\s*\(.*\)|class\s+\w+.*|if\s+.*|elif\s+.*|else|for\s+.*|while\s+.*|try|except.*|finally):\s*$")
RE_NON_PY_CUES = re.compile(r"(?:#include\s*<|\bstd::|\bcout\b|\bprintf\s*\(|\bpublic\s+static\s+void\b|\bSELECT\s+.+\bFROM\b|\$\s*(?:pip|python|git)\b)", re.IGNORECASE)
RE_TRACEBACK_OR_REPL = re.compile(r"(?:^>>> |^\.\.\. |Traceback \(most recent call last\):)", re.MULTILINE)


def count_tokens(text: str) -> int:
    if not text:
        return 0
    if PROD_CHUNKER is not None:
        return PROD_CHUNKER.count_tokens(text)
    if ENC is not None:
        return len(ENC.encode(text, disallowed_special=()))
    return max(1, int(len(text) / 3.5))


def slice_tokens(text: str, max_tokens: int) -> str:
    if ENC is not None:
        return ENC.decode(ENC.encode(text, disallowed_special=())[:max_tokens])
    return text[: max_tokens * 3]


def strip_context_header(text: str) -> str:
    return RE_CONTEXT_PREFIX.sub("", text).strip()


def compute_char_code_ratio(text: str) -> float:
    """Production-aligned fenced character ratio computed on body (excluding Context Header)."""
    body = strip_context_header(text)
    if not body:
        return 0.0
    code_chars = sum(len(m.group(0)) for m in RE_FENCED_BLOCK.finditer(body))
    return round(min(1.0, code_chars / max(1, len(body))), 4)


def compute_line_code_ratio(text: str) -> float:
    body = strip_context_header(text)
    lines = body.splitlines()
    if not lines:
        return 0.0
    in_code, code_lines = False, 0
    for ln in lines:
        if ln.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            code_lines += 1
    return round(code_lines / len(lines), 4)


def wilson_ci(successes: int, total: int, z: float = 1.959964) -> Tuple[float, float]:
    if total <= 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total)) / denom
    return (round(100.0 * max(0.0, center - half), 2), round(100.0 * min(1.0, center + half), 2))


# ---------------------------------------------------------------------------
# Strategy 1: Controlled Fixed Token Window (max_tokens=640, overlap=64)
# ---------------------------------------------------------------------------
def chunk_fixed_640(text: str, doc_id: str, max_tokens: int = MAX_BODY_TOKENS, overlap: int = 64) -> List[Dict[str, Any]]:
    chunks: List[Dict[str, Any]] = []
    if ENC is not None:
        tokens = ENC.encode(text, disallowed_special=())
        step = max(1, max_tokens - overlap)
        for i, start in enumerate(range(0, len(tokens), step)):
            piece = ENC.decode(tokens[start : start + max_tokens]).strip()
            if len(piece) >= MIN_CHUNK_CHARS:
                chunks.append({
                    "id": f"{doc_id}__fixed640_{i}",
                    "doc_id": doc_id,
                    "text": piece,
                    "code_ratio": compute_char_code_ratio(piece),
                    "line_code_ratio": compute_line_code_ratio(piece),
                    "section_path": doc_id,
                })
            if start + max_tokens >= len(tokens):
                break
        return chunks

    max_chars, ov_chars = max_tokens * 3, overlap * 3
    step = max(1, max_chars - ov_chars)
    for i, start in enumerate(range(0, len(text), step)):
        piece = text[start : start + max_chars].strip()
        if len(piece) >= MIN_CHUNK_CHARS:
            chunks.append({
                "id": f"{doc_id}__fixed640_{i}",
                "doc_id": doc_id,
                "text": piece,
                "code_ratio": compute_char_code_ratio(piece),
                "line_code_ratio": compute_line_code_ratio(piece),
                "section_path": doc_id,
            })
        if start + max_chars >= len(text):
            break
    return chunks


# ---------------------------------------------------------------------------
# Standalone Production-Parity Helpers (for Kaggle execution without repo tree)
# ---------------------------------------------------------------------------
def _split_by_headings_fence_aware(content: str) -> List[Dict[str, Any]]:
    if PROD_CHUNKER is not None:
        return PROD_CHUNKER.split_by_headings_with_path(content)

    code_spans = [m.span() for m in RE_FENCED_BLOCK.finditer(content)]

    def inside_code(pos: int) -> bool:
        return any(s <= pos < e for s, e in code_spans)

    raw_matches = list(re.finditer(r"^(#{1,4})\s+(.+)$", content, re.MULTILINE))
    matches = [m for m in raw_matches if not inside_code(m.start())]
    if not matches:
        return [{"title": "Chung", "section_path": "Chung", "section_depth": 1, "content": content.strip()}]

    sections: List[Dict[str, Any]] = []
    if matches[0].start() > 0:
        intro = content[: matches[0].start()].strip()
        if intro:
            sections.append({"title": "Mở đầu", "section_path": "Mở đầu", "section_depth": 1, "content": intro})

    stack: List[Dict[str, Any]] = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        lvl = len(m.group(1))
        title = m.group(2).strip()
        sec_content = content[start:end].strip()
        while stack and stack[-1]["level"] >= lvl:
            stack.pop()
        stack.append({"level": lvl, "title": title})
        sections.append({
            "title": title,
            "section_path": " > ".join(h["title"] for h in stack),
            "section_depth": len(stack),
            "content": sec_content,
        })
    return sections


def _split_words_fallback(text: str, max_tokens: int) -> List[str]:
    if PROD_CHUNKER is not None:
        return PROD_CHUNKER.split_by_words_fallback(text, max_tokens)
    words = text.split()
    if not words:
        return [text] if text.strip() else []
    out, curr = [], []
    for w in words:
        cand = " ".join(curr + [w])
        if count_tokens(cand) <= max_tokens:
            curr.append(w)
        else:
            if curr:
                out.append(" ".join(curr))
                curr = [w]
            else:
                out.append(slice_tokens(w, max_tokens))
                curr = []
    if curr:
        out.append(" ".join(curr))
    return out


def _split_large_code_block(code_block: str, max_tokens: int) -> List[str]:
    if PROD_CHUNKER is not None:
        return PROD_CHUNKER.split_large_code_block(code_block, max_tokens)
    lines = code_block.strip().splitlines()
    if len(lines) <= 2:
        return [code_block]
    header, footer = lines[0], lines[-1]
    body_text = "\n".join(lines[1:-1])
    func_splits = re.split(r"\n(?=def\s+\w+\s*\(|class\s+\w+)", body_text)
    if len(func_splits) > 1:
        slices, curr = [], []
        for part in func_splits:
            part = part.strip()
            if not part:
                continue
            cand = f"{header}\n" + "\n\n".join(curr + [part]) + f"\n{footer}"
            if count_tokens(cand) <= max_tokens:
                curr.append(part)
            else:
                if curr:
                    slices.append(f"{header}\n" + "\n\n".join(curr) + f"\n{footer}")
                    curr = []
                if count_tokens(f"{header}\n{part}\n{footer}") > max_tokens:
                    inner = []
                    for pl in part.splitlines():
                        if count_tokens(f"{header}\n" + "\n".join(inner + [pl]) + f"\n{footer}") <= max_tokens:
                            inner.append(pl)
                        else:
                            if inner:
                                slices.append(f"{header}\n" + "\n".join(inner) + f"\n{footer}")
                                inner = []
                            slices.append(f"{header}\n{pl}\n{footer}")
                    if inner:
                        slices.append(f"{header}\n" + "\n".join(inner) + f"\n{footer}")
                else:
                    curr = [part]
        if curr:
            slices.append(f"{header}\n" + "\n\n".join(curr) + f"\n{footer}")
        return slices

    slices, curr_lines = [], []
    for ln in lines[1:-1]:
        if count_tokens("\n".join([header] + curr_lines + [ln, footer])) <= max_tokens:
            curr_lines.append(ln)
        else:
            if curr_lines:
                slices.append("\n".join([header] + curr_lines + [footer]))
                curr_lines = []
            if count_tokens(ln) > max_tokens:
                for sub in _split_words_fallback(ln, max_tokens - 10):
                    slices.append(f"{header}\n{sub}\n{footer}")
            else:
                curr_lines = [ln]
    if curr_lines:
        slices.append("\n".join([header] + curr_lines + [footer]))
    return slices if slices else [code_block]


def _split_large_html_table(html_text: str, max_tokens: int) -> List[str]:
    if PROD_CHUNKER is not None:
        return PROD_CHUNKER.split_large_html_table(html_text, max_tokens)
    rows = re.findall(r"<tr[\s\S]*?</tr>", html_text, re.IGNORECASE)
    if not rows:
        return _split_words_fallback(html_text, max_tokens)
    sub_tables, curr_rows = [], []
    for r in rows:
        cand = "<table>\n" + "\n".join(curr_rows + [r]) + "\n</table>"
        if count_tokens(cand) <= max_tokens:
            curr_rows.append(r)
        else:
            if curr_rows:
                sub_tables.append("<table>\n" + "\n".join(curr_rows) + "\n</table>")
                curr_rows = []
            if count_tokens(r) > max_tokens:
                sub_tables.extend(_split_words_fallback(r, max_tokens))
            else:
                curr_rows = [r]
    if curr_rows:
        sub_tables.append("<table>\n" + "\n".join(curr_rows) + "\n</table>")
    return sub_tables if sub_tables else [html_text]


def _split_large_markdown_table(table_text: str, max_tokens: int) -> List[str]:
    if PROD_CHUNKER is not None:
        return PROD_CHUNKER.split_large_markdown_table(table_text, max_tokens)
    lines = [l.strip() for l in table_text.strip().splitlines() if l.strip()]
    if len(lines) < 3:
        return _split_words_fallback(table_text, max_tokens)
    header_line = lines[0]
    separator_line = lines[1] if re.match(r"^\|?[\s:-|]+\|?$", lines[1]) else "|---|---|"
    data_rows = lines[2:] if separator_line == lines[1] else lines[1:]
    sub_tables, curr_rows = [], []
    for row in data_rows:
        if count_tokens("\n".join([header_line, separator_line] + curr_rows + [row])) <= max_tokens:
            curr_rows.append(row)
        else:
            if curr_rows:
                sub_tables.append("\n".join([header_line, separator_line] + curr_rows))
                curr_rows = []
            if count_tokens(row) > max_tokens:
                sub_tables.extend(_split_words_fallback(row, max_tokens))
            else:
                curr_rows = [row]
    if curr_rows:
        sub_tables.append("\n".join([header_line, separator_line] + curr_rows))
    return sub_tables if sub_tables else [table_text]


def _recursive_ast_table_split(text: str, max_tokens: int = MAX_BODY_TOKENS) -> List[str]:
    if PROD_CHUNKER is not None:
        return PROD_CHUNKER.recursive_token_aware_split(text, max_tokens=max_tokens)
    if count_tokens(text) <= max_tokens:
        return [text]

    # Standalone fallback mirroring chunking_engine.extract_atomic_blocks + table/code splitters
    raw_pieces, last_end = [], 0
    for m in RE_FENCED_BLOCK.finditer(text):
        s, e = m.span()
        if text[last_end:s].strip():
            raw_pieces.append(("text", text[last_end:s].strip()))
        raw_pieces.append(("code", m.group(1).strip()))
        last_end = e
    if text[last_end:].strip():
        raw_pieces.append(("text", text[last_end:].strip()))

    atomic_blocks: List[str] = []
    for kind, piece in raw_pieces:
        if kind == "code":
            atomic_blocks.append(piece)
        else:
            for hp in re.split(r"(<table[\s\S]*?</table>)", piece, flags=re.IGNORECASE):
                hp = hp.strip()
                if not hp:
                    continue
                if hp.lower().startswith("<table") and "</table>" in hp.lower():
                    atomic_blocks.append(hp)
                else:
                    atomic_blocks.extend(p.strip() for p in re.split(r"\n\s*\n", hp) if p.strip())

    units: List[str] = []
    for blk in atomic_blocks:
        if count_tokens(blk) <= max_tokens:
            units.append(blk)
        elif blk.startswith("```") and blk.endswith("```"):
            units.extend(_split_large_code_block(blk, max_tokens))
        elif blk.lower().startswith("<table") and "</table>" in blk.lower():
            units.extend(_split_large_html_table(blk, max_tokens))
        elif "|" in blk and ("\n|" in blk or re.search(r"^\|?[\s:-|]+\|?$", blk, re.MULTILINE)):
            units.extend(_split_large_markdown_table(blk, max_tokens))
        else:
            sents = re.split(r"(?<=[.!?。！？\n])\s+", blk)
            curr = ""
            for s in sents:
                s = s.strip()
                if not s:
                    continue
                if count_tokens(s) > max_tokens:
                    if curr:
                        units.append(curr)
                        curr = ""
                    units.extend(_split_words_fallback(s, max_tokens))
                elif count_tokens(f"{curr}\n{s}" if curr else s) <= max_tokens:
                    curr = f"{curr}\n{s}" if curr else s
                else:
                    if curr:
                        units.append(curr)
                    curr = s
            if curr:
                units.append(curr)

    guaranteed = [g for u in units for g in ([u] if count_tokens(u) <= max_tokens else _split_words_fallback(u, max_tokens))]
    final_chunks, curr_parts = [], []
    for u in guaranteed:
        cand = "\n\n".join(curr_parts + [u]).strip()
        if count_tokens(cand) <= max_tokens:
            curr_parts.append(u)
        else:
            if curr_parts:
                final_chunks.append("\n\n".join(curr_parts).strip())
            curr_parts = [u]
    if curr_parts:
        final_chunks.append("\n\n".join(curr_parts).strip())
    return final_chunks if final_chunks else [text]


def _build_contextual_text(body: str, section_path: str, doc_id: str) -> str:
    if PROD_CHUNKER is not None:
        return PROD_CHUNKER.build_contextual_chunk(body, section_path, f"{doc_id}.md")
    clean_body = body.strip()
    if section_path and section_path not in {"Chung", "Mở đầu"}:
        hdr = f"> [Ngữ cảnh: {section_path}]"
    else:
        hdr = f"> [Tài liệu: {doc_id.replace('_', ' ')}]"
    return f"{hdr}\n\n{clean_body}"


# ---------------------------------------------------------------------------
# Strategies 2 & 3: Fence-Aware Recursive Markdown (Plain vs Contextual)
# ---------------------------------------------------------------------------
def _chunk_recursive_md_core(text: str, doc_id: str, use_contextual: bool, max_tokens: int = MAX_BODY_TOKENS) -> List[Dict[str, Any]]:
    sections = _split_by_headings_fence_aware(text)
    chunks: List[Dict[str, Any]] = []
    idx = 0
    prefix = "rec_ctx" if use_contextual else "rec"

    for sec in sections:
        sec_path = sec["section_path"]
        sec_text = sec["content"].strip()
        if not sec_text:
            continue

        parts: List[str] = []
        if count_tokens(sec_text) <= max_tokens:
            parts.append(sec_text)
        else:
            buf = ""
            for p in [x.strip() for x in re.split(r"\n\s*\n", sec_text) if x.strip()]:
                cand = f"{buf}\n\n{p}".strip() if buf else p
                if count_tokens(cand) <= max_tokens:
                    buf = cand
                else:
                    if buf:
                        parts.append(buf)
                        buf = ""
                    if count_tokens(p) <= max_tokens:
                        buf = p
                    else:
                        # Generic recursive fallback (sentences then words, NO AST awareness)
                        for sp in _split_words_fallback(p, max_tokens):
                            parts.append(sp)
            if buf:
                parts.append(buf)

        for body in parts:
            if len(body.strip()) < MIN_CHUNK_CHARS:
                continue
            idx += 1
            final_text = _build_contextual_text(body, sec_path, doc_id) if use_contextual else body.strip()
            chunks.append({
                "id": f"{doc_id}__{prefix}_{idx:04d}",
                "doc_id": doc_id,
                "text": final_text,
                "code_ratio": compute_char_code_ratio(final_text),
                "line_code_ratio": compute_line_code_ratio(final_text),
                "section_path": sec_path,
            })
    return chunks


def chunk_recursive_md_640(text: str, doc_id: str) -> List[Dict[str, Any]]:
    return _chunk_recursive_md_core(text, doc_id, use_contextual=False)


def chunk_recursive_md_contextual_640(text: str, doc_id: str) -> List[Dict[str, Any]]:
    return _chunk_recursive_md_core(text, doc_id, use_contextual=True)


# ---------------------------------------------------------------------------
# Strategies 4 & 5: Production AST + Table Atomic Splitter (AST_Only vs Full)
# ---------------------------------------------------------------------------
def _chunk_ast_core(text: str, doc_id: str, use_contextual: bool, max_tokens: int = MAX_BODY_TOKENS) -> List[Dict[str, Any]]:
    sections = _split_by_headings_fence_aware(text)
    chunks: List[Dict[str, Any]] = []
    idx = 0
    prefix = "ast_ctx" if use_contextual else "ast_only"

    for sec in sections:
        sec_path = sec["section_path"]
        bodies = _recursive_ast_table_split(sec["content"], max_tokens=max_tokens)
        for body in bodies:
            clean_body = body.strip()
            if len(clean_body) < MIN_CHUNK_CHARS:
                continue
            idx += 1
            final_text = _build_contextual_text(clean_body, sec_path, doc_id) if use_contextual else clean_body
            chunks.append({
                "id": f"{doc_id}__{prefix}_{idx:04d}",
                "doc_id": doc_id,
                "text": final_text,
                "code_ratio": compute_char_code_ratio(final_text),
                "line_code_ratio": compute_line_code_ratio(final_text),
                "section_path": sec_path,
            })
    return chunks


def chunk_ast_only_640(text: str, doc_id: str) -> List[Dict[str, Any]]:
    return _chunk_ast_core(text, doc_id, use_contextual=False)


def chunk_ast_contextual_640(text: str, doc_id: str) -> List[Dict[str, Any]]:
    return _chunk_ast_core(text, doc_id, use_contextual=True)


# ---------------------------------------------------------------------------
# Deep Structural, AST & Gold-Evidence Intactness Audit
# ---------------------------------------------------------------------------
def audit_strategy(
    chunks: List[Dict[str, Any]],
    queries: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    toks = [count_tokens(c["text"]) for c in chunks]
    body_toks = [count_tokens(strip_context_header(c["text"])) for c in chunks]
    header_toks = [max(0, t - bt) for t, bt in zip(toks, body_toks)]

    unclosed = sum(1 for c in chunks if len(re.findall(r"(?m)^```", c["text"])) % 2 != 0)
    exceed_750 = sum(1 for t in toks if t > MAX_TOTAL_TOKENS)
    short_lt30 = sum(1 for bt in body_toks if bt < 30)

    py_blocks_total = 0
    py_blocks_valid = 0
    severed_count = 0

    for c in chunks:
        body = strip_context_header(c["text"])
        for m in re.finditer(r"```(python|py)?\n([\s\S]*?)```", body, re.IGNORECASE):
            lang_tag = (m.group(1) or "").lower()
            code = textwrap.dedent(m.group(2)).strip()
            if not code or RE_TRACEBACK_OR_REPL.search(code) or RE_NON_PY_CUES.search(code):
                continue
            if lang_tag in {"python", "py"} or re.search(r"^(?:def |class |import |from |for |while |if )", code, re.MULTILINE):
                py_blocks_total += 1
                try:
                    ast.parse(code)
                    py_blocks_valid += 1
                except SyntaxError:
                    pass
                lines = [ln for ln in code.splitlines() if ln.strip()]
                if lines and (RE_SEVERED_START.match(lines[0]) or RE_SEVERED_END.match(lines[-1].strip())):
                    severed_count += 1

    res: Dict[str, Any] = {
        "total_chunks": len(chunks),
        "code_routed_chunks": sum(1 for c in chunks if c["code_ratio"] >= 0.5),
        "text_routed_chunks": sum(1 for c in chunks if c["code_ratio"] < 0.5),
        "min_tokens": int(min(toks)) if toks else 0,
        "mean_tokens": round(float(np.mean(toks)), 2) if toks else 0.0,
        "median_tokens": round(float(np.median(toks)), 2) if toks else 0.0,
        "p95_tokens": round(float(np.percentile(toks, 95)), 2) if toks else 0.0,
        "max_tokens": int(max(toks)) if toks else 0,
        "exceeding_750_pct": round(100.0 * exceed_750 / max(1, len(chunks)), 2),
        "body_short_lt30_pct": round(100.0 * short_lt30 / max(1, len(chunks)), 2),
        "context_header_overhead_pct": round(100.0 * sum(header_toks) / max(1, sum(toks)), 2),
        "unclosed_code_pct": round(100.0 * unclosed / max(1, len(chunks)), 2),
        "python_ast_blocks_total": py_blocks_total,
        "python_ast_valid_pct": round(100.0 * py_blocks_valid / max(1, py_blocks_total), 2),
        "mid_function_severed_pct": round(100.0 * severed_count / max(1, py_blocks_total), 2),
    }

    if queries:
        by_doc: Dict[str, List[str]] = {}
        for c in chunks:
            by_doc.setdefault(c["doc_id"], []).append(re.sub(r"\s+", " ", strip_context_header(c["text"])).strip())

        intact_hits = 0
        eligible = 0
        for q in queries:
            ev = q.get("gold_evidence", "").strip()
            if not ev:
                continue
            eligible += 1
            norm_ev = re.sub(r"\s+", " ", ev).strip()
            found_intact = False
            for did in q.get("expected_doc_ids", []):
                for chunk_norm in by_doc.get(did, []):
                    if norm_ev in chunk_norm:
                        found_intact = True
                        break
                if found_intact:
                    break
            if found_intact:
                intact_hits += 1

        if eligible > 0:
            ci_lo, ci_hi = wilson_ci(intact_hits, eligible)
            res["gold_evidence_intact_pct"] = round(100.0 * intact_hits / eligible, 2)
            res["gold_evidence_intact_ci95"] = [ci_lo, ci_hi]
            res["gold_evidence_eligible"] = eligible

    return res


def resolve_paths(corpus_dir: Optional[str], queries_path: Optional[str], out_dir: Optional[str]) -> Tuple[List[Path], Optional[Path], Path]:
    if corpus_dir:
        cdir = Path(corpus_dir)
        md_files = sorted(cdir.glob("*.md"))
    elif Path("/kaggle/input").exists():
        md_files = sorted(
            Path(root) / fn
            for root, _, files in os.walk("/kaggle/input", followlinks=True)
            for fn in files
            if fn.endswith(".md")
        )
    else:
        cdir = BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_cleaned_100"
        md_files = sorted(cdir.glob("*.md"))

    q_path: Optional[Path] = Path(queries_path) if queries_path else None
    if q_path is None:
        if Path("/kaggle/input").exists():
            cand = list(Path("/kaggle/input").rglob("eval_queries_100_nckh.json")) or list(Path("/kaggle/input").rglob("eval_queries_100_hard.json"))
            q_path = cand[0] if cand else None
        else:
            cand_local = BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_eval_100" / "eval_queries_100_nckh.json"
            q_path = cand_local if cand_local.exists() else None

    if out_dir:
        odir = Path(out_dir)
    elif Path("/kaggle/working").exists():
        odir = Path("/kaggle/working/eval_stages")
    else:
        odir = BASE_DIR / "data" / "kaggle_chunking_eval" / "eval_stages_out"

    return md_files, q_path, odir


def main():
    parser = argparse.ArgumentParser(description="Stage 1: 5-Way Controlled Chunking Ablation & Audit")
    parser.add_argument("--corpus-dir", default=None)
    parser.add_argument("--queries-path", default=None)
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()

    md_files, q_path, out_dir = resolve_paths(args.corpus_dir, args.queries_path, args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    assert len(md_files) > 0, "No .md files found for Stage 1 chunking audit!"

    queries = json.loads(q_path.read_text(encoding="utf-8")) if q_path and q_path.exists() else None
    print(f"Stage 1: Loaded {len(md_files)} MD files | Production chunker parity={PROD_CHUNKER is not None} | Queries={len(queries) if queries else 0}")

    strategies: Dict[str, Callable[[str, str], List[Dict[str, Any]]]] = {
        "1_Fixed_640": chunk_fixed_640,
        "2_Recursive_MD_640": chunk_recursive_md_640,
        "3_Recursive_MD_Contextual_640": chunk_recursive_md_contextual_640,
        "4_AST_Only_640": chunk_ast_only_640,
        "5_AST_Contextual_640": chunk_ast_contextual_640,
    }

    audit: Dict[str, Any] = {}
    for name, fn in strategies.items():
        chunks = [c for f in md_files for c in fn(f.read_text(encoding="utf-8", errors="ignore"), f.stem)]
        (out_dir / f"chunks_{name}.json").write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")
        audit[name] = audit_strategy(chunks, queries)

    (out_dir / "stage1_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Stage 1 DONE:", json.dumps(audit, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
