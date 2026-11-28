#!/usr/bin/env python
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from rag.config import (  # noqa: E402
    BM25_PATH,
    CHUNKS_PATH,
    COVERAGE_PATH,
    INDEX_META_PATH,
    MANIFEST_PATH,
    QUESTIONS_PATH,
    TFIDF_MATRIX_PATH,
    TFIDF_VECTORIZER_PATH,
)
from rag.generation import answer_question, format_sources  # noqa: E402
from rag.history import log_interaction, read_history  # noqa: E402
from rag.retrieval import SearchEngine  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")


def require_index():
    missing = [
        path
        for path in [BM25_PATH, TFIDF_VECTORIZER_PATH, TFIDF_MATRIX_PATH, CHUNKS_PATH, INDEX_META_PATH]
        if not path.exists()
    ]
    if missing:
        raise SystemExit("索引不存在，请先运行：python scripts/build_index.py\n缺少：" + ", ".join(map(str, missing)))


def print_search(hits):
    if not hits:
        print("没有命中结果。")
        return
    for hit in hits:
        entry = hit.get("entry_id") or hit["id"]
        print(
            f"[{hit['rank']}] score={hit['score']:.3f} {entry} "
            f"| {hit['title']} | {'/'.join(hit.get('sources', []))} | {hit['topic']}"
        )
        print(f"    {format_sources(hit)}")
        print(f"    {hit.get('snippet', '')}")


def record_cli(query, hits, args, mode, result=None):
    try:
        log_interaction(
            query,
            hits,
            {"source": args.source, "type": args.type, "topic": args.topic},
            mode=mode,
            answer_mode=(result or {}).get("mode"),
            warning=(result or {}).get("warning"),
            answer_summary=(result or {}).get("answer"),
        )
    except Exception as exc:
        print(f"[提示] 本次会话尚未归档: {exc}", file=sys.stderr)


def command_search(args):
    require_index()
    engine = SearchEngine.load()
    hits = engine.search(
        args.query,
        top_k=args.top,
        source=args.source,
        content_type=args.type,
        topic=args.topic,
    )
    record_cli(args.query, hits, args, "search")
    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
    else:
        print_search(hits)


def command_ask(args):
    require_index()
    engine = SearchEngine.load()
    hits = engine.search(
        args.query,
        top_k=args.top,
        source=args.source,
        content_type=args.type,
        topic=args.topic,
    )
    result = answer_question(args.query, hits, generate=args.kimi)
    record_cli(args.query, hits, args, "ask", result)
    if result.get("warning"):
        print(f"[提示] {result['warning']}\n", file=sys.stderr)
    print(result["answer"])
    if args.show_sources > 0:
        print("\n--- 证据 ---")
        print_search(hits[: args.show_sources])


