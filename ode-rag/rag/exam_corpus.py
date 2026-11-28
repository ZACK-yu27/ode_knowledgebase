import hashlib
import json
import shutil
from pathlib import Path

import fitz

from .config import (
    COVERAGE_PATH,
    EXAM_ORIGINAL_DIR,
    EXAM_SOURCES_PATH,
    MANIFEST_PATH,
    PAGE_DIR,
    PAGES_JSONL_PATH,
    PDF_DIR,
    ROOT,
    ensure_dirs,
)

EXAM_SPECS = [
    {
        "paper_id": "PE2019",
        "doc_id": 18,
        "title": "19岭南学院微分方程.pdf",
        "original_name": "18_19岭南学院微分方程.pdf",
        "derived_name": "18_19岭南学院微分方程.pdf",
        "provenance": "official_paper",
        "notes": "2019–2020 学年第 1 学期岭南学院 A 卷；闭卷，100 分，120 分钟。",
    },
    {
        "paper_id": "PE2025R",
        "doc_id": 19,
        "title": "23级常微分方程期末考试题回忆版.pdf",
        "original_name": "19_23级常微分方程期末考试题回忆版.pdf",
        "derived_name": "19_23级常微分方程期末考试题回忆版.pdf",
        "provenance": "recall",
        "notes": "文件标注 2025-01-14；回忆版，不是官方原卷。",
    },
    {
        "paper_id": "PEUND01",
        "doc_id": 20,
        "title": "图片 1（手写真题，年份待核）.pdf",
        "original_name": "20_cc4471bbd7da4370c2815e5f4c0c24a9.jpg",
        "derived_name": "20_handwritten_exam_undated.pdf",
        "provenance": "handwritten_recall",
        "notes": "原始 JPG 保持不变；此 PDF 仅为本地原页预览派生件，年份、总分和时长未知。",
    },
]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def relative(path):
    return str(path.relative_to(ROOT)).replace("\\", "/")


def validate_original(path, suffix):
    if not path.exists():
        raise FileNotFoundError(f"真题原件不存在: {path}")
    raw = path.read_bytes()
    if suffix == ".pdf" and not raw.startswith(b"%PDF"):
        raise ValueError(f"不是有效 PDF: {path}")
    if suffix == ".jpg" and not raw.startswith(b"\xff\xd8"):
        raise ValueError(f"不是有效 JPEG: {path}")
    return raw


def write_registry(specs):
    EXAM_SOURCES_PATH.parent.mkdir(parents=True, exist_ok=True)
    EXAM_SOURCES_PATH.write_text(json.dumps(specs, ensure_ascii=False, indent=2), encoding="utf-8")


def import_exam_sources(official_2019: Path, recall_2025: Path, handwritten_image: Path) -> list[dict]:
    ensure_dirs()
    sources = [Path(official_2019), Path(recall_2025), Path(handwritten_image)]
    suffixes = [".pdf", ".pdf", ".jpg"]
    registry = []
    for spec, source, suffix in zip(EXAM_SPECS, sources, suffixes):
        raw = validate_original(source, suffix)
        original = EXAM_ORIGINAL_DIR / spec["original_name"]
        if original.exists() and original.read_bytes() != raw:
            raise ValueError(f"已登记原件与本次输入不同，未覆盖: {original.name}")
        if source.resolve() != original.resolve():
            shutil.copyfile(source, original)
        record = {
            key: spec[key]
            for key in ["paper_id", "doc_id", "title", "provenance", "notes"]
        }
        record.update(
            {
                "original_file": relative(original),
                "derived_pdf": relative(PDF_DIR / spec["derived_name"]),
                "original_bytes": len(raw),
                "sha256": sha256(raw),
                "status": "active",
            }
        )
        registry.append(record)
    write_registry(registry)
    return restore_exam_sources()


def restore_exam_sources() -> list[dict]:
    ensure_dirs()
    if not EXAM_SOURCES_PATH.exists():
        raise FileNotFoundError("真题登记不存在，请先运行 scripts/import_exams.py")
    registry = json.loads(EXAM_SOURCES_PATH.read_text(encoding="utf-8"))
    if [row.get("doc_id") for row in registry] != [18, 19, 20]:
        raise ValueError("真题登记必须依次包含 doc_id 18、19、20")
    documents = []
    for row in registry:
        original = ROOT / row["original_file"]
        raw = original.read_bytes()
        if sha256(raw) != row["sha256"]:
            raise ValueError(f"真题原件哈希不一致: {original.name}")
        derived = ROOT / row["derived_pdf"]
        if not derived.exists():
            if original.suffix.lower() == ".pdf":
                shutil.copyfile(original, derived)
            else:
                image = fitz.open(stream=raw, filetype="jpg")
                derived.write_bytes(image.convert_to_pdf())
                image.close()
        pdf = fitz.open(str(derived))
        if len(pdf) == 0:
            raise ValueError(f"真题 PDF 无页面: {derived.name}")
        page_rows = []
        for page_number, page in enumerate(pdf, 1):
            text = page.get_text("text", sort=True)
            page_rows.append(
                {
                    "doc_id": row["doc_id"],
                    "source": "往年真题",
                    "title": row["title"],
                    "page": page_number,
                    "text": text,
                    "character_count": len(text),
                    "has_text": bool(text.strip()),
                }
            )
        page_file = PAGE_DIR / f"{row['doc_id']:02d}.json"
        page_file.write_text(json.dumps(page_rows, ensure_ascii=False, indent=1), encoding="utf-8")
        documents.append(
            {
                "doc_id": row["doc_id"],
                "paper_id": row["paper_id"],
                "source": "往年真题",
                "title": row["title"],
                "pdf": row["derived_pdf"],
                "original_file": row["original_file"],
                "provenance": row["provenance"],
                "pages": len(pdf),
                "text_pages": sum(item["has_text"] for item in page_rows),
                "no_text_pages": sum(not item["has_text"] for item in page_rows),
                "characters": sum(item["character_count"] for item in page_rows),
                "bytes": derived.stat().st_size,
                "sha256": sha256(derived.read_bytes()),
                "original_sha256": row["sha256"],
            }
        )
        pdf.close()
    return documents


def merge_exam_documents(base_manifest: list[dict], base_pages: list[dict]) -> tuple[list[dict], list[dict]]:
    exam_docs = restore_exam_sources()
    exam_ids = {doc["doc_id"] for doc in exam_docs}
    manifest = [doc for doc in base_manifest if doc["doc_id"] not in exam_ids] + exam_docs
    pages = [row for row in base_pages if row["doc_id"] not in exam_ids]
    for doc in exam_docs:
        page_file = PAGE_DIR / f"{doc['doc_id']:02d}.json"
        pages.extend(json.loads(page_file.read_text(encoding="utf-8")))
    manifest.sort(key=lambda doc: doc["doc_id"])
    pages.sort(key=lambda row: (row["doc_id"], row["page"]))
    return manifest, pages


def write_corpus_metadata(manifest, page_records):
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
            for source in ["教材", "课件", "讲义", "往年真题"]
        },
    }
    COVERAGE_PATH.write_text(json.dumps(coverage, ensure_ascii=False, indent=2), encoding="utf-8")
    return coverage
