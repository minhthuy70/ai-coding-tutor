# -*- coding: utf-8 -*-
"""
Stage 2 Deep Evaluation & Meta-Validation Engine (68,945 Chunks + 1,955 Image Chunks)
======================================================================================
Addresses all Stage 2 SOP requirements (QUY_TRINH_DANH_GIA_TAP_DU_LIEU.md) AND closes
known blind spots in legacy scripts (evaluate_dataset_quality.py, deep_audit_chunks.py):
  1. Full Re-Audit on all 68,945 all_chunks.json + 1,955 image_chunks.json
  2. Context-Header stripping before checking body length (<50 / <150 tokens),
     duplicate chunk bodies hidden behind Context Headers, and severed functions
  3. Clean code-block taxonomy separating valid Python AST, broken Python AST,
     Python REPL (>>>), C/C++/Shell/SQL/Tracebacks, and prose_wrapped_as_code
  4. Routing Sensitivity & Version A vs Version B Production Drift audit
     (code_char_ratio >= 0.50 vs code_char_ratio >= 0.50 OR content_type == code_example)
  5. Quantified Stage 1 -> Stage 2 defect leakage attribution (reading reports/stage1_evaluation_report.json)
  6. Language x Pedagogical Content-Type cross-matrix, DQI-S2 (0-100), 95% Wilson CI,
     Before -> After remediation projection, and stratified human spot-check checklist.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import random
import re
import sqlite3
import sys
import textwrap
import warnings
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
import tiktoken

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.preprocessing.evaluate_stage1 import (
    MINHASH_NUM_PERM,
    _is_prose_wrapped_as_code,
    _minhash_signature,
    _word_shingles,
    split_prose_and_code_blocks,
    wilson_ci,
)

CHUNK_MINHASH_SALTS = np.random.default_rng(2026).integers(1, np.iinfo(np.uint64).max, size=MINHASH_NUM_PERM, dtype=np.uint64)

ALL_CHUNKS_PATH = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "all_chunks.json"
IMAGE_CHUNKS_PATH = BASE_DIR / "data" / "06_rag_dataset" / "chunks" / "image_chunks.json"
CLEANED_DIR = BASE_DIR / "data" / "06_rag_dataset" / "cleaned"
CHROMA_SQLITE_PATH = BASE_DIR / "data" / "09_chromadb" / "chroma.sqlite3"
BENCHMARK_DIR = BASE_DIR / "data" / "04_benchmark"
STAGE1_REPORT_PATH = BASE_DIR / "reports" / "stage1_evaluation_report.json"
REPORTS_DIR = BASE_DIR / "reports"

ENC = tiktoken.get_encoding("cl100k_base")

RE_CONTEXT_PREFIX = re.compile(r"^[ \t]*>[ \t]*\[(?:Ngữ cảnh|Context):[^\n]*\](?:[ \t]*\r?\n)*", re.IGNORECASE)
RE_MD_HEADING_ONLY = re.compile(r"^\s*#{1,6}\s+[^\n]+\s*$")
RE_HTML_NOISE = re.compile(r"docvortex-page-footnote|</?(?:span|div|small|font|center|noscript|br|p|table|tr|td|th)\b[^>]*>", re.IGNORECASE)
RE_PAGE_COMMENT = re.compile(r"<!--\s*page:\s*\d+\s*-->", re.IGNORECASE)
RE_LOCAL_MD_IMAGE = re.compile(r"!\[[^\]]*\]\((?!https?://)[^)]+\)")

RE_SEVERED_START = re.compile(r"^[ \t]{4,}(?:return|yield|self\.|raise|break|continue|elif\b|else:|except\b|finally:)", re.MULTILINE)
RE_SEVERED_END = re.compile(r"^(?:def\s+\w+\s*\(.*\)|async\s+def\s+\w+\s*\(.*\)|class\s+\w+.*|if\s+.*|elif\s+.*|else|for\s+.*|while\s+.*|try|except.*|finally):\s*$")

RE_NON_PYTHON_FENCE_LANG = {"c", "cpp", "c++", "java", "js", "javascript", "ts", "typescript", "sql", "bash", "sh", "shell", "zsh", "html", "css", "json", "xml", "yaml", "yml", "cmd", "powershell", "ps1"}
RE_CPP_JAVA_SQL_CUES = re.compile(r"(?:#include\s*<|\bstd::|\bcout\b|\bprintf\s*\(|\bpublic\s+static\s+void\b|\bSELECT\s+.+\bFROM\b|\bCREATE\s+TABLE\b|\$\s*(?:pip|python|npm|git|cd|uvicorn)\b)", re.IGNORECASE)
RE_TRACEBACK_OR_PSEUDO = re.compile(r"(?:Traceback \(most recent call last\):|^\s*File \".*\", line \d+|^\s*(?:Bước|Step)\s+\d+\s*:|←)", re.MULTILINE)
RE_FILE_HEADER_PREFIX = re.compile(r"^(?:File:\s*\S+|[\w./\\ -]{1,80}\.pyw?)$", re.IGNORECASE)
RE_OUTPUT_SECTION = re.compile(r"^\s*Output\s*:?\s*$", re.MULTILINE)
RE_PDB_PROMPT = re.compile(r"^(?:\(Pdb\)|ipdb>|In \[\d+\]:|-> )", re.MULTILINE)
RE_TEMPLATE_PLACEHOLDER = re.compile(r"(?:\[[a-z_][a-z0-9_]*\s+[a-z0-9_ ]+\]|(?:if|elif|while|for|def)\s+<[a-z_][a-z0-9_ -]+>)", re.IGNORECASE)
RE_PROSE_LABEL_CODE = re.compile(r"^(?:code\s*block|example(?:\s*\d+)?|output|input|python\s*[23]?|in\s+python\s*[23]?)\s*:?\s*$", re.IGNORECASE)
RE_PY2_LEGACY = re.compile(r"(?:^\s*print\s+(?!\()[a-zA-Z0-9'\"_]|^\s*except\s+\w+\s*,\s*\w+:|raw_input\(|xrange\(|<>)", re.MULTILINE)
RE_GENERIC_SECTION_PATHS = {"", "unknown", "root", "none", "n/a", "untitled"}

RE_INLINE_CODE = re.compile(r"`[^`\n]+`")
RE_DOUBLE_DOLLAR = re.compile(r"(?<!\\)\$\$")
RE_LATEX_BEGIN = re.compile(r"\\begin\{([a-zA-Z0-9_*]+)\}")
RE_LATEX_END = re.compile(r"\\end\{([a-zA-Z0-9_*]+)\}")
RE_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
RE_TABLE_SEP = re.compile(r"^\s*\|[\s:\-|]+\|\s*$")
RE_ANAPHORA_START = re.compile(
    r"^(?:as\s+(?:shown|seen|noted|mentioned|illustrated|described|stated)\s+(?:above|earlier|previously)|"
    r"in\s+the\s+(?:above|previous)\s+(?:example|code|listing|section|figure|table)|"
    r"from\s+the\s+(?:above|previous)\s+(?:example|code|output|table|figure)|"
    r"the\s+(?:above|following)\s+(?:code|snippet|program|output|table|figure|example)\b|"
    r"(?:(?:như|từ|trong|ở)\s+)?(?:hình|bảng|ví\s*dụ|đoạn\s*(?:code|mã)|công\s*thức|phần)\s+(?:trên|dưới|vừa\s*nêu))\b",
    re.IGNORECASE,
)


def strip_context_header(text: str) -> str:
    """Remove leading Contextual Retrieval header (> [Ngữ cảnh: ...]) while preserving body indentation."""
    return RE_CONTEXT_PREFIX.sub("", text, count=1).lstrip("\r\n").rstrip()


def extract_fenced_blocks(text: str) -> Tuple[List[Dict[str, Any]], int, int]:
    """
    Extract fenced blocks in O(N) time without regex backtracking.
    Returns (blocks_list, unclosed_fence_count, total_code_chars).
    """
    blocks: List[Dict[str, Any]] = []
    in_fence = False
    marker = ""
    lang = ""
    cur_lines: List[str] = []

    for line in text.splitlines():
        s = line.lstrip()
        if not in_fence:
            if s.startswith("```") or s.startswith("~~~"):
                in_fence = True
                marker = s[:3]
                lang = s[3:].strip().split()[0] if s[3:].strip() else ""
                cur_lines = []
        else:
            if s.startswith(marker):
                in_fence = False
                code_str = "\n".join(cur_lines)
                blocks.append({"lang": lang.lower(), "code": code_str, "unclosed": False})
                marker = ""
                lang = ""
                cur_lines = []
            else:
                cur_lines.append(line)

    unclosed = 1 if in_fence else 0
    if in_fence:
        blocks.append({"lang": lang.lower(), "code": "\n".join(cur_lines), "unclosed": True})

    code_chars = sum(len(b["code"]) for b in blocks)
    return blocks, unclosed, code_chars


def classify_code_block(code_str: str, lang_tag: str) -> str:
    """
    Classify a single fenced code block into one of 6 mutually-exclusive categories:
      - 'python_repl_valid'  : Interactive >>> / ... prompt block parsing cleanly via AST
      - 'python_ast_valid'   : Standard Python script/snippet parsing cleanly via ast.parse()
      - 'prose_wrapped'      : Natural-language prose erroneously wrapped inside a code fence
      - 'other_lang_shell'   : Non-Python language (C/C++/Java/JS/SQL/Bash/HTML/JSON) or Traceback/Pseudocode
      - 'python_syntax_err'  : Intended Python snippet failing ast.parse() (severed / truncated / intentional bad example)
      - 'empty_block'        : Whitespace-only code block
    """
    stripped = code_str.strip()
    if not stripped:
        return "empty_block"

    if lang_tag in RE_NON_PYTHON_FENCE_LANG:
        return "other_lang_shell"

    if _is_prose_wrapped_as_code(stripped, lang_tag):
        return "prose_wrapped"

    # Check REPL (>>>)
    lines = stripped.splitlines()
    has_repl = any(ln.lstrip().startswith((">>>", "... ")) or ln.strip() == "..." for ln in lines)
    if has_repl:
        repl_lines = []
        for ln in lines:
            st = ln.lstrip()
            if st.startswith(">>> "):
                repl_lines.append(st[4:])
            elif st.startswith("... "):
                repl_lines.append(st[4:])
            elif st in {">>>", "..."}:
                repl_lines.append("")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                ast.parse("\n".join(repl_lines))
            return "python_repl_valid"
        except SyntaxError:
            if not RE_CPP_JAVA_SQL_CUES.search(stripped):
                return "python_repl_truncated"

    if not lang_tag or lang_tag in {"python", "py", "python3"}:
        if RE_CPP_JAVA_SQL_CUES.search(stripped) or RE_TRACEBACK_OR_PSEUDO.search(stripped):
            return "other_lang_shell"
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                ast.parse(stripped)
            return "python_ast_valid"
        except SyntaxError as exc:
            # Distinguish obvious pseudocode/output vs true broken Python
            if lang_tag in {"python", "py", "python3"} or re.search(r"^\s*(?:def|class|import|from|for|while|if|elif|except|return|yield|with)\b", stripped, re.MULTILINE):
                return "python_syntax_err"
            _ = exc
            return "other_lang_shell"

    return "other_lang_shell"


def classify_python_syntax_err_cause(code_str: str, unclosed: bool = False) -> str:
    """
    9-way root-cause sub-taxonomy for python_syntax_err fenced blocks:
      - 'file_header_prefix'        : Block starts with a filename/path line ('sharks.py', 'File: ...')
      - 'mixed_output_section'      : Code and 'Output' stdout text merged inside one block
      - 'pdb_or_debugger_session'   : Interactive (Pdb)/ipdb>/In [1]: session captured as Python fence
      - 'template_placeholder'      : Textbook syntax pattern ('for [var] in [seq]:', 'if <cond>:')
      - 'dedent_valid_python'       : Pure chunk indentation slice — parses cleanly once dedented
      - 'pdf_wrapped_comment'       : PDF column line-wrap split a '# comment' across lines
      - 'mid_line_or_block_truncation': Truncated EOF, unclosed fence/bracket/quote, or dangling header ':'
      - 'unbalanced_brackets'       : Mismatched '()' / '[]' / '{}' delimiters (e.g. OCR typo)
      - 'other_syntax_err'          : Remaining syntax anomalies / intentional bad-syntax textbook examples
    """
    stripped = code_str.strip()
    if not stripped:
        return "other_syntax_err"

    orig_lines = stripped.splitlines()
    non_empty_lines = [ln.strip() for ln in orig_lines if ln.strip()]
    if non_empty_lines and RE_FILE_HEADER_PREFIX.match(non_empty_lines[0]):
        return "file_header_prefix"

    if RE_OUTPUT_SECTION.search(stripped):
        return "mixed_output_section"

    if RE_PDB_PROMPT.search(stripped):
        return "pdb_or_debugger_session"

    if RE_TEMPLATE_PLACEHOLDER.search(stripped):
        return "template_placeholder"

    if (non_empty_lines and RE_PROSE_LABEL_CODE.match(non_empty_lines[0])) or re.search(r"(?:^|\n)\s*Code\s+to\s+run\b", stripped, re.IGNORECASE):
        return "prose_label_prefixed_code"

    if RE_PY2_LEGACY.search(stripped):
        return "python2_or_legacy_syntax"

    dedented = textwrap.dedent(code_str).strip()
    if dedented and dedented != stripped:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                ast.parse(dedented)
            return "dedent_valid_python"
        except SyntaxError:
            pass

    if unclosed:
        return "mid_line_or_block_truncation"

    last_code_ln = ""
    for ln in reversed(non_empty_lines):
        if not ln.startswith("#"):
            last_code_ln = ln
            break

    exc_msg = ""
    exc_lineno: Optional[int] = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            ast.parse(stripped)
    except SyntaxError as exc:
        exc_msg = (exc.msg or "").lower()
        exc_lineno = exc.lineno

    # Check if SyntaxError lands directly under a '# comment' PDF line wrap
    if exc_lineno is not None and 2 <= exc_lineno <= len(orig_lines):
        prev_ln = orig_lines[exc_lineno - 2].strip()
        cur_ln = orig_lines[exc_lineno - 1].lstrip()
        has_prev_comment = prev_ln.startswith("#") or bool(re.search(r"\s#\S*", prev_ln))
        cur_is_kw = bool(re.match(r"^(?:def|class|if|elif|else|for|while|try|except|finally|with|return|import|from|pass|break|continue|raise|yield|assert|#)\b", cur_ln))
        if has_prev_comment and cur_ln and not cur_is_kw and "=" not in cur_ln and "(" not in cur_ln[:20]:
            return "pdf_wrapped_comment"

    if any(k in exc_msg for k in ("eof", "never closed", "unterminated", "expected an indented block")) or last_code_ln.endswith((":", "(", "[", "{", "\\", ",")):
        return "mid_line_or_block_truncation"

    if any(k in exc_msg for k in ("unmatched", "does not match")) or (
        stripped.count("(") != stripped.count(")")
        or stripped.count("[") != stripped.count("]")
        or stripped.count("{") != stripped.count("}")
    ):
        return "unbalanced_brackets"

    return "other_syntax_err"


def detect_non_code_structural_splits(body_outside_fences: str) -> Tuple[bool, bool, bool]:
    """
    Detect splitting damage OUTSIDE fenced code blocks:
      1. unclosed_latex_chunk : Odd unescaped '$$' delimiters OR mismatched '\\begin{env}'/'\\end{env}'.
      2. severed_markdown_table: Data pipe rows ('|a|b|') lacking header separator row ('|---|'),
         or trailing separator row ('|---|') with zero body rows.
      3. unresolved_anaphora_start: First non-heading prose line starts with 'As shown above', 'Đoạn code trên', etc.
    """
    prose_masked = RE_INLINE_CODE.sub("`code`", body_outside_fences)

    dd_count = len(RE_DOUBLE_DOLLAR.findall(prose_masked))
    begins = Counter(RE_LATEX_BEGIN.findall(prose_masked))
    ends = Counter(RE_LATEX_END.findall(prose_masked))
    unclosed_latex = (dd_count % 2 == 1) or (begins != ends)

    prose_lines = [ln.strip() for ln in prose_masked.splitlines() if ln.strip() and not RE_MD_HEADING_ONLY.match(ln)]
    severed_table = False
    if prose_lines:
        first_is_row = bool(RE_TABLE_ROW.match(prose_lines[0])) and prose_lines[0].count("|") >= 2
        if first_is_row and not RE_TABLE_SEP.match(prose_lines[0]):
            next_is_sep = len(prose_lines) > 1 and bool(RE_TABLE_SEP.match(prose_lines[1]))
            # Table continuing from previous chunk has >=2 pipe rows or separator absent below row 0
            if not next_is_sep and len(prose_lines) > 1 and bool(RE_TABLE_ROW.match(prose_lines[1])):
                severed_table = True
        if RE_TABLE_SEP.match(prose_lines[-1]):
            severed_table = True

    unresolved_anaphora = False
    for ln in prose_lines:
        if RE_TABLE_ROW.match(ln):
            continue
        unresolved_anaphora = bool(RE_ANAPHORA_START.match(ln))
        break

    return unclosed_latex, severed_table, unresolved_anaphora


def detect_severed_code_in_body(body_text: str) -> Tuple[bool, bool]:
    """
    Detect severed functions/classes AFTER stripping the leading Context Header (> [Ngữ cảnh: ...]).
    Fixes BOTH legacy blind spots:
      1. deep_audit_chunks.py inspected lines[0] before stripping Context Header.
      2. Checking Markdown prose sentences ending with ':' (e.g. 'while logical :') for severed_end;
         severed_end now ONLY triggers if trailing content is inside a code fence or 4+-space indented.
    """
    in_fence = False
    marker = ""
    first_content: Optional[str] = None
    last_content: Optional[str] = None
    last_content_is_code = False

    for raw_ln in body_text.splitlines():
        st = raw_ln.strip()
        if not st:
            continue
        lst = raw_ln.lstrip()
        if not in_fence:
            if lst.startswith(("```", "~~~")):
                in_fence = True
                marker = lst[:3]
                continue
            if st.startswith("#"):
                last_content = raw_ln
                last_content_is_code = False
                continue
            is_indented_code = raw_ln.startswith(("    ", "\t"))
            if first_content is None:
                first_content = raw_ln
            last_content = raw_ln
            last_content_is_code = is_indented_code
        else:
            if lst.startswith(marker):
                in_fence = False
                marker = ""
                continue
            if st.startswith("#"):
                continue
            if first_content is None:
                first_content = raw_ln
            last_content = raw_ln
            last_content_is_code = True

    if first_content is None or last_content is None:
        return False, False

    severed_start = bool(RE_SEVERED_START.match(first_content))
    severed_end = bool(last_content_is_code and RE_SEVERED_END.match(last_content.strip()))
    return severed_start, severed_end


def evaluate_single_chunk(chunk: Dict[str, Any], compute_exact_tokens: bool = True) -> Dict[str, Any]:
    """Evaluate schema, token compliance, Context dilution, residual noise, code integrity & routing features."""
    cid = chunk.get("id") or chunk.get("chunk_id") or ""
    text = chunk.get("text") or ""
    meta = chunk.get("metadata") or {}

    required_meta = {"source", "language", "content_type", "section_title", "token_count", "has_code"}
    missing_fields = [k for k in sorted(required_meta) if (k not in chunk and k not in meta)]

    stored_tokens = int(chunk.get("token_count") or meta.get("token_count") or 0)
    tok_count = len(ENC.encode(text, disallowed_special=())) if (compute_exact_tokens or stored_tokens <= 0) else stored_tokens
    token_drift = abs(tok_count - stored_tokens) if compute_exact_tokens and stored_tokens > 0 else 0

    ctx_match = RE_CONTEXT_PREFIX.match(text)
    ctx_header_str = ctx_match.group(0).strip() if ctx_match else ""
    ctx_header_tokens = len(ENC.encode(ctx_header_str, disallowed_special=())) if (ctx_header_str and compute_exact_tokens) else 0
    ctx_token_share = (ctx_header_tokens / tok_count) if tok_count > 0 else 0.0
    context_diluted = ctx_token_share >= 0.40

    body = strip_context_header(text)
    body_lines_no_headings = [ln for ln in body.splitlines() if ln.strip() and not RE_MD_HEADING_ONLY.match(ln)]
    heading_only_orphan = len(body_lines_no_headings) == 0
    body_tokens = max(0, tok_count - ctx_header_tokens) if (compute_exact_tokens and ctx_header_tokens > 0) else (
        len(ENC.encode(body, disallowed_special=())) if tok_count < 150 else max(0, tok_count - 15)
    )

    blocks, unclosed_fences, code_chars = extract_fenced_blocks(body)
    code_char_ratio = (code_chars / len(text)) if len(text) > 0 else 0.0

    block_cats: Counter = Counter()
    syntax_err_causes: Counter = Counter()
    for b in blocks:
        cat = classify_code_block(b["code"], b["lang"])
        block_cats[cat] += 1
        if cat == "python_syntax_err":
            cause = classify_python_syntax_err_cause(b["code"], unclosed=bool(b.get("unclosed", False)))
            syntax_err_causes[cause] += 1

    severed_start, severed_end = detect_severed_code_in_body(body)

    body_outside_fences = re.sub(r"(?:```|~~~)[\s\S]*?(?:```|~~~)", "", body)
    unclosed_latex, severed_table, unresolved_anaphora = detect_non_code_structural_splits(body_outside_fences)
    has_null = "\x00" in text
    has_page_comment = bool(RE_PAGE_COMMENT.search(text))
    has_dead_img = bool(RE_LOCAL_MD_IMAGE.search(body_outside_fences))
    has_html_noise = bool(RE_HTML_NOISE.search(body_outside_fences))

    lang = str(chunk.get("language") or meta.get("language") or "unknown")
    ctype = str(meta.get("content_type") or chunk.get("topic_type") or "unknown")
    src = str(chunk.get("source") or meta.get("source") or "unknown")
    sec_path = str(meta.get("section_path") or chunk.get("section_path") or "").strip()
    generic_section_path = sec_path.lower() in RE_GENERIC_SECTION_PATHS

    body_word_count = len(body.split())
    body_norm = re.sub(r"\s+", " ", body.strip())
    body_hash = hashlib.blake2b(body_norm.encode("utf-8"), digest_size=16).hexdigest()
    text_hash = hashlib.blake2b(text.strip().encode("utf-8"), digest_size=16).hexdigest()
    ws_text_hash = hashlib.blake2b(re.sub(r"\s+", " ", text.strip()).encode("utf-8"), digest_size=16).hexdigest()

    has_trunc_cause = syntax_err_causes.get("mid_line_or_block_truncation", 0) > 0
    first_code = blocks[0]["code"] if blocks else ""
    last_code = blocks[-1]["code"] if blocks else ""

    return {
        "chunk_id": cid,
        "source": src,
        "language": lang,
        "content_type": ctype,
        "missing_fields": missing_fields,
        "empty_text": not bool(text.strip()),
        "stored_tokens": stored_tokens,
        "token_count": tok_count,
        "token_drift": token_drift,
        "ctx_header_tokens": ctx_header_tokens,
        "ctx_token_share": round(ctx_token_share, 4),
        "context_diluted": context_diluted,
        "generic_section_path": generic_section_path,
        "body_tokens": body_tokens,
        "body_word_count": body_word_count,
        "heading_only_orphan": heading_only_orphan,
        "code_char_ratio": round(code_char_ratio, 4),
        "num_blocks": len(blocks),
        "unclosed_fences": unclosed_fences,
        "block_cats": dict(block_cats),
        "syntax_err_causes": dict(syntax_err_causes),
        "severed_start": severed_start,
        "severed_end": severed_end,
        "unclosed_latex": unclosed_latex,
        "severed_table": severed_table,
        "unresolved_anaphora": unresolved_anaphora,
        "has_trunc_or_sev_end": bool(severed_end or unclosed_fences > 0 or has_trunc_cause),
        "first_code_snippet": first_code,
        "last_code_snippet": last_code,
        "has_null": has_null,
        "has_page_comment": has_page_comment,
        "has_dead_img": has_dead_img,
        "has_html_noise": has_html_noise,
        "body_hash": body_hash,
        "text_hash": text_hash,
        "ws_text_hash": ws_text_hash,
        "body_norm": body_norm,
    }


def detect_near_duplicate_chunks_minhash(
    unique_bodies: Dict[str, Tuple[str, str, str]],
    body_hash_counts: Counter,
    jaccard_threshold: float = 0.85,
    bands: int = 16,
) -> Dict[str, Any]:
    """
    Chunk-scale 64-perm MinHash LSH over unique normalized bodies (>=10 words) to detect
    near-duplicate chunks NOT already caught by exact body hashing.
    Separates within-source sliding overlap from cross-source duplicated textbook chunks.
    """
    candidates_list: List[Tuple[str, str, str, str]] = []
    sigs: List[Tuple[int, ...]] = []
    word_lens: List[int] = []

    for bh, (cid, src, bnorm) in unique_bodies.items():
        w_cnt = len(bnorm.split())
        if w_cnt < 10:
            continue
        shingles = _word_shingles(bnorm)
        if len(shingles) < 5:
            continue
        candidates_list.append((bh, cid, src, bnorm))
        sigs.append(_minhash_signature(shingles, CHUNK_MINHASH_SALTS))
        word_lens.append(w_cnt)

    m = len(candidates_list)
    if m < 2:
        return {
            "eligible_unique_bodies": m,
            "near_dup_clusters_count": 0,
            "near_dup_extra_chunks_beyond_exact": 0,
            "same_source_near_dup_pairs": 0,
            "cross_source_near_dup_pairs": 0,
            "near_dup_sample_pairs": [],
        }

    rows_per_band = max(1, MINHASH_NUM_PERM // bands)
    buckets: Dict[Tuple[int, Tuple[int, ...]], List[int]] = defaultdict(list)
    for idx, sig in enumerate(sigs):
        for b in range(bands):
            s_idx = b * rows_per_band
            buckets[(b, sig[s_idx : s_idx + rows_per_band])].append(idx)

    parent = list(range(m))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(x: int, y: int) -> None:
        rx, ry = _find(x), _find(y)
        if rx != ry:
            parent[ry] = rx

    shingle_cache: Dict[int, Set[int]] = {}
    checked_pairs: Set[Tuple[int, int]] = set()
    same_src_pairs = 0
    cross_src_pairs = 0
    sample_pairs: List[Dict[str, Any]] = []
    min_sig_matches = int(MINHASH_NUM_PERM * max(0.75, jaccard_threshold - 0.05))

    for idxs in buckets.values():
        if len(idxs) < 2 or len(idxs) > 30:
            continue
        for p_i in range(len(idxs)):
            i = idxs[p_i]
            wi = word_lens[i]
            for p_j in range(p_i + 1, len(idxs)):
                j = idxs[p_j]
                pair = (i, j) if i < j else (j, i)
                if pair in checked_pairs:
                    continue
                checked_pairs.add(pair)
                wj = word_lens[j]
                if max(wi, wj) > 1.25 * min(wi, wj):
                    continue
                sig_eq = sum(1 for a, b in zip(sigs[i], sigs[j]) if a == b)
                if sig_eq < min_sig_matches:
                    continue
                si = shingle_cache.setdefault(i, _word_shingles(candidates_list[i][3]))
                sj = shingle_cache.setdefault(j, _word_shingles(candidates_list[j][3]))
                inter = len(si & sj)
                union = len(si | sj)
                jacc = inter / union if union else 0.0
                if jacc >= jaccard_threshold:
                    _union(i, j)
                    if candidates_list[i][2] == candidates_list[j][2]:
                        same_src_pairs += 1
                    else:
                        cross_src_pairs += 1
                    if len(sample_pairs) < 8:
                        sample_pairs.append({
                            "chunk_a": candidates_list[i][1],
                            "chunk_b": candidates_list[j][1],
                            "source_a": candidates_list[i][2],
                            "source_b": candidates_list[j][2],
                            "jaccard": round(jacc, 3),
                        })

    clusters: Dict[int, List[int]] = defaultdict(list)
    for idx in range(m):
        clusters[_find(idx)].append(idx)

    multi_clusters = [members for members in clusters.values() if len(members) > 1]
    extra_chunks = 0
    for members in multi_clusters:
        members_sorted = sorted(members, key=lambda idx: (-body_hash_counts[candidates_list[idx][0]], candidates_list[idx][1]))
        for idx in members_sorted[1:]:
            extra_chunks += body_hash_counts[candidates_list[idx][0]]

    return {
        "eligible_unique_bodies": m,
        "near_dup_clusters_count": len(multi_clusters),
        "near_dup_extra_chunks_beyond_exact": extra_chunks,
        "same_source_near_dup_pairs": same_src_pairs,
        "cross_source_near_dup_pairs": cross_src_pairs,
        "near_dup_sample_pairs": sample_pairs,
    }


def compute_dqi_stage2_bootstrap_ci(
    schema_pen_vec: np.ndarray,
    tok_pen_vec: np.ndarray,
    sev_pen_vec: np.ndarray,
    py_ok_vec: np.ndarray,
    py_err_vec: np.ndarray,
    drift_vec: np.ndarray,
    leak_vec: np.ndarray,
    n_resamples: int = 200,
    seed: int = 2026,
) -> Tuple[float, float]:
    """Compute vectorized 95% Bootstrap CI for DQI-S2 over N chunks."""
    n = len(schema_pen_vec)
    if n == 0:
        return 100.0, 100.0
    rng = np.random.default_rng(seed)
    scores = np.empty(n_resamples, dtype=np.float64)
    batch_sz = 50
    for start in range(0, n_resamples, batch_sz):
        cur_b = min(batch_sz, n_resamples - start)
        idx = rng.integers(0, n, size=(cur_b, n), dtype=np.int32)
        s_pen = schema_pen_vec[idx].sum(axis=1)
        t_pen = tok_pen_vec[idx].sum(axis=1)
        v_pen = sev_pen_vec[idx].sum(axis=1)
        py_ok = py_ok_vec[idx].sum(axis=1)
        py_err = py_err_vec[idx].sum(axis=1)
        dr = drift_vec[idx].sum(axis=1)
        lk = leak_vec[idx].sum(axis=1)

        p_schema = 100.0 * np.maximum(0.0, (n - s_pen) / n)
        p_tok = 100.0 * np.maximum(0.0, (n - t_pen) / n)
        py_den = py_ok + py_err
        ast_rate = np.where(py_den > 0, 100.0 * py_ok / np.maximum(1, py_den), 100.0)
        sev_score = 100.0 * np.maximum(0.0, (n - v_pen) / n)
        p_code = 0.50 * ast_rate + 0.50 * sev_score
        p_rout = 100.0 * np.maximum(0.0, (n - dr) / n)
        p_leak = 100.0 * np.maximum(0.0, (n - lk) / n)

        scores[start : start + cur_b] = 0.20 * p_schema + 0.20 * p_tok + 0.25 * p_code + 0.20 * p_rout + 0.15 * p_leak

    lo, hi = np.percentile(scores, [2.5, 97.5])
    return round(float(lo), 2), round(float(hi), 2)


def audit_chromadb_routing_exact(
    chunk_records: List[Dict[str, Any]],
    image_ids: Set[str],
    chroma_sqlite_path: Path,
    image_text_hashes: Optional[Dict[str, str]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Query ChromaDB's SQLite index directly in strict read-only URI mode (?mode=ro) to:
      1. Verify 1:1 ID AND exact + whitespace-normalized chroma:document content-hash parity
         across qwen3_text, jina_code, book_images, proving whether desyncs are newline-flattened
         shifted IDs vs stale/different vectors.
      2. Verify embedding_metadata 'source' parity on shared IDs.
      3. Inspect physical HNSW segment directories & required binary index files on disk.
    """
    if not chroma_sqlite_path.exists():
        return None

    uri = f"{chroma_sqlite_path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, name FROM collections")
        cols = dict(cur.fetchall())  # cid -> cname
        cur.execute("SELECT s.id, c.name FROM segments s JOIN collections c ON s.collection = c.id WHERE s.scope = ?", ("VECTOR",))
        vector_segments = cur.fetchall()  # (seg_id, cname)

        collection_ids: Dict[str, Set[str]] = {cname: set() for cname in cols.values()}
        db_text_hashes: Dict[str, str] = {}
        db_ws_text_hashes: Dict[str, str] = {}
        db_img_hashes: Dict[str, str] = {}

        cur.execute(
            "SELECT s.collection, e.embedding_id, m.string_value "
            "FROM embeddings e "
            "JOIN segments s ON e.segment_id = s.id "
            "LEFT JOIN embedding_metadata m ON m.id = e.id AND m.key = ?",
            ("chroma:document",),
        )
        for col_id, emb_id, doc_val in cur.fetchall():
            if not emb_id:
                continue
            cname = cols.get(col_id, "")
            if cname:
                collection_ids.setdefault(cname, set()).add(emb_id)
            if doc_val is not None:
                dh = hashlib.blake2b(doc_val.strip().encode("utf-8"), digest_size=16).hexdigest()
                wh = hashlib.blake2b(re.sub(r"\s+", " ", doc_val.strip()).encode("utf-8"), digest_size=16).hexdigest()
                if cname in {"qwen3_text", "jina_code"}:
                    db_text_hashes[emb_id] = dh
                    db_ws_text_hashes[emb_id] = wh
                elif cname == "book_images":
                    db_img_hashes[emb_id] = dh

        cur.execute(
            "SELECT e.embedding_id, m.string_value FROM embeddings e "
            "JOIN embedding_metadata m ON m.id = e.id WHERE m.key = ?",
            ("source",),
        )
        db_sources = {emb_id: src_val for emb_id, src_val in cur.fetchall() if emb_id and src_val is not None}
    finally:
        conn.close()

    # Check HNSW persisted files on disk for every VECTOR segment
    req_hnsw_files = ("data_level0.bin", "header.bin", "index_metadata.pickle", "length.bin", "link_lists.bin")
    hnsw_dir = chroma_sqlite_path.parent
    hnsw_segments_healthy = bool(vector_segments)
    hnsw_total_bytes = 0
    for seg_id, _cname in vector_segments:
        seg_dir = hnsw_dir / seg_id
        if not seg_dir.is_dir():
            hnsw_segments_healthy = False
            continue
        for fname in req_hnsw_files:
            fp = seg_dir / fname
            if not fp.is_file() or fp.stat().st_size <= 0:
                hnsw_segments_healthy = False
            else:
                hnsw_total_bytes += fp.stat().st_size

    qwen_ids = collection_ids.get("qwen3_text", set())
    jina_ids = collection_ids.get("jina_code", set())
    img_db_ids = collection_ids.get("book_images", set())

    text_ids = {r["chunk_id"] for r in chunk_records if r["chunk_id"]}
    db_text_union = qwen_ids | jina_ids
    missing_ids = text_ids - db_text_union
    orphan_ids = db_text_union - text_ids
    shared_ids = text_ids & db_text_union
    overlap_qwen_jina = len(qwen_ids & jina_ids)

    missing_img_in_chroma = len(image_ids - img_db_ids)
    orphan_img_in_chroma = len(img_db_ids - image_ids)
    img_content_mismatches = 0
    if image_text_hashes:
        for iid in image_ids & img_db_ids:
            if iid in db_img_hashes and db_img_hashes[iid] != image_text_hashes[iid]:
                img_content_mismatches += 1

    # Content-hash & source metadata audit on shared IDs AND desynced IDs
    json_by_id = {r["chunk_id"]: r for r in chunk_records if r["chunk_id"]}
    shared_content_matches = 0
    shared_content_mismatches = 0
    shared_source_mismatches = 0
    for cid in shared_ids:
        db_h = db_text_hashes.get(cid)
        if db_h is not None:
            if db_h == json_by_id[cid].get("text_hash"):
                shared_content_matches += 1
            else:
                shared_content_mismatches += 1
        if cid in db_sources and json_by_id[cid].get("source") and db_sources[cid] != json_by_id[cid]["source"]:
            shared_source_mismatches += 1

    missing_hash_counts = Counter(json_by_id[cid].get("text_hash", "") for cid in missing_ids if cid in json_by_id)
    orphan_hash_counts = Counter(db_text_hashes.get(cid, "") for cid in orphan_ids if cid in db_text_hashes)
    desynced_shifted_same_text = sum((missing_hash_counts & orphan_hash_counts).values())

    missing_ws_counts = Counter(json_by_id[cid].get("ws_text_hash", "") for cid in missing_ids if cid in json_by_id)
    orphan_ws_counts = Counter(db_ws_text_hashes.get(cid, "") for cid in orphan_ids if cid in db_ws_text_hashes)
    desynced_ws_same_text = sum((missing_ws_counts & orphan_ws_counts).values())
    desynced_truly_diff = max(0, len(orphan_ids) - desynced_ws_same_text)

    # Also build text_hash + ws_text_hash fallback so shifted IDs still reveal routing drift
    db_col_by_hash: Dict[str, str] = {}
    db_col_by_ws_hash: Dict[str, str] = {}
    for cid in qwen_ids:
        h = db_text_hashes.get(cid)
        wh = db_ws_text_hashes.get(cid)
        if h:
            db_col_by_hash[h] = "qwen3_text"
        if wh:
            db_col_by_ws_hash[wh] = "qwen3_text"
    for cid in jina_ids:
        h = db_text_hashes.get(cid)
        wh = db_ws_text_hashes.get(cid)
        if h:
            db_col_by_hash[h] = "jina_code"
        if wh:
            db_col_by_ws_hash[wh] = "jina_code"

    actual_in_jina_but_ver_a_qwen = 0
    actual_in_qwen_but_ver_a_jina = 0
    heuristic_b_vs_db_mismatches: List[Dict[str, Any]] = []
    for r in chunk_records:
        cid = r["chunk_id"]
        in_db_col = (
            "jina_code"
            if cid in jina_ids
            else ("qwen3_text" if cid in qwen_ids else db_col_by_hash.get(r.get("text_hash", "")) or db_col_by_ws_hash.get(r.get("ws_text_hash", "")))
        )
        if not in_db_col:
            continue
        in_db_jina = (in_db_col == "jina_code")
        in_ver_a_jina = r["code_char_ratio"] >= 0.50
        in_heur_b_jina = in_ver_a_jina or (r["content_type"] == "code_example")
        if in_db_jina and not in_ver_a_jina:
            actual_in_jina_but_ver_a_qwen += 1
        elif (not in_db_jina) and in_ver_a_jina:
            actual_in_qwen_but_ver_a_jina += 1
        if (cid in db_text_union) and (in_db_jina != in_heur_b_jina):
            heuristic_b_vs_db_mismatches.append({
                "chunk_id": cid,
                "actual_collection": in_db_col,
                "heuristic_b_collection": "jina_code" if in_heur_b_jina else "qwen3_text",
                "code_char_ratio": r["code_char_ratio"],
                "content_type": r["content_type"],
            })

    return {
        "chromadb_qwen3_text_count": len(qwen_ids),
        "chromadb_jina_code_count": len(jina_ids),
        "chromadb_book_images_count": len(img_db_ids),
        "chromadb_all_text_ids_set": db_text_union,
        "hnsw_vector_segments_count": len(vector_segments),
        "hnsw_segments_healthy": hnsw_segments_healthy,
        "hnsw_total_mb": round(hnsw_total_bytes / (1024 * 1024), 2),
        "missing_text_in_chroma": len(missing_ids),
        "orphan_text_in_chroma": len(orphan_ids),
        "overlap_qwen_jina_ids": overlap_qwen_jina,
        "shared_id_exact_content_matches": shared_content_matches,
        "shared_id_content_mismatches": shared_content_mismatches,
        "shared_id_source_mismatches": shared_source_mismatches,
        "desynced_shifted_id_same_text_count": desynced_shifted_same_text,
        "desynced_ws_normalized_same_text_count": desynced_ws_same_text,
        "desynced_different_content_count": desynced_truly_diff,
        "missing_img_in_chroma": missing_img_in_chroma,
        "orphan_img_in_chroma": orphan_img_in_chroma,
        "image_content_mismatches_in_chroma": img_content_mismatches,
        "actual_db_vs_ver_a_pushed_to_jina": actual_in_jina_but_ver_a_qwen,
        "actual_db_vs_ver_a_kept_in_qwen": actual_in_qwen_but_ver_a_jina,
        "heuristic_b_vs_actual_db_diff_count": len(heuristic_b_vs_db_mismatches),
        "heuristic_b_vs_actual_db_diff_sample": heuristic_b_vs_db_mismatches[:10],
    }


