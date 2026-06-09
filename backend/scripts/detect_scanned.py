from __future__ import annotations

import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from rag.loaders import iter_data_files

SCAN_TEXT_THRESHOLD = 200
SAMPLE_PAGES = 3


def is_scanned_pdf(filepath: Path, threshold: int = SCAN_TEXT_THRESHOLD) -> dict:
    try:
        from pdfminer.high_level import extract_text
    except ImportError:
        return {"file": filepath.name, "status": "err", "reason": "pdfminer 未装"}

    t0 = time.time()
    try:
        text = extract_text(str(filepath), maxpages=SAMPLE_PAGES)
    except Exception as e:
        return {
            "file": filepath.name,
            "status": "err",
            "reason": f"{type(e).__name__}: {e}",
        }
    elapsed = time.time() - t0

    n_chars = len((text or "").strip())
    return {
        "file": filepath.name,
        "size": filepath.stat().st_size,
        "extracted_chars": n_chars,
        "elapsed": round(elapsed, 2),
        "status": "scanned" if n_chars < threshold else "text",
        "threshold": threshold,
        "sample_pages": SAMPLE_PAGES,
    }


def main():
    data_dir = PROJECT_ROOT.parent / "data"
    print(f">>> 扫描: {data_dir}")
    pdfs = [p for p in iter_data_files(data_dir) if p.suffix.lower() == ".pdf"]
    print(f">>> 找到 {len(pdfs)} 个 PDF\n")

    results = []
    for i, p in enumerate(pdfs, 1):
        r = is_scanned_pdf(p)
        results.append(r)
        print(
            f"  [{i:>2}/{len(pdfs)}] {r['file'][:60]:<60}  "
            f"chars={r.get('extracted_chars', '?'):>6}  → {r['status']}"
        )

    text_n = sum(1 for r in results if r["status"] == "text")
    scan_n = sum(1 for r in results if r["status"] == "scanned")
    err_n = sum(1 for r in results if r["status"] == "err")

    print()
    print("=" * 60)
    print(f">>> 总计: {len(pdfs)} 个 PDF")
    print(f"    文本版（可解析）: {text_n}")
    print(f"    扫描版（需 OCR）: {scan_n}")
    print(f"    错误          : {err_n}")
    print("=" * 60)

    if scan_n:
        print("\n扫描版清单（需后续 OCR 处理）:")
        for r in results:
            if r["status"] == "scanned":
                print(f"  - {r['file']}")

    out_json = PROJECT_ROOT / "backend" / "scanned_report.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n详细报告: {out_json}")


if __name__ == "__main__":
    main()