def command_stats(args):
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    coverage = json.loads(COVERAGE_PATH.read_text(encoding="utf-8")) if COVERAGE_PATH.exists() else {}
    if INDEX_META_PATH.exists():
        meta = json.loads(INDEX_META_PATH.read_text(encoding="utf-8"))
    else:
        meta = {"status": "index not built"}
    print(
        json.dumps(
            {
                "documents": len(manifest),
                "coverage": coverage,
                "index": meta,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def command_history(args):
    records = read_history(args.limit)
    if not records:
        print("暂无历史记录。")
        return
    for record in records:
        print(f"[{record['date']} {record['time']}] {record['query']}")
        print(f"  主题：{record['topic']} | 模式：{record['mode']} | 条目：{'、'.join(record.get('entries', []))}")
        print(f"  证据：{record.get('evidence', '')}")
        print(f"  下次复习：{record.get('next_review', '')}")


def load_questions():
    if not QUESTIONS_PATH.exists():
        raise SystemExit("题目数据不存在，请先运行：python scripts/build_knowledge.py")
    return [json.loads(line) for line in QUESTIONS_PATH.read_text(encoding="utf-8").split("\n") if line.strip()]


def benchmark_payload(questions):
    from collections import Counter

    return {
        "summary": {
            "total": len(questions),
            "scorable": sum(question["status"] == "verified" for question in questions),
            "needs_verification": sum(question["status"] == "needs_verification" for question in questions),
            "by_topic": dict(Counter(question["topic"] for question in questions)),
            "by_difficulty": dict(Counter(question["style_profile"]["difficulty_anchor"] for question in questions)),
            "by_calculation_load": dict(Counter(question["style_profile"]["calculation_load"] for question in questions)),
        },
        "papers": dict(Counter(question["paper_id"] for question in questions)),
        "questions": questions,
    }


def command_benchmark(args):
    questions = load_questions()
    if args.question:
        selected = next((question for question in questions if question["id"] == args.question), None)
        if selected is None:
            raise SystemExit(f"未知题号：{args.question}")
        payload = selected
    else:
        if args.paper:
            questions = [question for question in questions if question["paper_id"] == args.paper]
            if not questions:
                raise SystemExit(f"未知试卷：{args.paper}")
        payload = benchmark_payload(questions)
        if args.paper:
            payload["paper_id"] = args.paper
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if args.question:
        question = payload
        print(f"{question['id']} | {question['title']} | {question['status']}")
        print(question["statement"])
        print(f"主题：{question['topic']} | 关联条目：{'、'.join(question['related_entries'])}")
        print("风格档案：" + json.dumps(question["style_profile"], ensure_ascii=False))
        if question["notes"]:
            print(f"备注：{question['notes']}")
        return
    summary = payload["summary"]
    print(f"题目 {summary['total']}；可计分 {summary['scorable']}；待核 {summary['needs_verification']}")
    print("主题分布：" + json.dumps(summary["by_topic"], ensure_ascii=False))
    print("难度锚点：" + json.dumps(summary["by_difficulty"], ensure_ascii=False))
    for question in payload["questions"]:
        print(f"- {question['id']} | {question['title']} | {question['style_profile']['difficulty_anchor']} | {'、'.join(question['related_entries'])} | {question['status']}")


def command_serve(args):
    from rag.server import run

    run(host=args.host, port=args.port, debug=args.debug)


def main():
    parser = argparse.ArgumentParser(description="微分方程课程 RAG 知识库")
    subparsers = parser.add_subparsers(dest="command", required=True)

    search = subparsers.add_parser("search", help="混合检索证据")
    search.add_argument("query")
    search.add_argument("--top", type=int, default=8)
    search.add_argument("--source", choices=["教材", "课件", "讲义", "往年真题"])
    search.add_argument("--type", choices=["knowledge", "exam", "question"])
    search.add_argument("--topic")
    search.add_argument("--json", action="store_true")
    search.set_defaults(func=command_search)

    ask = subparsers.add_parser("ask", help="检索并生成带引用的回答")
    ask.add_argument("query")
    ask.add_argument("--top", type=int, default=6)
    ask.add_argument("--source", choices=["教材", "课件", "讲义", "往年真题"])
    ask.add_argument("--type", choices=["knowledge", "exam", "question"])
    ask.add_argument("--topic")
    ask.add_argument("--kimi", action="store_true", help="使用本机 Kimi CLI 生成回答")
    ask.add_argument("--show-sources", type=int, default=4)
    ask.set_defaults(func=command_ask)

    stats = subparsers.add_parser("stats", help="查看语料与索引统计")
    stats.set_defaults(func=command_stats)

    history = subparsers.add_parser("history", help="查看检索与问答历史")
    history.add_argument("--limit", type=int, default=20)
    history.set_defaults(func=command_history)

    benchmark = subparsers.add_parser("benchmark", help="查看往年真题与难度锚点")
    benchmark.add_argument("--paper")
    benchmark.add_argument("--question")
    benchmark.add_argument("--json", action="store_true")
    benchmark.set_defaults(func=command_benchmark)

    serve = subparsers.add_parser("serve", help="启动本地 Web 知识库")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--debug", action="store_true")
    serve.set_defaults(func=command_serve)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