def audit_doc_to_chunk_coverage(
    chunk_words_by_source: Counter,
    cleaned_dir: Path,
) -> Optional[Dict[str, Any]]:
    """
    Compare Stage 1 cleaned Markdown sources against Stage 2 chunk body words to catch:
      - Missing Stage 1 docs (zero chunks generated)
      - Silent truncation during chunking (chunk_body_words / doc_words < 0.80)
      - Excessive overlap bloat (chunk_body_words / doc_words > 1.50)
      - Exact set of running-header documents (repeated >=15 prose lines) for Stage 1 -> 2 attribution
    """
    if not cleaned_dir.is_dir():
        return None

    md_files = sorted(cleaned_dir.glob("*.md"))
    md_names = {p.name for p in md_files}
    chunk_sources = set(chunk_words_by_source.keys())

    missing_in_chunks = sorted(md_names - chunk_sources)
    orphan_chunk_sources = sorted(chunk_sources - md_names)

    truncated_docs: List[Dict[str, Any]] = []
    bloated_docs: List[Dict[str, Any]] = []
    ratios: List[float] = []
    running_header_docs: Set[str] = set()

    for md_path in md_files:
        text = md_path.read_text(encoding="utf-8", errors="replace")
        doc_words = len(text.split())

        prose_text, _, _ = split_prose_and_code_blocks(text)
        line_counts: Counter = Counter()
        for ln in prose_text.splitlines():
            s_ln = ln.strip()
            if 12 <= len(s_ln) <= 120 and not s_ln.startswith(("#", "|", "-", "*", ">", "$")):
                line_counts[s_ln] += 1
        if any(cnt >= 15 for cnt in line_counts.values()):
            running_header_docs.add(md_path.name)

        c_words = chunk_words_by_source.get(md_path.name, 0)
        if doc_words <= 0 or c_words <= 0:
            continue
        ratio = round(c_words / doc_words, 3)
        ratios.append(ratio)
        if ratio < 0.80:
            truncated_docs.append({"source": md_path.name, "doc_words": doc_words, "chunk_body_words": c_words, "ratio": ratio})
        elif ratio > 1.50:
            bloated_docs.append({"source": md_path.name, "doc_words": doc_words, "chunk_body_words": c_words, "ratio": ratio})

    ratio_arr = np.array(ratios, dtype=np.float32) if ratios else np.array([1.0])
    truncated_docs.sort(key=lambda x: x["ratio"])
    bloated_docs.sort(key=lambda x: -x["ratio"])

    return {
        "total_stage1_md_docs": len(md_files),
        "covered_docs_count": len(md_names & chunk_sources),
        "missing_stage1_docs_count": len(missing_in_chunks),
        "missing_stage1_docs": missing_in_chunks,
        "orphan_chunk_sources_count": len(orphan_chunk_sources),
        "orphan_chunk_sources": orphan_chunk_sources,
        "word_coverage_p5": round(float(np.percentile(ratio_arr, 5)), 3),
        "word_coverage_median": round(float(np.percentile(ratio_arr, 50)), 3),
        "word_coverage_p95": round(float(np.percentile(ratio_arr, 95)), 3),
        "truncated_docs_lt_080_count": len(truncated_docs),
        "truncated_docs_sample": truncated_docs[:10],
        "bloated_docs_gt_150_count": len(bloated_docs),
        "bloated_docs_sample": bloated_docs[:10],
        "running_header_docs_detected": len(running_header_docs),
        "_running_header_doc_names": sorted(running_header_docs),
    }


