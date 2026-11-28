import json
import re
from pathlib import Path

from .config import MANIFEST_PATH, PAGES_JSONL_PATH, REPORT_DIR

ENTRY_START = re.compile(r"^- \[ \] \*\*(K|E)(\d{3})　(.+?)\*\*(.*)$")
DOC_MARK = re.compile(r"\[\^(\d+)\^\]\s*PDF\s*第([0-9、,，\-–—~～]+)页")
SOURCE_TAG = re.compile(r"\*\*\[(教材|课件|讲义)\]\*\*")
RANGE_SPLIT = re.compile(r"[、,，]")
RANGE_DASH = re.compile(r"\s*[-–—~～]\s*")


def load_manifest():
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def natural_sort_key(name):
    return int(re.search(r"(\d+)", name).group(1)) if re.search(r"(\d+)", name) else 999


def expand_pages(value):
    pages = []
    for token in RANGE_SPLIT.split(value):
        token = token.strip()
        if not token:
            continue
        pieces = RANGE_DASH.split(token)
        if len(pieces) == 1 and pieces[0].isdigit():
            pages.append(int(pieces[0]))
        elif len(pieces) == 2 and all(piece.isdigit() for piece in pieces):
            start, end = map(int, pieces)
            if start <= end:
                pages.extend(range(start, end + 1))
        else:
            numbers = re.findall(r"\d+", token)
            pages.extend(int(number) for number in numbers)
    return sorted(set(pages))


def parse_evidence(body, manifest_by_id):
    docs = []
    for match in DOC_MARK.finditer(body):
        doc_id = int(match.group(1))
        pages = expand_pages(match.group(2))
        doc = manifest_by_id.get(doc_id)
        if not doc:
            raise ValueError(f"未知文档编号: {doc_id}")
        valid_pages = [page for page in pages if 1 <= page <= doc["pages"]]
        docs.append(
            {
                "doc_id": doc_id,
                "source": doc["source"],
                "title": doc["title"],
                "pages": valid_pages,
            }
        )
    return docs


def parse_topic(first_line, filename):
    if "·" in first_line:
        topic = first_line.split("·", 1)[1].strip()
    else:
        topic = filename
    topic = re.sub(r"（第\s*\d+/\d+\s*部分）$", "", topic).strip()
    return topic


def parse_entry_blocks(path, kind, manifest_by_id):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    header = next((line for line in lines if line.startswith("# ")), "")
    topic = parse_topic(header, path.stem)
    markers = []
    for index, line in enumerate(lines):
        match = ENTRY_START.match(line)
        if match:
            markers.append((index, match))
    entries = []
    for position, (start, match) in enumerate(markers):
        end = markers[position + 1][0] if position + 1 < len(markers) else len(lines)
        raw_lines = lines[start:end]
        while raw_lines and raw_lines[-1].strip() == "":
            raw_lines.pop()
        if raw_lines and raw_lines[-1].strip() == "---":
            raw_lines.pop()
        block = "\n".join(raw_lines).strip()
        entry_id = f"{match.group(1)}{match.group(2)}"
        title = match.group(3).strip()
        suffix = match.group(4)
        sources = SOURCE_TAG.findall(suffix)
        optional = "［选学/拓展］" in suffix
        aliases = []
        alias_match = re.search(r"^  - 别名：(.+)$", block, re.M)
        if alias_match:
            aliases = [item.strip() for item in alias_match.group(1).split("；") if item.strip()]
        exam_types = {}
        if kind == "exam":
            type_match = re.search(r"^  - 证据层级：(.+)$", block, re.M)
            if type_match:
                for source, value in re.findall(r"(教材|课件|讲义)：(原文明确|归纳)", type_match.group(1)):
                    exam_types[source] = value
        doc_pages = parse_evidence(block, manifest_by_id)
        entries.append(
            {
                "id": entry_id,
                "kind": kind,
                "title": title,
                "aliases": aliases,
                "topic": topic,
                "sources": sources,
                "optional": optional,
                "exam_type_by_source": exam_types,
                "doc_pages": doc_pages,
                "text": block,
                "characters": len(block),
            }
        )
    return entries


