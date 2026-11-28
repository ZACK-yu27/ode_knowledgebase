import json
from collections import Counter

from .config import ENTRIES_PATH
from .history import history_dir, read_history

SOURCES = ["教材", "课件", "讲义"]


def load_entries():
    return [json.loads(line) for line in ENTRIES_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def coverage_payload():
    entries = load_entries()
    topics = {}
    memberships = Counter()
    for entry in entries:
        topic = entry.get("topic") or "未分类"
        if topic not in topics:
            topics[topic] = {
                "id": topic,
                "name": topic.split("_", 1)[1] if "_" in topic else topic,
                "counts": {source: 0 for source in SOURCES},
                "total": 0,
            }
        topics[topic]["total"] += 1
        for source in SOURCES:
            if source in entry.get("sources", []):
                topics[topic]["counts"][source] += 1
        membership = "+".join(source for source in SOURCES if source in entry.get("sources", [])) or "未标注"
        memberships[membership] += 1
    source_totals = {source: sum(source in entry.get("sources", []) for entry in entries) for source in SOURCES}
    return {
        "topics": list(topics.values()),
        "totals": {
            "entries": len(entries),
            "knowledge": sum(entry.get("kind") == "knowledge" for entry in entries),
            "exams": sum(entry.get("kind") == "exam" for entry in entries),
            "by_source": source_totals,
        },
        "set_membership": dict(memberships),
    }


def load_all_history():
    path = history_dir() / "history.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def learning_payload():
    all_records = load_all_history()
    records = read_history(200)
    by_topic = Counter(record.get("topic") or "未分类" for record in all_records)
    by_week = Counter(record.get("week") or "未知周次" for record in all_records)
    by_mode = Counter(
        (record.get("answer_mode") if record.get("answer_mode") else record.get("mode")) or "search"
        for record in all_records
    )
    review_seen = set()
    next_reviews = []
    for record in all_records:
        key = (record.get("topic") or "未分类", record.get("next_review") or "")
        if key in review_seen or not key[1]:
            continue
        review_seen.add(key)
        next_reviews.append({"topic": key[0], "next_review": key[1]})
    next_reviews.sort(key=lambda item: item["next_review"])
    recent = [
        {
            "date": record.get("date"),
            "time": record.get("time"),
            "topic": record.get("topic"),
            "query": record.get("query"),
            "entries": record.get("entries", []),
            "mode": record.get("mode"),
            "answer_mode": record.get("answer_mode"),
            "next_review": record.get("next_review"),
        }
        for record in records[:10]
    ]
    return {
        "total": len(all_records),
        "analysis_window": len(records),
        "by_topic": dict(by_topic),
        "by_week": dict(by_week),
        "by_mode": dict(by_mode),
        "next_reviews": next_reviews,
        "recent": recent,
    }
