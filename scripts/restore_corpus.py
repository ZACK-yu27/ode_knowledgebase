#!/usr/bin/env python
import argparse
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.config import (  # noqa: E402
    CORPUS_DIR,
    KB_NAME,
    MANIFEST_PATH,
    PAGE_DIR,
    PAGES_JSONL_PATH,
    PDF_DIR,
    COVERAGE_PATH,
    ensure_dirs,
)
from rag.ima import find_knowledge_base, list_knowledge, media_info  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")


def safe_name(value):
    return re.sub(r'[\\/:*?"<>|]+', "_", value).strip()


def natural_number(value, prefix):
    match = re.search(rf"{prefix}(\d+)", value, re.I)
    return int(match.group(1)) if match else 10**9


def collect_documents(kb_id):
    root_items = list_knowledge(kb_id)
    folders = {
        item["title"]: item["media_id"]
        for item in root_items
        if item.get("media_type") == 99 and item.get("title") in {"课件", "讲义"}
    }
    if set(folders) != {"课件", "讲义"}:
        raise RuntimeError(f"知识库目录结构不符合预期: {sorted(folders)}")

    documents = []
    for item in root_items:
        if item.get("media_type") == 1:
            documents.append({"source": "教材", "title": item["title"], "media_id": item["media_id"]})
    for source in ["课件", "讲义"]:
        for item in list_knowledge(kb_id, folders[source]):
            if item.get("media_type") == 1:
                documents.append({"source": source, "title": item["title"], "media_id": item["media_id"]})

    def sort_key(doc):
        source_order = {"教材": 0, "课件": 1, "讲义": 2}[doc["source"]]
        if doc["source"] == "课件":
            return source_order, natural_number(doc["title"], "ode")
        if doc["source"] == "讲义":
            return source_order, natural_number(doc["title"], "chap")
        return source_order, 0

    documents.sort(key=sort_key)
    if len(documents) != 17:
        raise RuntimeError(f"预期 17 份文档，实际 {len(documents)} 份")
    return documents


def download_pdf(info, target):
    request = urllib.request.Request(info["url"], headers=info.get("headers") or {})
    with urllib.request.urlopen(request, timeout=180) as response:
        data = response.read()
    if not data.startswith(b"%PDF"):
        raise RuntimeError(f"下载结果不是 PDF: {target.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return data


def main():
    parser = argparse.ArgumentParser(description="从 IMA 恢复微分方程课程原始 PDF 与逐页文本")
    parser.add_argument("--reuse", action="store_true", help="复用已经存在的 PDF，只重建逐页文本")
    args = parser.parse_args()

    ensure_dirs()
    kb = find_knowledge_base(KB_NAME)
    kb_id = kb.get("kb_id") or kb.get("id")
    if not kb_id:
        raise RuntimeError(f"知识库响应缺少 ID: {kb}")
    documents = collect_documents(kb_id)

    manifest = []
    page_records = []
    for doc_id, document in enumerate(documents, 1):
        title = document["title"]
        filename = f"{doc_id:02d}_{safe_name(Path(title).stem)}.pdf"
        pdf_path = PDF_DIR / filename
        print(f"[{doc_id:02d}/17] {document['source']} / {title}", flush=True)
        if args.reuse and pdf_path.exists():
            raw = pdf_path.read_bytes()
        else:
            raw = download_pdf(media_info(document["media_id"]), pdf_path)

        doc = fitz.open(stream=raw, filetype="pdf")
        if len(doc) == 0:
            raise RuntimeError(f"PDF 无页面: {title}")
        page_rows = []
        for page_number, page in enumerate(doc, 1):
            text = page.get_text("text", sort=True)
            row = {
                "doc_id": doc_id,
                "source": document["source"],
                "title": title,
                "page": page_number,
                "text": text,
                "character_count": len(text),
                "has_text": bool(text.strip()),
            }
            page_rows.append(row)
            page_records.append(row)

        page_file = PAGE_DIR / f"{doc_id:02d}.json"
        page_file.write_text(json.dumps(page_rows, ensure_ascii=False, indent=1), encoding="utf-8")
        manifest.append(
            {
                "doc_id": doc_id,
                "source": document["source"],
                "title": title,
                "pdf": str(pdf_path.relative_to(ROOT)).replace("\\", "/"),
                "pages": len(doc),
                "text_pages": sum(1 for row in page_rows if row["has_text"]),
                "no_text_pages": sum(1 for row in page_rows if not row["has_text"]),
                "characters": sum(row["character_count"] for row in page_rows),
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "ima_media_id": document["media_id"],
            }
        )
        print(
            f"    pages={len(doc)} text_pages={manifest[-1]['text_pages']} "
            f"no_text={manifest[-1]['no_text_pages']} chars={manifest[-1]['characters']}",
            flush=True,
        )

    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    with PAGES_JSONL_PATH.open("w", encoding="utf-8") as handle:
        for row in page_records:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    coverage = {
        "documents": len(manifest),
        "pages": sum(doc["pages"] for doc in manifest),
        "text_pages": sum(doc["text_pages"] for doc in manifest),
        "no_text_pages": sum(doc["no_text_pages"] for doc in manifest),
        "by_source": {
            source: {
                "documents": sum(1 for doc in manifest if doc["source"] == source),
                "pages": sum(doc["pages"] for doc in manifest if doc["source"] == source),
            }
            for source in ["教材", "课件", "讲义"]
        },
    }
    COVERAGE_PATH.write_text(json.dumps(coverage, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(coverage, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
