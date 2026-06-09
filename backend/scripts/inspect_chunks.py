from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config import settings
from rag.vectorstore import (
    get_collection,
    get_collection_count,
    list_distinct_metadata,
    fetch_by_metadata,
)


def truncate(s: str, n: int = 300) -> str:
    return s if len(s) <= n else s[:n] + f"...[+{len(s)-n} chars]"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", help="按 source 文件名过滤")
    parser.add_argument("--type", help="按 type 过滤 (paper/knowledge/manual/...)")
    parser.add_argument("--language", help="按 language 过滤 (en/zh)")
    parser.add_argument("--sample", type=int, default=3, help="每个文件抽样几个 chunk")
    parser.add_argument("--preview-len", type=int, default=300, help="预览字符数")
    parser.add_argument("--no-preview", action="store_true", help="不打印 chunk 内容")
    parser.add_argument("--list-files", action="store_true", help="只列已入库文件清单")
    args = parser.parse_args()

    coll = get_collection()
    total = get_collection_count()
    print(f">>> 库内总 chunks: {total}")

    if args.list_files:
        files = list_distinct_metadata("source")
        types = list_distinct_metadata("type")
        langs = list_distinct_metadata("language")
        print(f">>> 已入库 source 文件: {len(files)}")
        for f in files:
            print(f"  - {f}")
        print(f">>> type 分布: {types}")
        print(f">>> language 分布: {langs}")
        return

    where: dict = {}
    if args.file:
        where["source"] = args.file
    if args.type:
        where["type"] = args.type
    if args.language:
        where["language"] = args.language

    if where:
        rows = fetch_by_metadata(where, limit=1000)
    else:
        rows = []
        for sig in list_distinct_metadata("file_sig"):
            for r in fetch_by_metadata({"file_sig": sig}, limit=10000):
                rows.append(r)
                if len(rows) >= 1000:
                    break
            if len(rows) >= 1000:
                break

    print(f">>> 命中 {len(rows)} 条（受 limit=1000 影响）")

    by_file: dict[str, list[dict]] = {}
    for r in rows:
        md = r.get("metadata", {})
        src = md.get("source", "?")
        by_file.setdefault(src, []).append(r)

    for src in sorted(by_file.keys()):
        items = by_file[src]
        sample = items[: args.sample]
        type_val = items[0].get("metadata", {}).get("type", "?")
        lang = items[0].get("metadata", {}).get("language", "?")
        page = items[0].get("metadata", {}).get("page_num", "-")
        print()
        print("=" * 70)
        print(f"FILE : {src}    type={type_val}  language={lang}  first_page={page}")
        print(f"      matched={len(items)} chunks  showing first {len(sample)}")
        print("=" * 70)
        for i, r in enumerate(sample, 1):
            md = r.get("metadata", {})
            print(f"\n--- chunk[{i}] id={r['id']}  char_len={md.get('char_len')} ---")
            print(f"  page_num    : {md.get('page_num')}")
            print(f"  chunk_method: {md.get('chunk_method')}")
            print(f"  element_types: {md.get('element_types')}")
            print(f"  section     : {md.get('section')}")
            print(f"  entities    : {md.get('entities')}")
            print(f"  file_sig    : {md.get('file_sig')}")
            if not args.no_preview:
                coll_data = coll.get(ids=[r["id"]], include=["documents"])
                if coll_data.get("documents"):
                    print(f"  content     :\n{truncate(coll_data['documents'][0], args.preview_len)}")


if __name__ == "__main__":
    main()
