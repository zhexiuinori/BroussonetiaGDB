from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config import settings
from rag.loaders import (
    iter_data_files,
    load_file,
    file_signature,
    LOADERS,
)
from rag.vectorstore import (
    upsert_documents,
    delete_by_ids,
    delete_by_metadata,
    fetch_by_metadata,
    list_distinct_metadata,
    get_collection_count,
    reset_collection,
)


DATA_DIR = PROJECT_ROOT.parent / "data"
BATCH_SIZE = 50


def collect_existing_file_sigs() -> dict[str, str]:
    sig_to_ids: dict[str, list[str]] = {}
    for sig in list_distinct_metadata("file_sig"):
        rows = fetch_by_metadata({"file_sig": sig})
        sig_to_ids[sig] = [r["id"] for r in rows]
    return sig_to_ids


def collect_existing_filepaths() -> set[str]:
    return set(list_distinct_metadata("filepath"))


def clean_orphans(current_filepaths: set[str], dry_run: bool = False) -> int:
    existing = collect_existing_filepaths()
    orphans = existing - current_filepaths
    if not orphans:
        return 0
    print(f"  发现孤儿 chunks: {len(orphans)} 个文件已不在 data/ 目录")
    for fp in sorted(orphans):
        print(f"    - {fp}")
    if not dry_run:
        total = 0
        for fp in orphans:
            delete_by_metadata({"filepath": fp})
            total += 1
        print(f"  已清理 {total} 个孤儿文件的所有 chunks")
    return len(orphans)


def process_file(
    filepath: Path,
    existing_sigs: dict[str, list[str]],
    dry_run: bool = False,
) -> dict:
    sig = file_signature(filepath)
    if sig in existing_sigs:
        return {
            "file": str(filepath),
            "status": "skipped",
            "reason": "file_sig 未变",
            "chunks": len(existing_sigs[sig]),
        }

    t0 = time.time()
    try:
        chunks = load_file(filepath)
    except Exception as e:
        return {
            "file": str(filepath),
            "status": "error",
            "reason": f"{type(e).__name__}: {e}",
            "chunks": 0,
        }
    elapsed = time.time() - t0

    if not chunks:
        return {
            "file": str(filepath),
            "status": "empty",
            "reason": "未提取到内容（可能扫描版）",
            "chunks": 0,
            "elapsed": round(elapsed, 2),
        }

    if sig in existing_sigs:
        delete_by_ids(existing_sigs[sig])

    documents = []
    metadatas = []
    ids = []
    for c in chunks:
        c["metadata"]["file_sig"] = sig
        documents.append(c["content"])
        metadatas.append(c["metadata"])
        ids.append(c["id"])

    if not dry_run:
        for i in range(0, len(documents), BATCH_SIZE):
            upsert_documents(
                documents=documents[i : i + BATCH_SIZE],
                metadatas=metadatas[i : i + BATCH_SIZE],
                ids=ids[i : i + BATCH_SIZE],
            )

    return {
        "file": filepath.name,
        "status": "ingested" if not dry_run else "dry_run",
        "chunks": len(chunks),
        "elapsed": round(elapsed, 2),
        "size": filepath.stat().st_size,
    }


def ingest_all(reset: bool = False, dry_run: bool = False, data_dir: Path | None = None):
    data_dir = data_dir or DATA_DIR
    if not data_dir.exists():
        print(f"data 目录不存在: {data_dir}")
        return

    if reset:
        print(">>> 重置向量数据库 (--reset)")
        reset_collection()

    print(f">>> 扫描目录: {data_dir}")
    files = list(iter_data_files(data_dir))
    print(f"    发现 {len(files)} 个可解析文件")

    by_ext: dict[str, int] = {}
    for p in files:
        by_ext[p.suffix.lower()] = by_ext.get(p.suffix.lower(), 0) + 1
    for ext, n in sorted(by_ext.items()):
        print(f"      {ext}: {n}")

    print()
    print(">>> 读取已入库文件签名")
    existing_sigs = {} if reset else collect_existing_file_sigs()
    print(f"    已入库 file_sig 数: {len(existing_sigs)}")

    current_filepaths = {str(p.absolute()) for p in files}
    print()
    print(">>> 清理孤儿 chunks（文件已删除/改名）")
    orphan_n = clean_orphans(current_filepaths, dry_run=dry_run)
    print()

    print(">>> 增量入库")
    results = []
    for i, fp in enumerate(files, 1):
        res = process_file(fp, existing_sigs, dry_run=dry_run)
        results.append(res)
        if res["status"] == "ingested" or res["status"] == "dry_run":
            print(
                f"  [{i:>2}/{len(files)}] {res['file'][:60]:<60}  "
                f"chunks={res['chunks']:>3}  {res['elapsed']}s"
            )
        elif res["status"] == "skipped":
            print(f"  [{i:>2}/{len(files)}] {res['file'][:60]:<60}  SKIP ({res['reason']})")
        elif res["status"] == "empty":
            print(f"  [{i:>2}/{len(files)}] {res['file'][:60]:<60}  EMPTY ({res['reason']})")
        elif res["status"] == "error":
            print(f"  [{i:>2}/{len(files)}] {res['file'][:60]:<60}  ERR  ({res['reason']})")

    print()
    print("=" * 60)
    print(">>> 入库汇总")
    print(f"    总文件数      : {len(files)}")
    print(f"    新增/重入库   : {sum(1 for r in results if r['status'] in ('ingested', 'dry_run'))}")
    print(f"    跳过（无变化）: {sum(1 for r in results if r['status'] == 'skipped')}")
    print(f"    空内容        : {sum(1 for r in results if r['status'] == 'empty')}")
    print(f"    错误          : {sum(1 for r in results if r['status'] == 'error')}")
    print(f"    孤儿清理      : {orphan_n}")
    new_chunks = sum(r["chunks"] for r in results if r["status"] in ("ingested", "dry_run"))
    print(f"    本次新增 chunks: {new_chunks}")

    if not dry_run:
        total = get_collection_count()
        print(f"    库内总 chunks  : {total}")
        try:
            from rag import bm25_store
            bm25_store.invalidate()
            print(f"    BM25 索引缓存已失效 (下次检索时重建)")
        except Exception as e:
            print(f"    BM25 invalidate 失败 (不影响向量库): {e}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="重置向量库后全量入库")
    parser.add_argument("--dry-run", action="store_true", help="只解析不入库")
    args = parser.parse_args()
    ingest_all(reset=args.reset, dry_run=args.dry_run)
