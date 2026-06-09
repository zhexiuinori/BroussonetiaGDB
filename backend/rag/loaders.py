from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Iterator

import pandas as pd
from tabulate import tabulate
from unstructured.partition.docx import partition_docx
from unstructured.partition.html import partition_html
from unstructured.partition.pdf import partition_pdf

CHUNK_SIZE = 500
CHUNK_OVERLAP = 100
CHUNK_MIN = 50
CHUNK_MAX = 1500

SENT_SPLIT = re.compile(r"(?<=[。！？.!?\n])\s*")
GENE_SYMBOL_RE = re.compile(r"\b[A-Z][A-Za-z0-9]*\d+[A-Za-z0-9]*\b")
SPECIES_RE = re.compile(r"\b[A-Z][a-z]{2,}\s+[a-z]{3,}\b")

GENE_PROTECT_TAIL = r"(?<=[A-Za-z0-9])"


def detect_language(text: str) -> str:
    if not text or not text.strip():
        return "unknown"
    chinese_chars = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    non_space = sum(1 for c in text if c.strip())
    if non_space == 0:
        return "unknown"
    ratio = chinese_chars / non_space
    return "zh" if ratio > 0.3 else "en"


def extract_entities(text: str) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for m in GENE_SYMBOL_RE.finditer(text):
        tok = m.group(0)
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    for m in SPECIES_RE.finditer(text):
        tok = m.group(0)
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def compute_content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]


def make_chunk_id(filepath: str, chunk_index: int, content_hash: str) -> str:
    h = hashlib.md5()
    h.update(filepath.encode("utf-8"))
    h.update(str(chunk_index).encode("utf-8"))
    h.update(content_hash.encode("utf-8"))
    return h.hexdigest()[:16]


def split_text_by_chunksize(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
    min_size: int = CHUNK_MIN,
    max_size: int = CHUNK_MAX,
) -> list[str]:
    if not text or not text.strip():
        return []
    text = text.strip()
    if len(text) <= chunk_size:
        return [text] if len(text) >= min_size else []

    sents = [s.strip() for s in SENT_SPLIT.split(text) if s and s.strip()]
    if not sents:
        return _force_split(text, chunk_size, overlap, min_size)

    chunks: list[str] = []
    buf: list[str] = []
    buf_len = 0

    for sent in sents:
        if len(sent) > max_size:
            if buf:
                chunks.append("".join(buf))
                buf = []
                buf_len = 0
            chunks.extend(_force_split(sent, chunk_size, overlap, min_size))
            continue

        if buf_len + len(sent) > chunk_size and buf:
            chunks.append("".join(buf))
            tail = _take_tail(buf, overlap)
            buf = [tail] if tail else []
            buf_len = len(tail)

        buf.append(sent)
        buf_len += len(sent)

    if buf:
        chunks.append("".join(buf))

    return [c for c in chunks if len(c) >= min_size]


def _take_tail(buf: list[str], overlap: int) -> str:
    if not buf or overlap <= 0:
        return ""
    joined = "".join(buf)
    if len(joined) <= overlap:
        return joined
    return joined[-overlap:]


def _force_split(text: str, chunk_size: int, overlap: int, min_size: int) -> list[str]:
    out: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + chunk_size, n)
        piece = text[start:end]
        if len(piece) >= min_size:
            out.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return out


def _enrich(chunk: dict, filepath: Path, language: str, doc_type: str) -> dict:
    content = chunk["content"]
    h = compute_content_hash(content)
    chunk["id"] = None
    chunk["content_hash"] = h
    md = dict(chunk.get("metadata", {}))
    md["source"] = filepath.name
    md["filepath"] = str(filepath.absolute())
    md["language"] = language
    md["type"] = doc_type
    md["file_ext"] = filepath.suffix.lower()
    md["file_size"] = filepath.stat().st_size
    ents = extract_entities(content)
    # ChromaDB metadata 不允许 list/None 值，必须转成标量字符串
    md["entities"] = ",".join(ents) if ents else ""
    md["entity_count"] = len(ents)
    md["char_len"] = len(content)
    # 兜底清洗：把 None / list / dict 等非标量值统一转字符串
    chunk["metadata"] = _sanitize_metadata(md)
    return chunk


