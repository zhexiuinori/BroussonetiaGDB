"""对单文件跑一遍 loaders，输出前 3 chunk 详情 + 总览统计 + 落盘 JSON。"""
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path("/home/Hanying/Genebrowse/testGenebrowse/RAG前后端")
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from rag.loaders import load_file

TARGET = (
    PROJECT_ROOT
    / "data"
    / "papers"
    / "Xu 等 - 2019 - New insight into the molecular basis of cadmium stress responses of wild paper mulberry plant by tra.pdf"
)
OUT_JSON = PROJECT_ROOT / "backend" / "debug_output_xu2019.json"


def truncate(text: str, n: int = 200) -> str:
    return text if len(text) <= n else text[:n] + f"...[+{len(text)-n} chars]"


def main():
    if not TARGET.exists():
        print(f"FILE NOT FOUND: {TARGET}")
        sys.exit(1)

    print(f"target file: {TARGET.name}")
    print(f"file size : {TARGET.stat().st_size:,} bytes")
    print("-" * 70)

    t0 = time.time()
    chunks = load_file(TARGET)
    elapsed = time.time() - t0

    print(f"\nparse+chunk done in {elapsed:.2f}s")
    print(f"total chunks: {len(chunks)}")

    if not chunks:
        print("NO CHUNKS PRODUCED")
        return

    lengths = [len(c["content"]) for c in chunks]
    print(f"chunk length: min={min(lengths)}  max={max(lengths)}  avg={sum(lengths)/len(lengths):.0f}")
    print(f"total chars : {sum(lengths):,}")

    over_limit = [c for c in chunks if len(c["content"]) > 500]
    print(f"chunks > 500 chars (设置上限): {len(over_limit)} / {len(chunks)}")

    print("\n" + "=" * 70)
    print(f"前 3 chunk 详情")
    print("=" * 70)
    for i, c in enumerate(chunks[:3]):
        print(f"\n--- chunk #{i} (len={len(c['content'])}) ---")
        print("metadata:", json.dumps(c["metadata"], ensure_ascii=False, indent=2))
        print("content preview:")
        print(truncate(c["content"], 400))

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(
            {
                "file": str(TARGET),
                "file_size": TARGET.stat().st_size,
                "elapsed_sec": round(elapsed, 2),
                "total_chunks": len(chunks),
                "length_stats": {
                    "min": min(lengths),
                    "max": max(lengths),
                    "avg": round(sum(lengths) / len(lengths), 1),
                    "total_chars": sum(lengths),
                },
                "over_500_count": len(over_limit),
                "chunks": chunks,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"\n落盘到: {OUT_JSON}")


if __name__ == "__main__":
    main()
