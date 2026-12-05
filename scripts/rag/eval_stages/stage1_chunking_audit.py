# -*- coding: utf-8 -*-
"""Stage 1 (CPU): Chunking 100 MD files with 3 strategies & saving JSON + structural audit."""
import json
import os
import re
from pathlib import Path
import numpy as np

OUT_DIR = Path("/kaggle/working/eval_stages")
try:
    import tiktoken
    ENC = tiktoken.get_encoding("cl100k_base")
except Exception:
    ENC = None


def count_tokens(text: str) -> int:
    if ENC is not None:
        return len(ENC.encode(text, disallowed_special=()))
    return max(1, len(text) // 4)


def slice_tokens(text: str, max_tokens: int) -> str:
    if ENC is not None:
        return ENC.decode(ENC.encode(text, disallowed_special=())[:max_tokens])
    return text[: max_tokens * 4]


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


def chunk_fixed_tokens(text: str, doc_id: str, max_tokens: int = 500, overlap: int = 50) -> list[dict]:
    if ENC is not None:
        tokens = ENC.encode(text, disallowed_special=())
        chunks, step = [], max(1, max_tokens - overlap)
        for i, start in enumerate(range(0, len(tokens), step)):
            piece = ENC.decode(tokens[start : start + max_tokens]).strip()
            if piece:
                chunks.append({"id": f"{doc_id}__fixed_{i}", "doc_id": doc_id, "text": piece, "code_ratio": compute_code_ratio(piece)})
            if start + max_tokens >= len(tokens):
                break
        return chunks
    max_chars, ov_chars = max_tokens * 4, overlap * 4
    step = max(1, max_chars - ov_chars)
    chunks = []
    for i, start in enumerate(range(0, len(text), step)):
        piece = text[start : start + max_chars].strip()
        if piece:
            chunks.append({"id": f"{doc_id}__fixed_{i}", "doc_id": doc_id, "text": piece, "code_ratio": compute_code_ratio(piece)})
        if start + max_chars >= len(text):
            break
    return chunks


def chunk_recursive_markdown(text: str, doc_id: str, max_tokens: int = 640) -> list[dict]:
    chunks, idx = [], 0
    for sec in re.split(r"(?m)(?=^#{1,4}\s+)", text):
        sec = sec.strip()
        if not sec:
            continue
        if count_tokens(sec) <= max_tokens:
            chunks.append({"id": f"{doc_id}__rec_{idx}", "doc_id": doc_id, "text": sec, "code_ratio": compute_code_ratio(sec)})
            idx += 1
        else:
            buf = ""
            for p in sec.split("\n\n"):
                cand = f"{buf}\n\n{p}".strip() if buf else p
                if count_tokens(cand) <= max_tokens:
                    buf = cand
                else:
                    if buf:
                        chunks.append({"id": f"{doc_id}__rec_{idx}", "doc_id": doc_id, "text": buf, "code_ratio": compute_code_ratio(buf)})
                        idx += 1
                    buf = p if count_tokens(p) <= max_tokens else slice_tokens(p, max_tokens)
            if buf:
                chunks.append({"id": f"{doc_id}__rec_{idx}", "doc_id": doc_id, "text": buf, "code_ratio": compute_code_ratio(buf)})
                idx += 1
    return chunks


def chunk_ast_aware_contextual(text: str, doc_id: str, max_tokens: int = 640) -> list[dict]:
    heading_stack, blocks, buf, in_code = [], [], [], False

    def flush():
        nonlocal buf
        c = "\n".join(buf).strip()
        if c:
            blocks.append((" > ".join(heading_stack) if heading_stack else doc_id, c))
        buf = []

    for line in text.splitlines():
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            buf.append(line)
        elif not in_code and re.match(r"^#{1,4}\s+", s):
            flush()
            lvl = len(s.split(" ")[0])
            heading_stack = heading_stack[: lvl - 1] + [s.lstrip("#").strip()]
            buf.append(line)
        else:
            buf.append(line)
    flush()

    chunks = []
    for idx, (ctx, content) in enumerate(blocks):
        header = f"> [Ngữ cảnh: {ctx}]\n\n"
        if count_tokens(header + content) <= max_tokens:
            chunks.append({"id": f"{doc_id}__ast_{idx}", "doc_id": doc_id, "text": header + content, "code_ratio": compute_code_ratio(content)})
        else:
            cur, sub = "", 0
            for part in re.split(r"(?ms)(```.*?```)", content):
                if not part.strip():
                    continue
                cand = f"{cur}\n\n{part}".strip() if cur else part
                if count_tokens(header + cand) <= max_tokens:
                    cur = cand
                else:
                    if cur:
                        chunks.append({"id": f"{doc_id}__ast_{idx}_{sub}", "doc_id": doc_id, "text": header + cur, "code_ratio": compute_code_ratio(cur)})
                        sub += 1
                    cur = part
            if cur:
                chunks.append({"id": f"{doc_id}__ast_{idx}_{sub}", "doc_id": doc_id, "text": header + cur, "code_ratio": compute_code_ratio(cur)})
    return chunks


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    md_files = sorted(
        Path(root) / fn
        for root, _, files in os.walk("/kaggle/input", followlinks=True)
        for fn in files
        if fn.endswith(".md")
    )
    print(f"Found {len(md_files)} MD files.")
    assert len(md_files) > 0, f"Chua tim thay file .md! Hay kiem tra da Add Input dataset 'ai-coding-tutor-cleaned-md' chua. Input dirs: {list(Path('/kaggle/input').iterdir())}"
    strategies = {"1_Fixed_500": chunk_fixed_tokens, "2_Recursive_MD": chunk_recursive_markdown, "3_AST_Contextual": chunk_ast_aware_contextual}
    audit = {}
    for name, fn in strategies.items():
        chunks = [c for f in md_files for c in fn(f.read_text(encoding="utf-8", errors="ignore"), f.stem)]
        (OUT_DIR / f"chunks_{name}.json").write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")
        toks = [count_tokens(c["text"]) for c in chunks]
        unclosed = sum(1 for c in chunks if len(re.findall(r"(?m)^```", c["text"])) % 2 != 0)
        audit[name] = {"total_chunks": len(chunks), "mean_tokens": round(float(np.mean(toks)), 2), "unclosed_code_pct": round(100.0 * unclosed / max(1, len(chunks)), 2)}
    (OUT_DIR / "stage1_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Stage 1 DONE:", json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
