#!/usr/bin/env python
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.config import CHUNKS_PATH, ENTRIES_PATH, KNOWLEDGE_STATS_PATH, QUESTIONS_PATH, ensure_dirs  # noqa: E402
from rag.exam_questions import build_questions  # noqa: E402
from rag.knowledge import build_chunks, build_entries, load_manifest, write_jsonl  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")


def main():
    ensure_dirs()
    manifest = load_manifest()
    entries = build_entries(manifest)
    questions = build_questions(manifest)
    chunks = build_chunks(manifest, entries, questions)
    write_jsonl(ENTRIES_PATH, entries)
    write_jsonl(QUESTIONS_PATH, questions)
    write_jsonl(CHUNKS_PATH, chunks)

    stats = {
        "documents": len(manifest),
        "pages": sum(doc["pages"] for doc in manifest),
        "text_pages": sum(doc["text_pages"] for doc in manifest),
        "entries": {
            "total": len(entries),
            "knowledge": sum(1 for entry in entries if entry["kind"] == "knowledge"),
            "exam": sum(1 for entry in entries if entry["kind"] == "exam"),
        },
        "questions": {
            "total": len(questions),
            "scorable": sum(question["status"] == "verified" for question in questions),
            "needs_verification": sum(question["status"] == "needs_verification" for question in questions),
            "by_paper": dict(Counter(question["paper_id"] for question in questions)),
        },
        "chunks": {
            "total": len(chunks),
            "entry": sum(1 for chunk in chunks if chunk["kind"] == "entry"),
            "question": sum(1 for chunk in chunks if chunk["kind"] == "question"),
            "page": sum(1 for chunk in chunks if chunk["kind"] == "page"),
        },
        "entry_topics": dict(Counter(entry["topic"] for entry in entries)),
        "entry_sources": dict(Counter(source for entry in entries for source in entry["sources"])),
        "entry_characters": {
            "min": min(entry["characters"] for entry in entries),
            "max": max(entry["characters"] for entry in entries),
            "avg": round(sum(entry["characters"] for entry in entries) / len(entries), 1),
        },
    }
    KNOWLEDGE_STATS_PATH.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