def build_entries(manifest):
    manifest_by_id = {doc["doc_id"]: doc for doc in manifest}
    root = REPORT_DIR / "set-operations"
    knowledge_files = sorted((root / "knowledge-union").glob("*.md"), key=lambda p: natural_sort_key(p.name))
    exam_files = sorted((root / "exam-union").glob("*.md"), key=lambda p: natural_sort_key(p.name))
    entries = []
    for path in knowledge_files:
        entries.extend(parse_entry_blocks(path, "knowledge", manifest_by_id))
    for path in exam_files:
        entries.extend(parse_entry_blocks(path, "exam", manifest_by_id))
    ids = [entry["id"] for entry in entries]
    if len(ids) != len(set(ids)):
        raise ValueError("知识点/考点编号重复")
    knowledge_ids = sorted(int(entry["id"][1:]) for entry in entries if entry["kind"] == "knowledge")
    exam_ids = sorted(int(entry["id"][1:]) for entry in entries if entry["kind"] == "exam")
    if knowledge_ids != list(range(1, 263)):
        raise ValueError(f"知识点编号不连续: {knowledge_ids[:3]}..{knowledge_ids[-3:]}")
    if exam_ids != list(range(1, 135)):
        raise ValueError(f"考点编号不连续: {exam_ids[:3]}..{exam_ids[-3:]}")
    for entry in entries:
        entry["source"] = entry["sources"]
    return entries


def split_page_text(text, max_chars=1800, overlap=150):
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []
    parts = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        if end < len(text):
            boundary = max(text.rfind("\n", start + max_chars // 2, end), text.rfind("。", start + max_chars // 2, end))
            if boundary > start:
                end = boundary + 1
        part = text[start:end].strip()
        if part:
            parts.append(part)
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return parts


def build_page_chunks(manifest):
    manifest_by_id = {doc["doc_id"]: doc for doc in manifest}
    chunks = []
    with PAGES_JSONL_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if not row["has_text"] or not row["text"].strip():
                continue
            doc = manifest_by_id[row["doc_id"]]
            pieces = split_page_text(row["text"])
            for part_index, piece in enumerate(pieces, 1):
                chunk_id = f"page-{row['doc_id']:02d}-{row['page']:03d}-{part_index:02d}"
                chunks.append(
                    {
                        "id": chunk_id,
                        "kind": "page",
                        "entry_id": None,
                        "title": f"{doc['title']} · PDF 第{row['page']}页",
                        "text": piece,
                        "source": [doc["source"]],
                        "topic": "",
                        "sources": [doc["source"]],
                        "doc_pages": [
                            {
                                "doc_id": doc["doc_id"],
                                "source": doc["source"],
                                "title": doc["title"],
                                "pages": [row["page"]],
                            }
                        ],
                        "optional": False,
                        "exam_type_by_source": {},
                        "meta": {"page_part": part_index, "page_parts": len(pieces)},
                    }
                )
    return chunks


def build_chunks(manifest, entries, questions=None):
    chunks = []
    for entry in entries:
        chunks.append(
            {
                "id": entry["id"],
                "kind": "entry",
                "entry_id": entry["id"],
                "content_type": entry["kind"],
                "title": entry["title"],
                "text": entry["text"],
                "source": entry["sources"],
                "sources": entry["sources"],
                "topic": entry["topic"],
                "doc_pages": entry["doc_pages"],
                "optional": entry["optional"],
                "exam_type_by_source": entry["exam_type_by_source"],
                "meta": {
                    "aliases": entry["aliases"],
                    "characters": entry["characters"],
                },
            }
        )
    for question in questions or []:
        chunks.append(
            {
                "id": question["id"],
                "kind": "question",
                "entry_id": question["id"],
                "content_type": "question",
                "title": f"{question['id']} {question['title']}",
                "text": question["text"],
                "source": question["source"],
                "sources": question["source"],
                "topic": question["topic"],
                "doc_pages": question["doc_pages"],
                "related_entries": question["related_entries"],
                "status": question["status"],
                "provenance": question["provenance"],
                "style_profile": question["style_profile"],
                "optional": False,
                "exam_type_by_source": {},
                "meta": {"paper_id": question["paper_id"], "number": question["number"]},
            }
        )
    chunks.extend(build_page_chunks(manifest))
    seen = set()
    for chunk in chunks:
        if chunk["id"] in seen:
            raise ValueError(f"重复 chunk: {chunk['id']}")
        seen.add(chunk["id"])
    return chunks


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            line = json.dumps(row, ensure_ascii=False)
            line = line.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").replace("\x85", "\\u0085")
            handle.write(line + "\n")
