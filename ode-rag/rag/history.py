import json
import os
import re
import threading
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from .config import ROOT

EXAM_DATE = date(2027, 1, 4)
_LOCK = threading.Lock()


def history_dir():
    return Path(os.environ.get("ODE_RAG_HISTORY_DIR", ROOT / "data" / "history"))


def learning_log_dir():
    return Path(os.environ.get("ODE_RAG_LEARNING_LOG_DIR", ROOT.parent / "learning-log"))


def now_local():
    return datetime.now().astimezone()


def compact_text(value, limit=260):
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def md_cell(value):
    return compact_text(value, 180).replace("|", "\\|")


def exam_days(now):
    delta = (EXAM_DATE - now.date()).days
    return max(delta, 0), delta < 0


def next_review(now):
    if now.date() >= EXAM_DATE:
        return (now.date() + timedelta(days=2)).isoformat()
    target = now.date() + timedelta(days=2)
    if target >= EXAM_DATE:
        target = EXAM_DATE - timedelta(days=1)
    return target.isoformat()


def compress_pages(pages):
    pages = sorted({int(page) for page in pages})
    if not pages:
        return ""
    ranges = []
    start = previous = pages[0]
    for page in pages[1:]:
        if page == previous + 1:
            previous = page
            continue
        ranges.append(str(start) if start == previous else f"{start}–{previous}")
        start = previous = page
    ranges.append(str(start) if start == previous else f"{start}–{previous}")
    return "、".join(ranges)


def evidence_text(hits, limit=3):
    parts = []
    for hit in hits[:limit]:
        for doc in hit.get("doc_pages", []):
            pages = compress_pages(doc.get("pages", []))
            parts.append(
                f"{doc.get('source', '')}《{doc.get('title', '')}》"
                + (f"PDF 第{pages}页" if pages else "原文")
            )
    return "；".join(parts) if parts else "无页码证据"


def topic_for(hits, query):
    if hits:
        return hits[0].get("topic") or hits[0].get("title") or compact_text(query, 80)
    return "未命中检索"


def build_record(query, hits, filters, mode, answer_mode=None, warning=None, answer_summary=None):
    now = now_local()
    days_left, exam_passed = exam_days(now)
    week = f"{now.isocalendar().year}-W{now.isocalendar().week:02d}"
    top_entries = [hit.get("entry_id") or hit["id"] for hit in hits[:4]]
    top_titles = [hit["title"] for hit in hits[:4]]
    answer_excerpt = compact_text(answer_summary or answer_mode, 240)
    key_conclusion = compact_text(
        f"{hits[0]['title']}。{hits[0].get('snippet', '')}" if hits else "没有检索到证据，需要换关键词或查阅结构化索引。",
        420,
    )
    return {
        "history_id": f"{now.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}",
        "timestamp": now.isoformat(),
        "date": now.date().isoformat(),
        "time": now.strftime("%H:%M:%S"),
        "week": week,
        "query": query,
        "filters": filters,
        "mode": mode,
        "answer_mode": answer_mode,
        "answer_excerpt": answer_excerpt,
        "warning": compact_text(warning, 240),
        "hit_count": len(hits),
        "entries": top_entries,
        "titles": top_titles,
        "topic": topic_for(hits, query),
        "evidence": evidence_text(hits),
        "key_conclusion": key_conclusion,
        "exam_date": EXAM_DATE.isoformat(),
        "days_left": days_left,
        "exam_passed": exam_passed,
        "mastery": "未评估",
        "weakness": "未评估（未提交独立作答）",
        "assignment": "围绕该主题完成 1 道自测题，并回到上述页码核对条件。" if hits else "换一个更具体的关键词重试。",
        "next_review": next_review(now),
    }


def ensure_learning_files():
    log_dir = learning_log_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    index = log_dir / "index.md"
    if not index.exists():
        index.write_text(
            "# 微分方程学习会话索引\n\n"
            "> 期末考试：2027-01-04。索引由 agent 在每轮实质性教学会话结束后追加。\n\n"
            "| 日期 | 周次 | 主题 | 知识库编号 | 掌握度 | 错误/薄弱点 | 下次复习 | 日志 |\n"
            "|---|---|---|---|---|---|---|---|\n"
            "<!-- 新记录在此行下方追加 -->\n",
            encoding="utf-8",
        )
    return log_dir, index


def append_learning_log(record):
    log_dir, index = ensure_learning_files()
    week_file = log_dir / f"{record['week']}.md"
    if not week_file.exists():
        year = int(record["week"].split("-W")[0])
        week = int(record["week"].split("-W")[1])
        monday = date.fromisocalendar(year, week, 1)
        sunday = date.fromisocalendar(year, week, 7)
        week_file.write_text(
            f"# {record['week']} 学习会话记录\n\n"
            f"> 周期：{monday.isoformat()} 至 {sunday.isoformat()}。考试倒计时以每轮会话实际日期计算。\n"
            "> 本文件由 agent 在每轮实质性教学会话结束后自动追加；不保存完整对话。\n\n"
            "<!-- 新会话记录追加在下方 -->\n",
            encoding="utf-8",
        )
    countdown = "考试日已过" if record["exam_passed"] else f"距 {EXAM_DATE.isoformat()} 期末考试 {record['days_left']} 天"
    question = compact_text(record["query"], 320)
    top_ids = "、".join(record["entries"]) or "无命中条目"
    block = (
        f"\n## {record['date']} {record['time']} | {record['topic']}\n\n"
        f"- 本轮问题：{question}\n"
        f"- 日期与倒计时：{record['date']}；{countdown}。\n"
        f"- 知识库依据：{top_ids}；{record['evidence']}。\n"
        f"- 关键结论：{record['key_conclusion']}\n"
        f"- 方法与得分点：{record['key_conclusion']}\n"
        f"- 错误/薄弱点：{record['weakness']}。\n"
        f"- 掌握度：{record['mastery']}。\n"
        f"- 作业/自测：{record['assignment']}\n"
        f"- 下次复习：{record['next_review']}。\n"
        f"- 检索条件：{compact_text(json.dumps(record['filters'], ensure_ascii=False), 160)}。\n"
        f"- RAG 记录：`{record['history_id']}`；模式：{record['mode']}。\n"
    )
    with week_file.open("a", encoding="utf-8") as handle:
        handle.write(block)
    row = (
        f"| {record['date']} {record['time']} | {record['week']} | {md_cell(record['topic'])} | "
        f"{md_cell(top_ids)} | 未评估 | 未评估 | {record['next_review']} | "
        f"[{record['week']}]({week_file.name}) |\n"
    )
    with index.open("a", encoding="utf-8") as handle:
        handle.write(row)


def append_history_file(record):
    directory = history_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "history.jsonl"
    with path.open("a", encoding="utf-8") as handle:
        line = json.dumps(record, ensure_ascii=False)
        line = line.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").replace("\x85", "\\u0085")
        handle.write(line + "\n")


def log_interaction(query, hits, filters, mode, answer_mode=None, warning=None, answer_summary=None):
    record = build_record(query, hits, filters, mode, answer_mode, warning, answer_summary)
    with _LOCK:
        append_history_file(record)
        append_learning_log(record)
    return record


def read_history(limit=50):
    path = history_dir() / "history.jsonl"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        records = [json.loads(line) for line in handle if line.strip()]
    return list(reversed(records[-max(1, min(200, limit)) :]))