def _sanitize_metadata(md: dict) -> dict:
    """ChromaDB metadata 只接受 str/int/float/bool，其他全部转字符串。
    对 None 统一转空串，对 list/tuple/dict 拼接成字符串。"""
    out: dict = {}
    for k, v in md.items():
        if v is None:
            out[k] = ""
        elif isinstance(v, (str, int, float, bool)):
            out[k] = v
        elif isinstance(v, (list, tuple, set)):
            out[k] = ",".join(str(x) for x in v)
        elif isinstance(v, dict):
            out[k] = ";".join(f"{kk}={vv}" for kk, vv in v.items())
        else:
            out[k] = str(v)
    return out


def _post_split(merged_chunks: list[dict], filepath: Path) -> list[dict]:
    full_text = "\n".join(c["content"] for c in merged_chunks)
    language = detect_language(full_text)
    doc_type = _infer_doc_type(filepath)

    out: list[dict] = []
    for merged in merged_chunks:
        merged_md = merged.get("metadata", {})
        page_num = merged_md.get("page_num")
        chunk_method = merged_md.get("chunk_method", "unknown")
        element_types = merged_md.get("element_types")
        section = merged_md.get("section")

        for sub in split_text_by_chunksize(merged["content"]):
            sub_md = dict(merged_md)
            if page_num is not None:
                sub_md["page_num"] = page_num
            sub_md["chunk_method"] = chunk_method
            if element_types is not None:
                sub_md["element_types"] = element_types
            if section is not None:
                sub_md["section"] = section
            out.append({"content": sub, "metadata": sub_md})

    for i, c in enumerate(out):
        _enrich(c, filepath, language, doc_type)
        c["id"] = make_chunk_id(str(filepath.absolute()), i, c["content_hash"])

    return out


def load_pdf(filepath: str | Path) -> list[dict]:
    filepath = Path(filepath)
    elements = partition_pdf(
        filename=str(filepath),
        strategy="fast",
        include_page_breaks=True,
        languages=["chi_sim", "eng"],
    )

    page_buffer: dict[int, list[tuple[str, str]]] = {}
    current_page = 1
    for el in elements:
        el_type = type(el).__name__
        text = (getattr(el, "text", "") or "").strip()
        if el_type == "PageBreak":
            current_page += 1
            continue
        if not text:
            continue
        page_buffer.setdefault(current_page, []).append((el_type, text))

    merged: list[dict] = []
    for page_num in sorted(page_buffer.keys()):
        page_elements = page_buffer[page_num]
        merged_text = "\n\n".join(f"[{etype}] {text}" for etype, text in page_elements)
        merged.append(
            {
                "content": merged_text,
                "metadata": {
                    "page_num": page_num,
                    "chunk_method": "pdf_page_merge",
                    "element_types": [e[0] for e in page_elements],
                },
            }
        )

    return _post_split(merged, filepath)


def load_docx(filepath: str | Path) -> list[dict]:
    filepath = Path(filepath)
    elements = partition_docx(filename=str(filepath))

    page_buffer: dict[int, list[tuple[str, str]]] = {}
    for el in elements:
        el_type = type(el).__name__
        text = (getattr(el, "text", "") or "").strip()
        if not text:
            continue
        page = getattr(el.metadata, "page_number", 1) if el.metadata else 1
        page_buffer.setdefault(page, []).append((el_type, text))

    merged: list[dict] = []
    for page_num in sorted(page_buffer.keys()):
        page_elements = page_buffer[page_num]
        merged_text = "\n\n".join(f"[{etype}] {text}" for etype, text in page_elements)
        merged.append(
            {
                "content": merged_text,
                "metadata": {
                    "page_num": page_num,
                    "chunk_method": "docx_page_merge",
                    "element_types": [e[0] for e in page_elements],
                },
            }
        )

    return _post_split(merged, filepath)


def load_html(filepath: str | Path) -> list[dict]:
    filepath = Path(filepath)
    elements = partition_html(filename=str(filepath))

    raw_chunks: list[dict] = []
    for el in elements:
        el_type = type(el).__name__
        text = (getattr(el, "text", "") or "").strip()
        if not text:
            continue
        raw_chunks.append(
            {
                "content": text,
                "metadata": {
                    "chunk_method": "html_element",
                    "element_type": el_type,
                },
            }
        )

    return _post_split(raw_chunks, filepath)


