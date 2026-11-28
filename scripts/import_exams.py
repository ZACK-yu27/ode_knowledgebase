#!/usr/bin/env python
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.config import MANIFEST_PATH, PAGES_JSONL_PATH  # noqa: E402
from rag.exam_corpus import (  # noqa: E402
    import_exam_sources,
    merge_exam_documents,
    write_corpus_metadata,
)

sys.stdout.reconfigure(encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="导入并恢复三套微分方程往年真题")
    parser.add_argument("--official-2019", type=Path)
    parser.add_argument("--recall-2025", type=Path)
    parser.add_argument("--handwritten-image", type=Path)
    parser.add_argument("--reuse", action="store_true", help="复用已登记原件并幂等重建")
    args = parser.parse_args()
    paths = [args.official_2019, args.recall_2025, args.handwritten_image]
    if not args.reuse and not all(paths):
        parser.error("首次导入必须提供 --official-2019、--recall-2025、--handwritten-image")
    if args.reuse and any(paths):
        parser.error("--reuse 不接受原件路径")
    if not MANIFEST_PATH.exists() or not PAGES_JSONL_PATH.exists():
        raise SystemExit("请先恢复原有 17 份课程语料")
    base_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    base_pages = [json.loads(line) for line in PAGES_JSONL_PATH.read_text(encoding="utf-8").split("\n") if line.strip()]
    if not args.reuse:
        import_exam_sources(*paths)
    manifest, pages = merge_exam_documents(base_manifest, base_pages)
    coverage = write_corpus_metadata(manifest, pages)
    print(json.dumps(coverage, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