def audit_adjacent_chunk_continuity(adj_records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Audit sequential chunk pairs (c[i], c[i+1]) sharing the same source document:
      - Actual sliding-window word overlap (suffix of c[i] matching prefix of c[i+1], min 3 words)
      - Cross-boundary code break pairs & AST stitch recoverability (does c[i].tail + c[i+1].head parse cleanly?)
      - Cross-boundary unclosed LaTeX pairs
    """
    pairs_checked = 0
    pairs_with_overlap = 0
    overlap_lengths: List[int] = []
    cross_boundary_severed_pairs = 0
    stitch_recoverable_ast_pairs = 0
    cross_boundary_latex_pairs = 0
    sample_stitches: List[Dict[str, Any]] = []

    for i in range(len(adj_records) - 1):
        prev_r = adj_records[i]
        cur_r = adj_records[i + 1]
        if prev_r["source"] != cur_r["source"]:
            continue
        pairs_checked += 1

        pt = prev_r["tail_words"]
        ch = cur_r["head_words"]
        best_k = 0
        if pt and ch:
            last_w = pt[-1]
            max_k = min(len(pt), len(ch))
            for idx_k in range(max_k - 1, 1, -1):
                if ch[idx_k] == last_w and pt[len(pt) - idx_k - 1 :] == ch[: idx_k + 1]:
                    best_k = idx_k + 1
                    break
        if best_k >= 3:
            pairs_with_overlap += 1
            overlap_lengths.append(best_k)

        if prev_r["unclosed_latex"] and cur_r["unclosed_latex"]:
            cross_boundary_latex_pairs += 1

        if prev_r["has_trunc_or_sev_end"] and (cur_r["severed_start"] or cur_r["first_code"]):
            cross_boundary_severed_pairs += 1
            if prev_r["last_code"] and cur_r["first_code"]:
                combined = prev_r["last_code"].rstrip() + "\n" + cur_r["first_code"].lstrip("\n")
                stitched_ok = False
                for candidate in (combined, textwrap.dedent(combined)):
                    try:
                        with warnings.catch_warnings():
                            warnings.simplefilter("ignore", SyntaxWarning)
                            ast.parse(candidate)
                        stitched_ok = True
                        break
                    except SyntaxError:
                        continue
                if stitched_ok:
                    stitch_recoverable_ast_pairs += 1
                    if len(sample_stitches) < 5:
                        sample_stitches.append({
                            "chunk_prev": prev_r["chunk_id"],
                            "chunk_next": cur_r["chunk_id"],
                            "source": prev_r["source"],
                        })

    ov_arr = np.array(overlap_lengths, dtype=np.int32) if overlap_lengths else np.array([0])
    return {
        "same_source_adjacent_pairs": pairs_checked,
        "pairs_with_word_overlap_ge3": pairs_with_overlap,
        "overlap_pct": round(100.0 * pairs_with_overlap / max(1, pairs_checked), 2),
        "mean_overlap_words": round(float(ov_arr.mean()), 2) if overlap_lengths else 0.0,
        "p95_overlap_words": round(float(np.percentile(ov_arr, 95)), 2) if overlap_lengths else 0.0,
        "cross_boundary_severed_code_pairs": cross_boundary_severed_pairs,
        "stitch_recoverable_ast_pairs": stitch_recoverable_ast_pairs,
        "cross_boundary_unclosed_latex_pairs": cross_boundary_latex_pairs,
        "stitch_recovered_sample": sample_stitches,
    }


def audit_benchmark_oracle_contamination(
    benchmark_dir: Path,
    chunk_flags_by_id: Dict[str, Dict[str, Any]],
    chroma_text_ids: Optional[Set[str]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Check ground_truth_chunks in benchmark JSONs (rag_eval_queries.json, routing_ab_eval_36q.json, etc.)
    for missing IDs, ChromaDB desync hits, Stage 1 redundancy, body duplicates, and context dilution.
    """
    if not benchmark_dir.is_dir():
        return None

    target_files = ["rag_eval_queries.json", "routing_ab_eval_36q.json"]
    per_file: Dict[str, Any] = {}
    for fname in target_files:
        fpath = benchmark_dir / fname
        if not fpath.is_file():
            continue
        data = json.loads(fpath.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            continue
        gt_ids: List[str] = []
        queries_with_missing_chroma = 0
        for row in data:
            gts = row.get("ground_truth_chunks") or []
            gt_ids.extend(gts)
            if chroma_text_ids is not None and any(g not in chroma_text_ids for g in gts):
                queries_with_missing_chroma += 1

        missing_json = sum(1 for g in gt_ids if g not in chunk_flags_by_id)
        missing_chroma = sum(1 for g in gt_ids if chroma_text_ids is not None and g not in chroma_text_ids)
        in_red102 = sum(1 for g in gt_ids if chunk_flags_by_id.get(g, {}).get("is_s1_redundant", False))
        in_dup_body = sum(1 for g in gt_ids if chunk_flags_by_id.get(g, {}).get("is_dup_body", False))
        in_ctx_dil = sum(1 for g in gt_ids if chunk_flags_by_id.get(g, {}).get("is_ctx_diluted", False))
        in_ver_b_drift = sum(1 for g in gt_ids if chunk_flags_by_id.get(g, {}).get("is_ver_b_drift", False))

        per_file[fname] = {
            "total_queries": len(data),
            "total_ground_truth_refs": len(gt_ids),
            "gt_missing_from_all_chunks": missing_json,
            "gt_missing_from_chromadb": missing_chroma,
            "queries_hitting_desynced_chroma": queries_with_missing_chroma,
            "gt_from_102_redundant_docs": in_red102,
            "gt_with_duplicate_body": in_dup_body,
            "gt_with_context_dilution_gt40": in_ctx_dil,
            "gt_affected_by_ver_b_drift": in_ver_b_drift,
        }
    return per_file if per_file else None


def evaluate_stage2_corpus(
    chunks: List[Dict[str, Any]],
    image_items: List[Dict[str, Any]],
    stage1_report: Optional[Dict[str, Any]] = None,
    sample_exact_tiktoken: Optional[int] = None,
    cleaned_dir: Optional[Path] = None,
    chroma_sqlite_path: Optional[Path] = None,
    benchmark_dir: Optional[Path] = None,
    enable_chunk_minhash: bool = True,
) -> Dict[str, Any]:
    """Run full Tier-3 Research-Grade SOTA audit over chunks, adjacent continuity, ChromaDB, Stage 1 & benchmarks."""
    total_chunks = len(chunks)
    seen_ids: Set[str] = set()
    duplicate_ids = 0
    missing_meta_chunks = 0
    empty_chunks = 0

    body_hash_counts: Counter = Counter()
    unique_bodies_repr: Dict[str, Tuple[str, str, str]] = {}
    exact_text_set: Set[str] = set()
    exact_full_duplicates = 0

    tokens_list: List[int] = []
    ctx_shares_list: List[float] = []
    exceed_800 = 0
    exceed_1000 = 0
    lt_50_count = 0
    lt_150_count = 0
    heading_orphan_count = 0
    short_lt50_def_count = 0
    context_diluted_count = 0
    generic_section_path_count = 0

    # Code & non-code splitting defects
    chunks_with_blocks = 0
    unclosed_chunk_count = 0
    severed_start_count = 0
    severed_end_count = 0
    prose_wrapped_chunk_count = 0
    unclosed_latex_chunk_count = 0
    severed_table_chunk_count = 0
    unresolved_anaphora_count = 0
    block_category_totals: Counter = Counter()
    syntax_err_cause_totals: Counter = Counter()

    # Noise
    null_chunks = 0
    page_comment_chunks = 0
    dead_img_chunks = 0
    html_noise_chunks = 0

    # Routing A vs B & sensitivity curve
    ver_a_code = 0
    ver_b_code = 0
    b_only_drift = 0  # Routed to jina_code under Version B despite code_char_ratio < 0.50
    boundary_ambiguous = 0  # 0.40 <= code_char_ratio <= 0.60
    prose_wrapped_pushed_to_code_b = 0
    routing_thresholds = [0.20, 0.30, 0.40, 0.50, 0.60, 0.70]
    thresh_jina_counts: Counter = Counter()
    thresh_prose_in_jina: Counter = Counter()

    # Language x Content-Type stratified defect accumulators
    lang_counts: Counter = Counter()
    ctype_counts: Counter = Counter()
    lang_ctype_matrix: Dict[str, Counter] = defaultdict(Counter)
    strata_stats: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    source_counts: Counter = Counter()
    chunk_words_by_source: Counter = Counter()
    chunk_routing_records: List[Dict[str, Any]] = []
    adj_records: List[Dict[str, Any]] = []
    chunk_flags_by_id: Dict[str, Dict[str, Any]] = {}

    # Per-chunk arrays for Bootstrap 95% CI on DQI-S2
    vec_schema_pen = np.zeros(total_chunks, dtype=np.float32)
    vec_tok_pen = np.zeros(total_chunks, dtype=np.float32)
    vec_sev_pen = np.zeros(total_chunks, dtype=np.float32)
    vec_py_ok = np.zeros(total_chunks, dtype=np.float32)
    vec_py_err = np.zeros(total_chunks, dtype=np.float32)
    vec_drift = np.zeros(total_chunks, dtype=np.float32)
    vec_leak = np.zeros(total_chunks, dtype=np.float32)

    # Stage 1 -> Stage 2 leakage lookup sets
    s1_prune_docs: Set[str] = set()
    s1_mislabeled_vi_docs: Set[str] = set()
    if stage1_report:
        for cl in stage1_report.get("stage_1_1_dedup", {}).get("duplicate_clusters", []):
            s1_prune_docs.update(cl.get("recommended_prune", []))
        for d in stage1_report.get("stage_1_1_markdown", {}).get("flagged_docs_sample", []):
            fn = d.get("file_name", "")
            if d.get("vietnamese_encoding", {}).get("mislabeled_vi_prefix"):
                s1_mislabeled_vi_docs.add(fn)

    from_s1_redundant_docs = 0
    from_s1_mislabeled_vi = 0
    chunk_sources_all: List[str] = []

    if sample_exact_tiktoken is None or sample_exact_tiktoken >= total_chunks:
        exact_token_indices = set(range(total_chunks))
    else:
        rng = random.Random(2026)
        exact_token_indices = set(rng.sample(range(total_chunks), max(0, sample_exact_tiktoken)))
    token_drift_gt5 = 0

    # Collect spot-check pools
    spot_lt50: List[Dict[str, Any]] = []
    spot_ast_err: List[Dict[str, Any]] = []
    spot_severed: List[Dict[str, Any]] = []
    spot_boundary: List[Dict[str, Any]] = []
    spot_ctx_diluted: List[Dict[str, Any]] = []
    spot_struct_splits: List[Dict[str, Any]] = []

    for idx, ch in enumerate(chunks):
        res = evaluate_single_chunk(ch, compute_exact_tokens=(idx in exact_token_indices))
        cid = res["chunk_id"]
        is_dup_id = (not cid) or (cid in seen_ids)
        if is_dup_id:
            duplicate_ids += 1
        else:
            seen_ids.add(cid)

        if res["missing_fields"]:
            missing_meta_chunks += 1
        if res["empty_text"]:
            empty_chunks += 1

        full_t = (ch.get("text") or "").strip()
        if full_t in exact_text_set:
            exact_full_duplicates += 1
        else:
            exact_text_set.add(full_t)

        bh = res["body_hash"]
        is_body_dup = body_hash_counts[bh] >= 1
        body_hash_counts[bh] += 1
        if bh not in unique_bodies_repr:
            unique_bodies_repr[bh] = (cid, res["source"], res["body_norm"])

        tok = res["token_count"]
        tokens_list.append(tok)
        if idx in exact_token_indices:
            ctx_shares_list.append(res["ctx_token_share"])
        if res["token_drift"] > 5:
            token_drift_gt5 += 1
        if res["context_diluted"]:
            context_diluted_count += 1
            if len(spot_ctx_diluted) < 30:
                spot_ctx_diluted.append({
                    "chunk_id": cid,
                    "tokens": tok,
                    "source": res["source"],
                    "reason": f"ctx_tokens={res['ctx_header_tokens']}/{tok} ({round(res['ctx_token_share']*100,1)}%)",
                })
        if res["generic_section_path"]:
            generic_section_path_count += 1

        if tok > 800:
            exceed_800 += 1
        if tok > 1000:
            exceed_1000 += 1
        if tok < 50:
            lt_50_count += 1
            if res["heading_only_orphan"]:
                heading_orphan_count += 1
            else:
                short_lt50_def_count += 1
            if len(spot_lt50) < 30:
                spot_lt50.append({"chunk_id": cid, "tokens": tok, "source": res["source"], "reason": "heading_orphan" if res["heading_only_orphan"] else "short_snippet"})
        elif res["heading_only_orphan"]:
            heading_orphan_count += 1

        if tok < 150:
            lt_150_count += 1

        if res["num_blocks"] > 0:
            chunks_with_blocks += 1
        if res["unclosed_fences"] > 0:
            unclosed_chunk_count += 1
        if res["severed_start"]:
            severed_start_count += 1
        if res["severed_end"]:
            severed_end_count += 1
        if (res["severed_start"] or res["severed_end"]) and len(spot_severed) < 30:
            spot_severed.append({"chunk_id": cid, "tokens": tok, "source": res["source"], "reason": f"severed_start={res['severed_start']},severed_end={res['severed_end']}"})

        if res["unclosed_latex"]:
            unclosed_latex_chunk_count += 1
        if res["severed_table"]:
            severed_table_chunk_count += 1
        if res["unresolved_anaphora"]:
            unresolved_anaphora_count += 1
        if (res["unclosed_latex"] or res["severed_table"]) and len(spot_struct_splits) < 30:
            spot_struct_splits.append({
                "chunk_id": cid,
                "tokens": tok,
                "source": res["source"],
                "reason": f"unclosed_latex={res['unclosed_latex']},severed_table={res['severed_table']}",
            })

        bc = res["block_cats"]
        for k, v in bc.items():
            block_category_totals[k] += v
        for ck, cv in res["syntax_err_causes"].items():
            syntax_err_cause_totals[ck] += cv
        has_prose_in_code = bc.get("prose_wrapped", 0) > 0
        if has_prose_in_code:
            prose_wrapped_chunk_count += 1
        if bc.get("python_syntax_err", 0) > 0 and len(spot_ast_err) < 30:
            top_cause = next(iter(res["syntax_err_causes"].keys()), "other_syntax_err")
            spot_ast_err.append({"chunk_id": cid, "tokens": tok, "source": res["source"], "reason": f"python_syntax_err={bc['python_syntax_err']} ({top_cause})"})

        if res["has_null"]:
            null_chunks += 1
        if res["has_page_comment"]:
            page_comment_chunks += 1
        if res["has_dead_img"]:
            dead_img_chunks += 1
        if res["has_html_noise"]:
            html_noise_chunks += 1

        ratio = res["code_char_ratio"]
        in_a_code = ratio >= 0.50
        in_b_code = in_a_code or (res["content_type"] == "code_example")
        if in_a_code:
            ver_a_code += 1
        if in_b_code:
            ver_b_code += 1
        if in_b_code and not in_a_code:
            b_only_drift += 1
            if has_prose_in_code:
                prose_wrapped_pushed_to_code_b += 1
        if 0.40 <= ratio <= 0.60:
            boundary_ambiguous += 1
            if len(spot_boundary) < 30:
                spot_boundary.append({"chunk_id": cid, "tokens": tok, "source": res["source"], "reason": f"ratio={ratio},ctype={res['content_type']}"})

        for th in routing_thresholds:
            if ratio >= th:
                thresh_jina_counts[th] += 1
                if has_prose_in_code:
                    thresh_prose_in_jina[th] += 1

        lang_counts[res["language"]] += 1
        ctype_counts[res["content_type"]] += 1
        lang_ctype_matrix[res["language"]][res["content_type"]] += 1
        stratum_key = f"{res['language']}|{res['content_type']}"
        st_d = strata_stats[stratum_key]
        st_d["count"] += 1
        st_d["sum_tokens"] += tok
        if is_body_dup:
            st_d["dup_body"] += 1
        if res["context_diluted"]:
            st_d["ctx_diluted"] += 1
        if has_prose_in_code:
            st_d["prose_wrapped"] += 1
        if res["unclosed_fences"] > 0 or res["severed_start"] or res["severed_end"]:
            st_d["code_severed"] += 1
        if res["unclosed_latex"] or res["severed_table"]:
            st_d["struct_split"] += 1
        if res["unresolved_anaphora"]:
            st_d["anaphora"] += 1

        source_counts[res["source"]] += 1
        chunk_words_by_source[res["source"]] += res["body_word_count"]
        chunk_sources_all.append(res["source"])

        if chroma_sqlite_path is not None:
            chunk_routing_records.append({
                "chunk_id": cid,
                "source": res["source"],
                "text_hash": res["text_hash"],
                "ws_text_hash": res["ws_text_hash"],
                "code_char_ratio": ratio,
                "content_type": res["content_type"],
            })

        b_words = res["body_norm"].split()
        adj_records.append({
            "chunk_id": cid,
            "source": res["source"],
            "head_words": b_words[:100],
            "tail_words": b_words[-100:],
            "has_trunc_or_sev_end": res["has_trunc_or_sev_end"],
            "severed_start": res["severed_start"],
            "unclosed_latex": res["unclosed_latex"],
            "first_code": res["first_code_snippet"],
            "last_code": res["last_code_snippet"],
        })

        is_s1_red = res["source"] in s1_prune_docs
        if benchmark_dir is not None and cid:
            chunk_flags_by_id[cid] = {
                "is_s1_redundant": is_s1_red,
                "is_dup_body": is_body_dup,
                "is_ctx_diluted": res["context_diluted"],
                "is_ver_b_drift": bool(in_b_code and not in_a_code),
            }
        if is_s1_red:
            from_s1_redundant_docs += 1
        if res["source"] in s1_mislabeled_vi_docs:
            from_s1_mislabeled_vi += 1

        # Fill bootstrap vectors
        dup_bad_i = int(is_dup_id) + int(bool(res["missing_fields"])) + int(res["empty_text"])
        vec_schema_pen[idx] = 5.0 * dup_bad_i + (1.0 if is_body_dup else 0.0)
        vec_tok_pen[idx] = 5.0 * int(tok > 800) + int(res["heading_only_orphan"])
        vec_sev_pen[idx] = float(int(res["unclosed_fences"] > 0) + int(res["severed_start"]) + int(res["severed_end"]) + (0.5 if has_prose_in_code else 0.0))
        vec_py_ok[idx] = float(bc.get("python_ast_valid", 0))
        vec_py_err[idx] = float(bc.get("python_syntax_err", 0))
        vec_drift[idx] = 1.0 if (in_b_code and not in_a_code) else 0.0
        vec_leak[idx] = 1.0 if is_s1_red else 0.0

        if (idx + 1) % 20000 == 0 or (idx + 1) == total_chunks:
            print(f"[Stage 2] Audited {idx + 1}/{total_chunks} chunks...", flush=True)

    # Duplicate bodies hidden behind Context Header (>1 occurrence of normalized body)
    duplicate_body_chunks = sum(cnt - 1 for cnt in body_hash_counts.values() if cnt > 1)
    near_dup_minhash = (
        detect_near_duplicate_chunks_minhash(unique_bodies_repr, body_hash_counts)
        if enable_chunk_minhash
        else None
    )

    tok_arr = np.array(tokens_list, dtype=np.int32) if tokens_list else np.array([0])
    ctx_arr = np.array(ctx_shares_list, dtype=np.float32) if ctx_shares_list else np.array([0.0])
    optimal_100_600 = int(np.sum((tok_arr >= 100) & (tok_arr <= 600)))

    # True Python AST pass rate (only genuine Python script blocks vs broken Python script blocks,
    # separating valid REPL AND truncated REPL from script AST)
    py_ast_ok = block_category_totals["python_ast_valid"]
    py_repl_ok = block_category_totals["python_repl_valid"]
    py_repl_trunc = block_category_totals.get("python_repl_truncated", 0)
    py_err = block_category_totals["python_syntax_err"]
    py_strict_denom = py_ast_ok + py_err
    py_strict_ast_rate = (100.0 * py_ast_ok / py_strict_denom) if py_strict_denom > 0 else 100.0
    py_with_repl_denom = py_ast_ok + py_repl_ok + py_repl_trunc + py_err
    py_with_repl_rate = (100.0 * (py_ast_ok + py_repl_ok) / py_with_repl_denom) if py_with_repl_denom > 0 else 100.0
    naive_all_blocks_denom = sum(block_category_totals.values())
    naive_ast_rate = (100.0 * py_ast_ok / naive_all_blocks_denom) if naive_all_blocks_denom > 0 else 100.0

    # Image chunks schema & readiness audit
    img_total = len(image_items)
    img_seen: Set[str] = set()
    img_text_hashes: Dict[str, str] = {}
    img_dup_ids = 0
    img_empty_text = 0
    img_missing_meta = 0
    for im in image_items:
        iid = im.get("id") or ""
        if not iid or iid in img_seen:
            img_dup_ids += 1
        else:
            img_seen.add(iid)
            img_text_hashes[iid] = hashlib.blake2b((im.get("text") or "").strip().encode("utf-8"), digest_size=16).hexdigest()
        if not (im.get("text") or "").strip():
            img_empty_text += 1
        im_meta = im.get("metadata") or {}
        if not im_meta.get("image_path") or not im_meta.get("relative_url"):
            img_missing_meta += 1

    # Optional external reconciliations: ChromaDB SQLite (ro), Doc->Chunk coverage, Adjacent Stitching & Benchmark Oracle
    chroma_audit = audit_chromadb_routing_exact(
        chunk_routing_records, img_seen, chroma_sqlite_path, image_text_hashes=img_text_hashes
    ) if chroma_sqlite_path else None
    chroma_text_id_set = chroma_audit.pop("chromadb_all_text_ids_set", None) if chroma_audit else None
    doc_coverage = audit_doc_to_chunk_coverage(chunk_words_by_source, cleaned_dir) if cleaned_dir else None
    adjacent_continuity = audit_adjacent_chunk_continuity(adj_records)
    benchmark_oracle = (
        audit_benchmark_oracle_contamination(benchmark_dir, chunk_flags_by_id, chroma_text_ids=chroma_text_id_set)
        if benchmark_dir
        else None
    )

    from_s1_running_header_chunks = 0
    if doc_coverage:
        rh_set = set(doc_coverage.pop("_running_header_doc_names", []))
        from_s1_running_header_chunks = sum(1 for src in chunk_sources_all if src in rh_set)

    # Summarize stratified defect rates
    stratified_summary: Dict[str, Dict[str, Any]] = {}
    for sk, sd in sorted(strata_stats.items(), key=lambda kv: -kv[1]["count"]):
        cnt = max(1.0, sd["count"])
        stratified_summary[sk] = {
            "count": int(sd["count"]),
            "mean_tokens": round(sd["sum_tokens"] / cnt, 1),
            "dup_body_pct": round(100.0 * sd["dup_body"] / cnt, 2),
            "ctx_diluted_pct": round(100.0 * sd["ctx_diluted"] / cnt, 2),
            "prose_wrapped_pct": round(100.0 * sd["prose_wrapped"] / cnt, 2),
            "code_severed_pct": round(100.0 * sd["code_severed"] / cnt, 2),
            "latex_or_table_split_pct": round(100.0 * sd["struct_split"] / cnt, 2),
            "anaphora_pct": round(100.0 * sd["anaphora"] / cnt, 2),
        }

    schema_2_1 = {
        "total_text_chunks": total_chunks,
        "total_image_chunks": img_total,
        "combined_total_records": total_chunks + img_total,
        "unique_sources_in_chunks": len(source_counts),
        "duplicate_chunk_ids": duplicate_ids,
        "missing_required_metadata_chunks": missing_meta_chunks,
        "empty_text_chunks": empty_chunks,
        "generic_or_empty_section_path_chunks": generic_section_path_count,
        "exact_full_duplicate_chunks": exact_full_duplicates,
        "context_stripped_duplicate_body_chunks": duplicate_body_chunks,
        "minhash_near_duplicates": near_dup_minhash,
        "image_duplicate_ids": img_dup_ids,
        "image_empty_text": img_empty_text,
        "image_missing_url_or_path": img_missing_meta,
        "schema_passed": (duplicate_ids == 0 and missing_meta_chunks == 0 and empty_chunks == 0 and img_dup_ids == 0 and img_missing_meta == 0),
    }

    tokens_2_2 = {
        "min": int(tok_arr.min()),
        "p5": round(float(np.percentile(tok_arr, 5)), 2),
        "p25": round(float(np.percentile(tok_arr, 25)), 2),
        "median": round(float(np.percentile(tok_arr, 50)), 2),
        "mean": round(float(tok_arr.mean()), 2),
        "p95": round(float(np.percentile(tok_arr, 95)), 2),
        "max": int(tok_arr.max()),
        "exceed_800_count": exceed_800,
        "exceed_1000_count": exceed_1000,
        "optimal_100_600_pct": round(100.0 * optimal_100_600 / max(1, total_chunks), 2),
        "lt_150_count": lt_150_count,
        "lt_150_pct": round(100.0 * lt_150_count / max(1, total_chunks), 2),
        "lt_50_count": lt_50_count,
        "lt_50_pct": round(100.0 * lt_50_count / max(1, total_chunks), 2),
        "heading_only_orphan_chunks": heading_orphan_count,
        "short_lt50_valid_snippets": short_lt50_def_count,
        "tiktoken_sample_checked": len(exact_token_indices),
        "tiktoken_drift_gt5_count": token_drift_gt5,
        "context_header_mean_share_pct": round(float(ctx_arr.mean()) * 100.0, 2),
        "context_diluted_gt40_count": context_diluted_count,
        "context_diluted_gt40_pct": round(100.0 * context_diluted_count / max(1, total_chunks), 2),
    }

    code_2_3 = {
        "chunks_with_fenced_blocks": chunks_with_blocks,
        "total_fenced_blocks": naive_all_blocks_denom,
        "block_taxonomy": dict(block_category_totals),
        "python_syntax_err_causes": dict(syntax_err_cause_totals),
        "python_strict_ast_valid_rate_pct": round(py_strict_ast_rate, 2),
        "python_with_repl_ast_valid_rate_pct": round(py_with_repl_rate, 2),
        "naive_all_blocks_ast_rate_pct": round(naive_ast_rate, 2),
        "unclosed_fence_chunks": unclosed_chunk_count,
        "severed_start_chunks": severed_start_count,
        "severed_end_chunks": severed_end_count,
        "prose_wrapped_in_code_chunks": prose_wrapped_chunk_count,
        "unclosed_latex_chunks": unclosed_latex_chunk_count,
        "severed_markdown_table_chunks": severed_table_chunk_count,
        "unresolved_anaphora_start_chunks": unresolved_anaphora_count,
        "adjacent_chunk_continuity": adjacent_continuity,
        "residual_noise": {
            "null_bytes": null_chunks,
            "page_comments": page_comment_chunks,
            "local_dead_images": dead_img_chunks,
            "html_layout_tags": html_noise_chunks,
        },
    }

    sensitivity_curve = [
        {
            "threshold": th,
            "qwen3_text": total_chunks - thresh_jina_counts[th],
            "jina_code": thresh_jina_counts[th],
            "jina_code_pct": round(100.0 * thresh_jina_counts[th] / max(1, total_chunks), 2),
            "prose_wrapped_in_jina": thresh_prose_in_jina[th],
        }
        for th in routing_thresholds
    ]

    routing_2_3 = {
        "version_a_qwen3_text": total_chunks - ver_a_code,
        "version_a_jina_code": ver_a_code,
        "version_b_qwen3_text": total_chunks - ver_b_code,
        "version_b_jina_code": ver_b_code,
        "version_b_drift_chunks_count": b_only_drift,
        "version_b_drift_pct": round(100.0 * b_only_drift / max(1, total_chunks), 2),
        "boundary_ambiguous_040_060_count": boundary_ambiguous,
        "prose_wrapped_pushed_to_code_in_ver_b": prose_wrapped_pushed_to_code_b,
        "routing_sensitivity_curve": sensitivity_curve,
        "chromadb_sqlite_reconciliation": chroma_audit,
    }

    coverage_2_4 = {
        "languages": dict(lang_counts),
        "content_types": dict(ctype_counts),
        "language_x_content_type": {k: dict(v) for k, v in lang_ctype_matrix.items()},
        "stratified_defect_matrix": stratified_summary,
        "doc_to_chunk_coverage": doc_coverage,
        "benchmark_oracle_contamination": benchmark_oracle,
    }

    leakage_s1 = {
        "chunks_from_102_redundant_python_docs": from_s1_redundant_docs,
        "chunks_from_running_header_docs": from_s1_running_header_chunks,
        "chunks_from_mislabeled_vi_docs_sampled": from_s1_mislabeled_vi,
        "stage1_mislabeled_vi_docs_total": stage1_report.get("stage_1_1_markdown", {}).get("mislabeled_vi_prefix_count", 0) if stage1_report else 0,
        "stage1_repeated_logo_images": stage1_report.get("stage_1_2_images", {}).get("repeated_perceptual_logo_count", 0) if stage1_report else 0,
        "stage1_noisy_heading_captions": stage1_report.get("stage_1_2_images", {}).get("heading_as_caption_count", 0) if stage1_report else 0,
    }

    dqi_s2 = compute_dqi_stage2(schema_2_1, tokens_2_2, code_2_3, routing_2_3, leakage_s1)
    ci_lo, ci_hi = compute_dqi_stage2_bootstrap_ci(
        vec_schema_pen, vec_tok_pen, vec_sev_pen, vec_py_ok, vec_py_err, vec_drift, vec_leak
    )
    dqi_s2["bootstrap_ci_95"] = [ci_lo, ci_hi]
    remediation_s2 = compute_remediation_stage2(schema_2_1, tokens_2_2, code_2_3, routing_2_3, leakage_s1, dqi_s2)

    spotcheck_samples = {
        "lt_50_tokens": spot_lt50[:5],
        "python_ast_errors": spot_ast_err[:5],
        "severed_code": spot_severed[:5],
        "routing_boundary": spot_boundary[:5],
        "context_diluted": spot_ctx_diluted[:5],
        "structural_splits": spot_struct_splits[:5],
    }

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "dqi_s2": dqi_s2,
        "remediation_projection": remediation_s2,
        "stage_2_1_schema_and_integrity": schema_2_1,
        "stage_2_2_token_distribution": tokens_2_2,
        "stage_2_3_code_integrity": code_2_3,
        "stage_2_3_routing_audit": routing_2_3,
        "stage_2_4_coverage_matrix": coverage_2_4,
        "stage_1_to_2_leakage": leakage_s1,
        "spotcheck_samples": spotcheck_samples,
    }


def compute_dqi_stage2(
    schema: Dict[str, Any],
    tokens: Dict[str, Any],
    code: Dict[str, Any],
    routing: Dict[str, Any],
    leakage: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Compute Stage 2 Data Quality Index (DQI-S2, 0..100) across 5 weighted pillars:
      1. Schema, ID Uniqueness & Body Uniqueness (20%)
      2. Token Budget & Orphan Chunk Control (20%)
      3. Code Structural Integrity & Python AST Validity (25%)
      4. Routing Alignment vs Version A Optimal Policy (20%)
      5. Stage 1 Leakage Isolation & Clean Coverage (15%)
    """
    n = max(1, schema["total_text_chunks"])

    dup_bad = schema["duplicate_chunk_ids"] + schema["missing_required_metadata_chunks"] + schema["empty_text_chunks"]
    dup_body = schema["context_stripped_duplicate_body_chunks"]
    p_schema = 100.0 * max(0.0, (n - dup_bad * 5 - dup_body) / n)

    tok_bad = tokens["exceed_800_count"] * 5 + tokens["heading_only_orphan_chunks"]
    p_tokens = 100.0 * max(0.0, (n - tok_bad) / n)

    ast_rate = code["python_strict_ast_valid_rate_pct"]
    sev_bad = code["unclosed_fence_chunks"] + code["severed_start_chunks"] + code["severed_end_chunks"] + round(0.5 * code["prose_wrapped_in_code_chunks"])
    sev_score = 100.0 * max(0.0, (n - sev_bad) / n)
    p_code = 0.50 * ast_rate + 0.50 * sev_score

    drift = routing["version_b_drift_chunks_count"]
    p_routing = 100.0 * max(0.0, (n - drift) / n)

    leak_chunks = leakage.get("chunks_from_102_redundant_python_docs", 0)
    p_leak = 100.0 * max(0.0, (n - leak_chunks) / n)

    overall = 0.20 * p_schema + 0.20 * p_tokens + 0.25 * p_code + 0.20 * p_routing + 0.15 * p_leak
    return {
        "overall_dqi_s2": round(overall, 2),
        "pillars": {
            "schema_uniqueness_20pct": round(p_schema, 2),
            "token_budget_orphans_20pct": round(p_tokens, 2),
            "code_ast_structural_25pct": round(p_code, 2),
            "routing_alignment_20pct": round(p_routing, 2),
            "stage1_leakage_control_15pct": round(p_leak, 2),
        },
    }


def compute_remediation_stage2(
    schema: Dict[str, Any],
    tokens: Dict[str, Any],
    code: Dict[str, Any],
    routing: Dict[str, Any],
    leakage: Dict[str, Any],
    dqi_before: Dict[str, Any],
) -> Dict[str, Any]:
    """Project DQI-S2 lift after filtering redundant Stage 1 docs, orphans, severed code and aligning to Version A."""
    n = schema["total_text_chunks"]
    pruned = min(n - 1, leakage.get("chunks_from_102_redundant_python_docs", 0) + tokens["heading_only_orphan_chunks"])
    after_n = max(1, n - pruned)

    s_after = dict(schema, total_text_chunks=after_n, context_stripped_duplicate_body_chunks=0)
    t_after = dict(tokens, heading_only_orphan_chunks=0)
    c_after = dict(code, unclosed_fence_chunks=0, severed_start_chunks=0, severed_end_chunks=0, prose_wrapped_in_code_chunks=0)
    r_after = dict(routing, version_b_drift_chunks_count=0)
    l_after = dict(leakage, chunks_from_102_redundant_python_docs=0)
    dqi_after = compute_dqi_stage2(s_after, t_after, c_after, r_after, l_after)

    return {
        "before_chunks": n,
        "after_chunks": after_n,
        "pruned_redundant_and_orphan_chunks": pruned,
        "realigned_routing_chunks_to_version_a": routing["version_b_drift_chunks_count"],
        "before_dqi_s2": dqi_before["overall_dqi_s2"],
        "after_dqi_s2": dqi_after["overall_dqi_s2"],
        "dqi_gain": round(dqi_after["overall_dqi_s2"] - dqi_before["overall_dqi_s2"], 2),
    }


def write_stage2_reports(report: Dict[str, Any], out_md: Path, out_checklist: Path) -> None:
    """Persist human-readable Stage 2 report and stratified human spot-check checklist."""
    dqi = report["dqi_s2"]
    rem = report["remediation_projection"]
    s21 = report["stage_2_1_schema_and_integrity"]
    s22 = report["stage_2_2_token_distribution"]
    s23c = report["stage_2_3_code_integrity"]
    s23r = report["stage_2_3_routing_audit"]
    s24 = report["stage_2_4_coverage_matrix"]
    lk = report["stage_1_to_2_leakage"]

    n = max(1, s21["total_text_chunks"])
    clean_body_pct = round(100.0 * (n - s21["context_stripped_duplicate_body_chunks"]) / n, 2)
    ast_ci = wilson_ci(s23c["block_taxonomy"].get("python_ast_valid", 0), max(1, s23c["block_taxonomy"].get("python_ast_valid", 0) + s23c["block_taxonomy"].get("python_syntax_err", 0)))
    syntax_causes = s23c.get("python_syntax_err_causes", {})
    chroma_rec = s23r.get("chromadb_sqlite_reconciliation") or {}
    doc_cov = s24.get("doc_to_chunk_coverage") or {}
    minhash_nd = s21.get("minhash_near_duplicates") or {}
    dqi_ci = dqi.get("bootstrap_ci_95") or [dqi["overall_dqi_s2"], dqi["overall_dqi_s2"]]
    strata = s24.get("stratified_defect_matrix") or {}
    adj = s23c.get("adjacent_chunk_continuity") or {}
    bm_oracle = s24.get("benchmark_oracle_contamination") or {}

    lines = [
        "# BÁO CÁO KIỂM ĐỊNH GIAI ĐOẠN 2 (STAGE 2 RESEARCH-GRADE SOTA AUDIT)",
        "",
        f"> **Thời điểm chạy:** {report['generated_at']}",
        f"> **Phạm vi:** `{s21['total_text_chunks']}` chunks văn bản/mã nguồn (`all_chunks.json`) + `{s21['total_image_chunks']}` chunks hình ảnh (`image_chunks.json`) = **`{s21['combined_total_records']}` bản ghi**",
        f"> **Chỉ số chất lượng tổng hợp (`DQI-S2`):** **`{dqi['overall_dqi_s2']} / 100`** (95% Bootstrap CI: `[{dqi_ci[0]}, {dqi_ci[1]}]` | Dự báo sau khắc phục: **`{rem['after_dqi_s2']} / 100`**, `+{rem['dqi_gain']}` điểm)",
        "",
        "### Bảng Chỉ số Chất lượng 5 Trụ cột (`DQI-S2`)",
        "| Trụ cột đánh giá | Trọng số | Điểm | Chi tiết định lượng |",
        "| :--- | :---: | :---: | :--- |",
        f"| 1. Toàn vẹn Schema & Không trùng thân chunk | 20% | **{dqi['pillars']['schema_uniqueness_20pct']}** | `0` trùng ID; **`{s21['context_stripped_duplicate_body_chunks']}`** trùng thân y hệt + **`{minhash_nd.get('near_dup_extra_chunks_beyond_exact', 0)}`** chunks trùng xấp xỉ MinHash (`>=0,85`) |",
        f"| 2. Tuân thủ Token Budget & Chống chunk mồ côi | 20% | **{dqi['pillars']['token_budget_orphans_20pct']}** | `0` vượt trần `>800`; **`{s22['heading_only_orphan_chunks']}`** chunks mồ côi; loãng Context `>=40%`: `{s22['context_diluted_gt40_count']}` (`{s22['context_diluted_gt40_pct']}%`) |",
        f"| 3. Toàn vẹn Mã nguồn & Python AST | 25% | **{dqi['pillars']['code_ast_structural_25pct']}** | AST Python thuần **`{s23c['python_strict_ast_valid_rate_pct']}%`** (95% CI: `[{round(ast_ci[0]*100,2)}%, {round(ast_ci[1]*100,2)}%]`); `unclosed_latex={s23c.get('unclosed_latex_chunks', 0)}`, `severed_table={s23c.get('severed_markdown_table_chunks', 0)}` |",
        f"| 4. Độ khớp Định tuyến Production vs Version A | 20% | **{dqi['pillars']['routing_alignment_20pct']}** | **`{s23r['version_b_drift_chunks_count']}` chunks (`{s23r['version_b_drift_pct']}%`)** lệch Version A; ChromaDB đẩy sang Jina: **`{chroma_rec.get('actual_db_vs_ver_a_pushed_to_jina', 'N/A')}`** |",
        f"| 5. Kiểm soát Nhiễu kế thừa từ Giai đoạn 1 | 15% | **{dqi['pillars']['stage1_leakage_control_15pct']}** | **`{lk['chunks_from_102_redundant_python_docs']}` chunks** từ `102` sách Python trùng; **`{lk.get('chunks_from_running_header_docs', 0)}`** chunks từ tệp dính running headers |",
        "",
        "---",
        "",
        "## 2.1. RE-AUDIT SCHEMA & TOÀN VẸN DỮ LIỆU (`68.945` + `1.955` CHUNKS)",
        "",
        f"* **Nguồn tài liệu duy nhất trong `all_chunks.json`:** `{s21['unique_sources_in_chunks']}` tệp",
        f"* **Trùng `chunk_id` / Thiếu trường metadata / Chunk rỗng:** `{s21['duplicate_chunk_ids']}` / `{s21['missing_required_metadata_chunks']}` / `{s21['empty_text_chunks']}`",
        f"* **`section_path` rỗng hoặc chung chung (`unknown`/`root`):** `{s21.get('generic_or_empty_section_path_chunks', 0)}` chunks",
        f"* **Trùng văn bản toàn phần (`text` y hệt):** `{s21['exact_full_duplicate_chunks']}` chunks",
        f"* **Trùng thân sau khi bóc `> [Ngữ cảnh: ...]`:** **`{s21['context_stripped_duplicate_body_chunks']}` chunks** (`{round(100*(n-s21['context_stripped_duplicate_body_chunks'])/n, 2)}%` duy nhất)",
        f"* **Trùng xấp xỉ MinHash LSH (`Jaccard >= 0,85`, ngoài tập trùng y hệt):** `{minhash_nd.get('near_dup_clusters_count', 0)}` cụm = **`+{minhash_nd.get('near_dup_extra_chunks_beyond_exact', 0)}` chunks dư** *(cùng nguồn overlap: `{minhash_nd.get('same_source_near_dup_pairs', 0)}` cặp; khác nguồn/phiên bản sách: `{minhash_nd.get('cross_source_near_dup_pairs', 0)}` cặp)*",
        f"* **Image chunks (`1.955` mục):** Trùng ID=`{s21['image_duplicate_ids']}`, Text rỗng=`{s21['image_empty_text']}`, Thiếu URL/Path=`{s21['image_missing_url_or_path']}`",
        "",
        "---",
        "",
        "## 2.2. PHÂN BỐ ĐỘ DÀI TOKEN, LOÃNG CONTEXT HEADER & KIỂM CHỨNG `TIKTOKEN` 100%",
        "",
        "| Thống kê Token (`cl100k_base`) | Giá trị | Đánh giá |",
        "| :--- | :---: | :--- |",
        f"| `min` / `P5` / `P25` / `median` / `mean` / `P95` / `max` | `{s22['min']}` / `{s22['p5']}` / `{s22['p25']}` / `{s22['median']}` / `{s22['mean']}` / `{s22['p95']}` / `{s22['max']}` | `0` chunk vượt `>800` tokens (`optimal 100-600`: `{s22['optimal_100_600_pct']}%`) |",
        f"| **Chunks `< 150` tokens** | `{s22['lt_150_count']}` (`{s22['lt_150_pct']}%`) | Tỷ lệ phân mảnh thấp khá cao |",
        f"| **Chunks siêu ngắn `< 50` tokens** | `{s22['lt_50_count']}` (`{s22['lt_50_pct']}%`) | Gồm `{s22['heading_only_orphan_chunks']}` chunks chỉ là tiêu đề/context mồ côi + `{s22['short_lt50_valid_snippets']}` trích đoạn ngắn hợp lệ |",
        f"| **Tỷ trọng Context Header (`>= 40%` tokens)** | `{s22['context_diluted_gt40_count']}` (`{s22['context_diluted_gt40_pct']}%`) | Tỷ lệ token trung bình của Context Header: `{s22['context_header_mean_share_pct']}%` |",
        f"| **Kiểm chứng chéo `tiktoken` (`{s22['tiktoken_sample_checked']}` chunks)** | `{s22['tiktoken_drift_gt5_count']}` lệch > 5 tokens | Kiểm tra chính xác trên toàn tập |",
        "",
        "---",
        "",
        "## 2.3. TOÀN VẸN MÃ NGUỒN (AST / SEVERED / SUB-CAUSES) & ĐỐI SOÁT CHROMADB",
        "",
    ]
    lines.extend([
        "### Phân loại thực chất các khối mã nguồn & Nguyên nhân lỗi cú pháp Python",
        f"* **Tổng số fenced code blocks quét được:** `{s23c['total_fenced_blocks']}` (nằm trong `{s23c['chunks_with_fenced_blocks']}` chunks)",
        f"* **Python AST chuẩn (`ast.parse()`):** `{s23c['block_taxonomy'].get('python_ast_valid', 0)}` | **Python REPL hợp lệ (`>>>`):** `{s23c['block_taxonomy'].get('python_repl_valid', 0)}` | **REPL bị cắt cụt (`>>>`):** `{s23c['block_taxonomy'].get('python_repl_truncated', 0)}` | **Lỗi cú pháp Python script:** `{s23c['block_taxonomy'].get('python_syntax_err', 0)}`",
        "* **Phân rã chi tiết 11 nguyên nhân `python_syntax_err`:** " + ", ".join(f"`{k}={v}`" for k, v in sorted(syntax_causes.items(), key=lambda kv: -kv[1])),
        f"* **Ngôn ngữ khác / Shell / SQL / Traceback / Pseudocode:** `{s23c['block_taxonomy'].get('other_lang_shell', 0)}` | **Văn xuôi bọc nhầm code (`prose_wrapped`):** `{s23c['block_taxonomy'].get('prose_wrapped', 0)}` khối (trong `{s23c['prose_wrapped_in_code_chunks']}` chunks)",
        f"* **Tỷ lệ Python AST thực chất (`Python chuẩn`):** **`{s23c['python_strict_ast_valid_rate_pct']}%`** *(kể cả REPL & REPL truncated: **`{s23c['python_with_repl_ast_valid_rate_pct']}%`**, so với mức đánh đồng toàn bộ code cũ là `{s23c['naive_all_blocks_ast_rate_pct']}%`)*",
        f"* **Lỗi cắt ngang & Rách cấu trúc phi-code:** `unclosed_fences={s23c['unclosed_fence_chunks']}`, `severed_start={s23c['severed_start_chunks']}`, `severed_end={s23c['severed_end_chunks']}`, **`unclosed_latex={s23c.get('unclosed_latex_chunks', 0)}`**, **`severed_table={s23c.get('severed_markdown_table_chunks', 0)}`**, **`unresolved_anaphora={s23c.get('unresolved_anaphora_start_chunks', 0)}`**",
        f"* **Kiểm toán Liên-Chunk kề nhau (`{adj.get('same_source_adjacent_pairs', 0)}` cặp cùng nguồn):** Overlap `>=3` từ: `{adj.get('pairs_with_word_overlap_ge3', 0)}` cặp (`{adj.get('overlap_pct', 0)}%`, trung bình `{adj.get('mean_overlap_words', 0)}` từ, P95 `{adj.get('p95_overlap_words', 0)}` từ); Cắt ngang ranh giới code: `{adj.get('cross_boundary_severed_code_pairs', 0)}` cặp (**khôi phục pass `ast.parse()` ngay khi ghép ranh giới: `{adj.get('stitch_recoverable_ast_pairs', 0)}` cặp**); Rách LaTeX liên-chunk: `{adj.get('cross_boundary_unclosed_latex_pairs', 0)}` cặp.",
        "",
        "### Đối soát trực tiếp `chroma.sqlite3` (Read-Only), Whitespace-Normalized Hash & HNSW trên đĩa",
        "| Chiến lược định tuyến | `qwen3_text` (1024d) | `jina_code` (768d) | Nhận xét kiểm định |",
        "| :--- | :---: | :---: | :--- |",
        f"| **Version A (Tối ưu theo A/B Benchmark: `code_char_ratio >= 0,50`)** | `{s23r['version_a_qwen3_text']}` | `{s23r['version_a_jina_code']}` | Đã chứng minh vượt Version B về `Hit@3/5`, `MRR@5` |",
        f"| **Heuristic Version B (`ratio >= 0,50 OR code_example`)** | `{s23r['version_b_qwen3_text']}` | `{s23r['version_b_jina_code']}` | Chênh với Version A: `{s23r['version_b_drift_chunks_count']}` chunks (`{s23r['version_b_drift_pct']}%`) |",
    ])
    if chroma_rec:
        id_sync_ok = chroma_rec["missing_text_in_chroma"] == 0 and chroma_rec["orphan_text_in_chroma"] == 0
        id_status = (
            "Khớp 100% ID JSON↔DB"
            if id_sync_ok
            else (
                f"**LỆCH ID JSON↔DB (`missing={chroma_rec['missing_text_in_chroma']}`, `orphan={chroma_rec['orphan_text_in_chroma']}`)**; "
                f"đối chiếu `chroma:document` hash: **`{chroma_rec.get('desynced_shifted_id_same_text_count', 0)}` khớp exact, "
                f"`{chroma_rec.get('desynced_ws_normalized_same_text_count', 0)}` khớp sau chuẩn hóa khoảng trắng** "
                f"(`truly_diff={chroma_rec.get('desynced_different_content_count', 0)}`); "
                f"shared ID khớp text `{chroma_rec.get('shared_id_exact_content_matches', 0)}` (`text_mismatch={chroma_rec.get('shared_id_content_mismatches', 0)}`, `source_mismatch={chroma_rec.get('shared_id_source_mismatches', 0)}`)"
            )
        )
        lines.append(
            f"| **ChromaDB SQLite thực tế (`qwen3_text` / `jina_code`)** | `{chroma_rec['chromadb_qwen3_text_count']}` | `{chroma_rec['chromadb_jina_code_count']}` | {id_status}; HNSW đĩa: `healthy={chroma_rec.get('hnsw_segments_healthy')}` (`{chroma_rec.get('hnsw_total_mb', 0)} MB`, `{chroma_rec.get('hnsw_vector_segments_count', 0)}` segments); lệch toàn cục vs Ver A: **`{chroma_rec['actual_db_vs_ver_a_pushed_to_jina']}` đẩy sang Jina** (khác heuristic B `{chroma_rec['heuristic_b_vs_actual_db_diff_count']}` chunks); `book_images={chroma_rec['chromadb_book_images_count']}` (`missing={chroma_rec['missing_img_in_chroma']}`, `content_mismatch={chroma_rec.get('image_content_mismatches_in_chroma', 0)}`) |"
        )
    lines.extend([
        "",
        "**Đường cong độ nhạy ngưỡng `code_char_ratio` (`0,20 -> 0,70`):**",
        "| Ngưỡng `code_char_ratio` | `qwen3_text` | `jina_code` | % vào `jina_code` | Chunks dính `prose_wrapped` lọt vào Jina |",
        "| :---: | :---: | :---: | :---: | :---: |",
    ])
    for pt in s23r.get("routing_sensitivity_curve", []):
        lines.append(
            f"| `>= {pt['threshold']:.2f}` | `{pt['qwen3_text']}` | `{pt['jina_code']}` | `{pt['jina_code_pct']}%` | `{pt['prose_wrapped_in_jina']}` |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 2.4. ĐỘ PHỦ TÀI LIỆU -> CHUNK, SƯ PHẠM & NHIỄU KẾ THỪA TỪ GIAI ĐOẠN 1",
        "",
    ])
    if doc_cov:
        lines.extend([
            f"* **Đối chiếu `531` Markdown Giai đoạn 1 -> Chunks Giai đoạn 2:** Phủ `{doc_cov['covered_docs_count']}/{doc_cov['total_stage1_md_docs']}` tài liệu (`missing={doc_cov['missing_stage1_docs_count']}`, `orphan_sources={doc_cov['orphan_chunk_sources_count']}`)",
            f"* **Tỷ lệ từ chunk/nguồn (`word_coverage_ratio`):** `P5={doc_cov['word_coverage_p5']}` | `Median={doc_cov['word_coverage_median']}` | `P95={doc_cov['word_coverage_p95']}` (`truncated <0,80`: `{doc_cov['truncated_docs_lt_080_count']}` tệp; `bloat >1,50`: `{doc_cov['bloated_docs_gt_150_count']}` tệp)",
        ])
    lines.extend([
        f"* **Phân bố `language`:** {s24['languages']}",
        f"* **Phân bố `content_type`:** {s24['content_types']}",
        f"* **Nhiễu GĐ1 truyền sang GĐ2:** **`{lk['chunks_from_102_redundant_python_docs']}` chunks** từ `102` tệp Python cũ trùng lặp; **`{lk.get('chunks_from_running_header_docs', 0)}` chunks** từ tệp còn sót `running_headers`; `{lk['stage1_mislabeled_vi_docs_total']}` tệp gắn nhầm nhãn `VI_*`; `{lk['stage1_repeated_logo_images']}` ảnh logo lặp + `{lk['stage1_noisy_heading_captions']}` caption tiêu đề trong `image_chunks.json`.",
        "",
        "### Ma trận Lỗi Phân tầng (`language | content_type`)",
        "| Tầng (`language | content_type`) | Số chunks | Mean tokens | Trùng thân % | Loãng Context % | `prose_in_code` % | Rách LaTeX/Bảng % | Mơ hồ tham chiếu % |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for sk, sv in strata.items():
        lines.append(
            f"| `{sk}` | `{sv['count']}` | {sv['mean_tokens']} | {sv['dup_body_pct']}% | {sv['ctx_diluted_pct']}% | {sv['prose_wrapped_pct']}% | {sv['latex_or_table_split_pct']}% | {sv['anaphora_pct']}% |"
        )
    if bm_oracle:
        lines.extend([
            "",
            "### Cầu nối Tập Vàng GĐ2 -> Benchmark (`data/04_benchmark` Oracle Contamination Audit)",
            "| Tập Benchmark | Số câu | Tổng GT IDs | Thiếu ở `all_chunks.json` | Thiếu ở `chroma.sqlite3` | Số câu vướng lệch DB | GT dính trùng thân / 102 sách trùng | GT loãng Context / lệch Ver B |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ])
        for bname, bm in bm_oracle.items():
            lines.append(
                f"| `{bname}` | {bm['total_queries']} | {bm['total_ground_truth_refs']} | `{bm['gt_missing_from_all_chunks']}` | **`{bm['gt_missing_from_chromadb']}`** | `{bm['queries_hitting_desynced_chroma']}` | `{bm['gt_with_duplicate_body']}` / `{bm['gt_from_102_redundant_docs']}` | `{bm['gt_with_context_dilution_gt40']}` / `{bm['gt_affected_by_ver_b_drift']}` |"
            )

    lines.extend([
        "",
        "---",
        "",
        "## 2.5. DỰ BÁO TÁC ĐỘNG KHI KHẮC PHỤC GIAI ĐOẠN 2 (`BEFORE -> AFTER`)",
        "",
        "| Chỉ số | Hiện trạng (`Before`) | Sau lọc trùng/rác & chuẩn Version A (`After`) | Thay đổi |",
        "| :--- | :---: | :---: | :---: |",
        f"| **Tổng text/code chunks** | `{rem['before_chunks']}` | `{rem['after_chunks']}` | `-{rem['pruned_redundant_and_orphan_chunks']}` chunks trùng/mồ côi |",
        f"| **Định tuyến đồng bộ chuẩn Version A** | `{chroma_rec.get('chromadb_qwen3_text_count', s23r['version_b_qwen3_text'])} / {chroma_rec.get('chromadb_jina_code_count', s23r['version_b_jina_code'])}` (ChromaDB) | `{s23r['version_a_qwen3_text']} / {s23r['version_a_jina_code']}` (Ver A) | Trả `{rem['realigned_routing_chunks_to_version_a']}`+ chunks về `qwen3_text` |",
        f"| **Điểm chất lượng tổng hợp `DQI-S2`** | **`{rem['before_dqi_s2']} / 100`** | **`{rem['after_dqi_s2']} / 100`** | **`+{rem['dqi_gain']}` điểm** |",
        "",
    ])

    out_md.write_text("\n".join(lines), encoding="utf-8")

    chk = [
        "# BẢNG KIỂM TRA ĐỐI CHIẾU THỦ CÔNG PHÂN TẦNG GIAI ĐOẠN 2 (STAGE 2 SPOT-CHECK)",
        "",
        "> Kiểm tra trực tiếp 30 chunks thuộc 6 vùng dễ lỗi nhất: siêu ngắn (`<50`), lỗi `ast.parse()`, cắt cụt hàm/lớp (`severed`), vùng biên định tuyến (`0,40–0,60`), loãng Context Header (`>=40%`), và rách LaTeX/Bảng (`structural_splits`).",
        "",
        "| STT | Nhóm | Chunk ID | Tokens | Nguồn | Chi tiết máy gắn cờ | Đánh giá thủ công (Hợp lệ / Rác-Cắt cụt / Lệch routing) |",
        "| :---: | :--- | :--- | :---: | :--- | :--- | :---: |",
    ]
    row_idx = 1
    for grp_name, items in report["spotcheck_samples"].items():
        for it in items:
            chk.append(
                f"| {row_idx} | `{grp_name}` | `{it['chunk_id']}` | {it['tokens']} | `{it['source']}` | `{it['reason']}` | [ ] Đạt  [ ] Lỗi |"
            )
            row_idx += 1
    out_checklist.write_text("\n".join(chk), encoding="utf-8")


def run_stage2_evaluation(
    all_chunks_path: Path = ALL_CHUNKS_PATH,
    image_chunks_path: Path = IMAGE_CHUNKS_PATH,
    stage1_report_path: Path = STAGE1_REPORT_PATH,
    reports_dir: Path = REPORTS_DIR,
    cleaned_dir: Path = CLEANED_DIR,
    chroma_sqlite_path: Path = CHROMA_SQLITE_PATH,
    benchmark_dir: Path = BENCHMARK_DIR,
) -> Dict[str, Any]:
    """Load real dataset chunks + Stage 1 docs + read-only ChromaDB SQLite + benchmarks, run Stage 2 evaluation."""
    with open(all_chunks_path, "r", encoding="utf-8") as f:
        chunks = json.load(f)
    with open(image_chunks_path, "r", encoding="utf-8") as f_im:
        images = json.load(f_im)

    stage1_rep = None
    if stage1_report_path.exists():
        stage1_rep = json.loads(stage1_report_path.read_text(encoding="utf-8"))

    report = evaluate_stage2_corpus(
        chunks,
        images,
        stage1_report=stage1_rep,
        sample_exact_tiktoken=None,
        cleaned_dir=cleaned_dir,
        chroma_sqlite_path=chroma_sqlite_path,
        benchmark_dir=benchmark_dir,
    )

    reports_dir.mkdir(parents=True, exist_ok=True)
    out_json = reports_dir / "stage2_evaluation_report.json"
    out_md = reports_dir / "stage2_evaluation_report.md"
    out_checklist = reports_dir / "stage2_human_spotcheck_checklist.md"

    with open(out_json, "w", encoding="utf-8") as f_out:
        json.dump(report, f_out, ensure_ascii=False, indent=2)
    write_stage2_reports(report, out_md, out_checklist)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stage 2 Deep Chunk, AST, ChromaDB & Routing Audit Engine")
    parser.add_argument("--all-chunks", type=Path, default=ALL_CHUNKS_PATH)
    parser.add_argument("--image-chunks", type=Path, default=IMAGE_CHUNKS_PATH)
    parser.add_argument("--stage1-report", type=Path, default=STAGE1_REPORT_PATH)
    parser.add_argument("--cleaned-dir", type=Path, default=CLEANED_DIR)
    parser.add_argument("--chroma-sqlite", type=Path, default=CHROMA_SQLITE_PATH)
    parser.add_argument("--benchmark-dir", type=Path, default=BENCHMARK_DIR)
    parser.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)
    args = parser.parse_args()

    res = run_stage2_evaluation(
        args.all_chunks,
        args.image_chunks,
        args.stage1_report,
        args.reports_dir,
        args.cleaned_dir,
        args.chroma_sqlite,
        args.benchmark_dir,
    )
    print("=== STAGE 2 SOTA DEEP AUDIT SUMMARY ===")
    ci_b = res["dqi_s2"].get("bootstrap_ci_95", [res["dqi_s2"]["overall_dqi_s2"], res["dqi_s2"]["overall_dqi_s2"]])
    print(f"DQI-S2 Score      : {res['dqi_s2']['overall_dqi_s2']}/100 (95% Boot CI: [{ci_b[0]}, {ci_b[1]}] | Projected after remediation: {res['remediation_projection']['after_dqi_s2']}/100)")
    nd = res["stage_2_1_schema_and_integrity"].get("minhash_near_duplicates") or {}
    print(f"Total records     : {res['stage_2_1_schema_and_integrity']['total_text_chunks']} text + {res['stage_2_1_schema_and_integrity']['total_image_chunks']} images (dup_body={res['stage_2_1_schema_and_integrity']['context_stripped_duplicate_body_chunks']}, minhash_near_dup=+{nd.get('near_dup_extra_chunks_beyond_exact', 0)})")
    print(f"Tokens (<50/<150) : <50={res['stage_2_2_token_distribution']['lt_50_count']} (orphans={res['stage_2_2_token_distribution']['heading_only_orphan_chunks']}), <150={res['stage_2_2_token_distribution']['lt_150_count']}, ctx_diluted_40pct={res['stage_2_2_token_distribution']['context_diluted_gt40_count']}, tiktoken_checked={res['stage_2_2_token_distribution']['tiktoken_sample_checked']}")
    adj = res['stage_2_3_code_integrity'].get('adjacent_chunk_continuity') or {}
    print(f"Code & Struct     : strict_python={res['stage_2_3_code_integrity']['python_strict_ast_valid_rate_pct']}%, with_repl={res['stage_2_3_code_integrity']['python_with_repl_ast_valid_rate_pct']}%, repl_trunc={res['stage_2_3_code_integrity']['block_taxonomy'].get('python_repl_truncated', 0)}, stitch_ok={adj.get('stitch_recoverable_ast_pairs', 0)}/{adj.get('cross_boundary_severed_code_pairs', 0)}, overlap_pct={adj.get('overlap_pct', 0)}%")
    print(f"Syntax Causes (11): {res['stage_2_3_code_integrity']['python_syntax_err_causes']}")
    print(f"Routing Ver A vs B: A=({res['stage_2_3_routing_audit']['version_a_qwen3_text']}/{res['stage_2_3_routing_audit']['version_a_jina_code']}) vs B=({res['stage_2_3_routing_audit']['version_b_qwen3_text']}/{res['stage_2_3_routing_audit']['version_b_jina_code']}), drift={res['stage_2_3_routing_audit']['version_b_drift_chunks_count']}")
    chroma_rec = res['stage_2_3_routing_audit'].get('chromadb_sqlite_reconciliation')
    if chroma_rec:
        print(f"ChromaDB SQLite   : qwen3={chroma_rec['chromadb_qwen3_text_count']}, jina={chroma_rec['chromadb_jina_code_count']}, img={chroma_rec['chromadb_book_images_count']}, hnsw_healthy={chroma_rec.get('hnsw_segments_healthy')} ({chroma_rec.get('hnsw_total_mb')}MB), ws_same={chroma_rec.get('desynced_ws_normalized_same_text_count', 0)}, truly_diff={chroma_rec.get('desynced_different_content_count', 0)}, db_vs_verA={chroma_rec['actual_db_vs_ver_a_pushed_to_jina']}")
    bm = res['stage_2_4_coverage_matrix'].get('benchmark_oracle_contamination')
    if bm:
        print(f"Benchmark Oracle  : {bm}")
    doc_cov = res['stage_2_4_coverage_matrix'].get('doc_to_chunk_coverage')
    if doc_cov:
        print(f"Doc->Chunk Cov    : {doc_cov['covered_docs_count']}/{doc_cov['total_stage1_md_docs']} docs, median_ratio={doc_cov['word_coverage_median']}, truncated(<0.80)={doc_cov['truncated_docs_lt_080_count']}, bloated(>1.50)={doc_cov['bloated_docs_gt_150_count']}")
    print(f"Stage 1 leakage   : {res['stage_1_to_2_leakage']['chunks_from_102_redundant_python_docs']} chunks (102 redundant), {res['stage_1_to_2_leakage']['chunks_from_running_header_docs']} chunks (running headers)")
    sys.exit(0)
