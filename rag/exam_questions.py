import json
import re
from pathlib import Path

from .config import ENTRIES_PATH, REPORT_DIR
from .knowledge import parse_evidence

QUESTION_START = re.compile(r"^- \[ \] \*\*((PE2019|PE2025R|PEUND01)-Q(\d{2}))　(.+?)\*\*\s*$")
PAPER_FILES = {
    "PE2019": (18, "official_paper", "2019-2020-lingnan-A.md"),
    "PE2025R": (19, "recall", "2025-01-14-grade2023-recall.md"),
    "PEUND01": (20, "handwritten_recall", "undated-handwritten-image-01.md"),
}
EXPECTED_COUNTS = {"PE2019": 8, "PE2025R": 9, "PEUND01": 8}


def field(block, name, required=True):
    match = re.search(rf"^  - {re.escape(name)}：(.*)$", block, re.M)
    value = match.group(1).strip() if match else ""
    if required and not value:
        raise ValueError(f"题目缺少字段 {name}: {block.splitlines()[0]}")
    return value


def split_list(value):
    return [item.strip() for item in re.split(r"[、；;]", value) if item.strip()]


def parse_question_blocks(path, manifest_by_id, valid_entry_ids):
    text = Path(path).read_text(encoding="utf-8")
    lines = text.splitlines()
    markers = []
    for index, line in enumerate(lines):
        match = QUESTION_START.match(line)
        if match:
            markers.append((index, match))
    questions = []
    for position, (start, match) in enumerate(markers):
        end = markers[position + 1][0] if position + 1 < len(markers) else len(lines)
        block = "\n".join(lines[start:end]).strip()
        question_id, paper_id, number, title = match.group(1), match.group(2), int(match.group(3)), match.group(4).strip()
        related_entries = split_list(field(block, "关联条目"))
        if not related_entries or any(not re.fullmatch(r"[KE]\d{3}", entry) for entry in related_entries):
            raise ValueError(f"关联条目格式错误: {question_id}")
        unknown = set(related_entries) - set(valid_entry_ids)
        if unknown:
            raise ValueError(f"未知关联条目 {sorted(unknown)}: {question_id}")
        doc_pages = parse_evidence(block, manifest_by_id)
        expected_doc_id = PAPER_FILES[paper_id][0]
        if len(doc_pages) != 1 or doc_pages[0]["doc_id"] != expected_doc_id or not doc_pages[0]["pages"]:
            raise ValueError(f"原卷页码无效: {question_id}")
        status = field(block, "转写状态")
        if status not in {"verified", "needs_verification"}:
            raise ValueError(f"未知转写状态 {status}: {question_id}")
        style_profile = {
            "task_verbs": split_list(field(block, "考查动作")),
            "methods": split_list(field(block, "核心方法")),
            "calculation_load": field(block, "计算量"),
            "reasoning_demand": field(block, "推理证明要求"),
            "integration_level": field(block, "综合度"),
            "difficulty_anchor": field(block, "难度锚点"),
        }
        questions.append(
            {
                "id": question_id,
                "paper_id": paper_id,
                "number": number,
                "title": title,
                "statement": field(block, "题干"),
                "topic": field(block, "主题"),
                "related_entries": related_entries,
                "source": ["往年真题"],
                "doc_pages": doc_pages,
                "provenance": PAPER_FILES[paper_id][1],
                "status": status,
                "style_profile": style_profile,
                "notes": field(block, "备注", required=False),
                "text": block,
            }
        )
    ids = [question["id"] for question in questions]
    if len(ids) != len(set(ids)):
        raise ValueError(f"题目编号重复: {path.name}")
    return questions


def build_questions(manifest: list[dict]) -> list[dict]:
    manifest_by_id = {doc["doc_id"]: doc for doc in manifest}
    entries = [json.loads(line) for line in ENTRIES_PATH.read_text(encoding="utf-8").split("\n") if line.strip()]
    valid_entry_ids = {entry["id"] for entry in entries}
    questions = []
    for paper_id, (_, _, filename) in PAPER_FILES.items():
        path = REPORT_DIR / "past-exams" / filename
        paper_questions = parse_question_blocks(path, manifest_by_id, valid_entry_ids)
        expected_ids = [f"{paper_id}-Q{index:02d}" for index in range(1, EXPECTED_COUNTS[paper_id] + 1)]
        if [question["id"] for question in paper_questions] != expected_ids:
            raise ValueError(f"{paper_id} 题号不连续或数量错误")
        questions.extend(paper_questions)
    if len(questions) != 25:
        raise ValueError(f"预期 25 道真题，实际 {len(questions)}")
    return questions