def load_markdown(filepath: str | Path) -> list[dict]:
    filepath = Path(filepath)
    text = filepath.read_text(encoding="utf-8")

    sections: list[dict] = []
    current_section: list[str] = []
    current_title: str | None = None
    current_level: int = 0
    in_code = False

    def flush():
        nonlocal current_section, current_title, current_level
        body = "\n".join(current_section).strip()
        if body:
            sections.append(
                {
                    "content": body,
                    "metadata": {
                        "chunk_method": "markdown_section",
                        "section": current_title,
                        "section_level": current_level,
                    },
                }
            )
        current_section = []
        current_title = None
        current_level = 0

    for line in text.split("\n"):
        if line.strip().startswith("```"):
            in_code = not in_code
            current_section.append(line)
            continue

        m = re.match(r"^(#{1,6})\s+(.+?)$", line)
        if m and not in_code:
            flush()
            current_level = len(m.group(1))
            current_title = m.group(2).strip()
            current_section.append(line)
            continue

        current_section.append(line)

    flush()

    if not sections:
        sections.append(
            {
                "content": text,
                "metadata": {
                    "chunk_method": "markdown_whole",
                    "section": None,
                    "section_level": 0,
                },
            }
        )

    return _post_split(sections, filepath)


def load_csv(filepath: str | Path, sep: str = ",") -> list[dict]:
    filepath = Path(filepath)
    df = pd.read_csv(filepath, sep=sep).fillna("")

    raw_chunks: list[dict] = []

    for idx, row in df.iterrows():
        parts = [f"{col} {val}" for col, val in row.items()]
        summary = "，".join(parts) + "。"
        raw_chunks.append(
            {
                "content": summary,
                "metadata": {
                    "chunk_method": "csv_natural_language",
                    "row_index": int(idx) if not pd.isna(idx) else 0,
                    "columns": list(df.columns),
                },
            }
        )

    md_table = tabulate(df, headers="keys", tablefmt="github", showindex=False)
    raw_chunks.append(
        {
            "content": md_table,
            "metadata": {
                "chunk_method": "csv_table_markdown",
                "row_count": len(df),
                "columns": list(df.columns),
            },
        }
    )

    return _post_split(raw_chunks, filepath)


def load_tsv(filepath: str | Path) -> list[dict]:
    return load_csv(filepath, sep="\t")


def load_excel(filepath: str | Path) -> list[dict]:
    filepath = Path(filepath)
    df = pd.read_excel(filepath).fillna("")

    raw_chunks: list[dict] = []

    for idx, row in df.iterrows():
        parts = [f"{col} {val}" for col, val in row.items()]
        summary = "，".join(parts) + "。"
        raw_chunks.append(
            {
                "content": summary,
                "metadata": {
                    "chunk_method": "excel_natural_language",
                    "row_index": int(idx) if not pd.isna(idx) else 0,
                },
            }
        )

    md_table = tabulate(df, headers="keys", tablefmt="github", showindex=False)
    raw_chunks.append(
        {
            "content": md_table,
            "metadata": {
                "chunk_method": "excel_table_markdown",
                "row_count": len(df),
            },
        }
    )

    return _post_split(raw_chunks, filepath)


def load_txt(filepath: str | Path) -> list[dict]:
    filepath = Path(filepath)
    text = filepath.read_text(encoding="utf-8")
    return _post_split(
        [
            {
                "content": text,
                "metadata": {"chunk_method": "txt_whole"},
            }
        ],
        filepath,
    )


LOADERS = {
    ".pdf": load_pdf,
    ".docx": load_docx,
    ".doc": load_docx,
    ".html": load_html,
    ".htm": load_html,
    ".md": load_markdown,
    ".markdown": load_markdown,
    ".csv": load_csv,
    ".tsv": load_tsv,
    ".xlsx": load_excel,
    ".xls": load_excel,
    ".txt": load_txt,
}


def load_file(filepath: str | Path) -> list[dict]:
    filepath = Path(filepath)
    ext = filepath.suffix.lower()
    if ext not in LOADERS:
        raise ValueError(f"Unsupported file extension: {ext}")
    return LOADERS[ext](filepath)


def _infer_doc_type(filepath: Path) -> str:
    parts = filepath.parts
    if "papers" in parts:
        return "paper"
    if "manuals" in parts:
        return "manual"
    if "reports" in parts:
        return "report"
    if "sequencing" in parts:
        return "data"
    if "knowledge" in parts:
        return "knowledge"
    return "other"


def iter_data_files(data_dir: str | Path) -> Iterator[Path]:
    data_dir = Path(data_dir)
    if not data_dir.exists():
        return
    supported = set(LOADERS.keys())
    for path in sorted(data_dir.rglob("*")):
        if path.is_file() and path.suffix.lower() in supported:
            yield path


def file_signature(filepath: Path) -> str:
    st = filepath.stat()
    raw = f"{filepath.absolute()}|{st.st_mtime_ns}|{st.st_size}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()
