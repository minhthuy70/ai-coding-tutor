# -*- coding: utf-8 -*-
"""
JSON-based Structural Chunking Engine (reads MinerU structured_content.json directly).
Advantages over Markdown Regex chunking:
  - Drops noise blocks (header, footer, page_number, page_footnote, aside_text) by type
  - Tracks exact page numbers (page_start, page_end) per chunk
  - Preserves atomic code/table/equation blocks without Regex boundary guessing
"""

import json
import sys
from pathlib import Path
import tiktoken

PREPROC_DIR = Path(__file__).resolve().parent.parent / "preprocessing"
sys.path.insert(0, str(PREPROC_DIR))
from clean_markdown import clean_markdown_text

MINERU_DIR = Path(r"d:\GITHUB\ai-coding-tutor\data\03_parser_outputs\mineru")
OUT_PATH = Path(r"d:\GITHUB\ai-coding-tutor\data\06_rag_dataset\chunks\all_chunks_json.json")

NOISE_TYPES = {"page_number", "header", "footer", "page_footnote", "aside_text", "index"}
HEADING_TYPES = {"doc_title", "paragraph_title"}
MAX_TOKENS = 750
EFFECTIVE_BODY_TOKENS = 640
ENC = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(ENC.encode(text, disallowed_special=()))


def format_block(block: dict) -> str:
    btype = block.get("type", "text")
    content = str(block.get("content") or block.get("text") or "").strip()
    if not content:
        return ""
    if btype == "code":
        return f"```python\n{content}\n```"
    if btype in HEADING_TYPES:
        lvl = min(4, max(1, int(block.get("level") or 2)))
        return f"{'#' * lvl} {content}"
    return content


def chunk_structured_json(json_path: Path) -> list[dict]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    doc_name = json_path.parent.name
    rel_parts = json_path.relative_to(MINERU_DIR).parts
    language = "vi" if "vi" in rel_parts else "en"
    topic = rel_parts[0] if rel_parts else "general"

    heading_stack: list[str] = []
    chunks: list[dict] = []
    buf_texts: list[str] = []
    buf_pages: list[int] = []
    buf_has_code = False

    def flush():
        nonlocal buf_texts, buf_pages, buf_has_code
        raw_body = "\n\n".join(buf_texts).strip()
        if not raw_body:
            buf_texts, buf_pages, buf_has_code = [], [], False
            return
        body, _ = clean_markdown_text(raw_body)
        body = body.strip()
        if not body:
            buf_texts, buf_pages, buf_has_code = [], [], False
            return
        ctx = " > ".join(heading_stack) if heading_stack else doc_name
        ctx, _ = clean_markdown_text(ctx)
        full_text = f"> [Ngữ cảnh: {ctx.strip()}]\n\n{body}"
        p_start = min(buf_pages) + 1 if buf_pages else 1
        p_end = max(buf_pages) + 1 if buf_pages else 1
        cid = f"{doc_name}_json_{len(chunks):04d}"
        chunks.append({
            "id": cid,
            "chunk_id": cid,
            "text": full_text,
            "source": f"{doc_name}.md",
            "language": language,
            "topic": topic,
            "section_title": heading_stack[-1] if heading_stack else doc_name,
            "has_code": buf_has_code,
            "token_count": count_tokens(full_text),
            "metadata": {
                "doc_name": doc_name,
                "section_path": ctx,
                "page_start": p_start,
                "page_end": p_end,
                "chunk_source": "structured_content.json",
            },
        })
        buf_texts, buf_pages, buf_has_code = [], [], False

    for page in data.get("pages", []):
        p_idx = int(page.get("page_idx", 0))
        for blk in page.get("blocks", []):
            btype = blk.get("type", "text")
            if btype in NOISE_TYPES:
                continue
            formatted = format_block(blk)
            if not formatted:
                continue
            if btype in HEADING_TYPES:
                flush()
                lvl = min(4, max(1, int(blk.get("level") or 2)))
                title = str(blk.get("content") or "").strip()
                heading_stack = heading_stack[: lvl - 1] + [title]
                buf_texts.append(formatted)
                buf_pages.append(p_idx)
                continue

            candidate = "\n\n".join(buf_texts + [formatted])
            if count_tokens(candidate) <= EFFECTIVE_BODY_TOKENS or not buf_texts:
                buf_texts.append(formatted)
                buf_pages.append(p_idx)
                if btype == "code":
                    buf_has_code = True
            else:
                flush()
                buf_texts.append(formatted)
                buf_pages.append(p_idx)
                buf_has_code = (btype == "code")

    flush()
    return chunks


def main():
    json_files = sorted(MINERU_DIR.rglob("structured_content.json"))
    print(f"Found {len(json_files)} structured_content.json files.")
    all_chunks = []
    for jf in json_files:
        all_chunks.extend(chunk_structured_json(jf))
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(all_chunks, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(all_chunks)} JSON-based chunks -> {OUT_PATH}")


if __name__ == "__main__":
    main()
