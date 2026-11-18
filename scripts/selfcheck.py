#!/usr/bin/env python
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.config import CHUNKS_PATH, COVERAGE_PATH, MANIFEST_PATH  # noqa: E402
from rag.generation import answer_question  # noqa: E402
from rag.retrieval import SearchEngine  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")

QUERIES = [
    ("极限环存在性怎么判断", ("极限环存在性",)),
    ("Picard 定理需要什么条件", ("Picard",)),
    ("Laplace 变换的卷积定理", ("卷积",)),
    ("矩阵指数怎么计算", ("矩阵指数",)),
    ("格林函数怎么构造", ("格林函数",)),
    ("李雅普诺夫稳定性判据", ("李雅普诺夫", "Lyapunov")),
    ("Bendixson 判据", ("Bendixson",)),
    ("一阶线性微分方程的通解", ("一阶线性",)),
]


def main():
    engine = SearchEngine.load()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    chunks = [json.loads(line) for line in CHUNKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    coverage = json.loads(COVERAGE_PATH.read_text(encoding="utf-8"))
    assert coverage["pages"] == 658
    assert len(manifest) == 17
    assert len(chunks) == 822

    doc_by_id = {doc["doc_id"]: doc for doc in manifest}
    for chunk in chunks:
        for doc in chunk.get("doc_pages", []):
            assert doc["doc_id"] in doc_by_id
            for page in doc["pages"]:
                assert 1 <= page <= doc_by_id[doc["doc_id"]]["pages"]

    failures = []
    for query, expected in QUERIES:
        hits = engine.search(query, top_k=5)
        titles = " ".join(hit["title"] for hit in hits)
        if not any(option in titles for option in expected):
            failures.append((query, expected, [hit["title"] for hit in hits]))
    if failures:
        raise AssertionError(f"检索自检失败: {failures}")

    hits = engine.search("极限环存在性怎么判断", top_k=4)
    result = answer_question("极限环存在性怎么判断", hits, generate=False)
    assert result["answer"] and result["mode"] == "extractive"

    history_dir = Path(tempfile.mkdtemp(prefix="ode-rag-history-"))
    log_dir = Path(tempfile.mkdtemp(prefix="ode-rag-learning-log-"))
    os.environ["ODE_RAG_HISTORY_DIR"] = str(history_dir)
    os.environ["ODE_RAG_LEARNING_LOG_DIR"] = str(log_dir)
    try:
        from rag.server import app

        client = app.test_client()
        assert client.get("/").status_code == 200
        assert client.get("/api/stats").status_code == 200
        response = client.get("/api/search?q=极限环")
        assert response.status_code == 200 and response.get_json()["hits"]
        assert response.get_json()["history_error"] is None
        ask_response = client.post(
            "/api/ask",
            json={"q": "Bendixson 判据能说明什么", "top": 2, "generate": False},
        )
        assert ask_response.status_code == 200
        assert ask_response.get_json()["history_error"] is None
        page = client.get("/api/page/1/1.png")
        assert page.status_code == 200 and page.content_type == "image/png"

        history_file = history_dir / "history.jsonl"
        assert history_file.exists()
        records = [json.loads(line) for line in history_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert len(records) == 2
        week = records[0]["week"]
        weekly_file = log_dir / f"{week}.md"
        index_file = log_dir / "index.md"
        assert weekly_file.exists() and index_file.exists()
        weekly = weekly_file.read_text(encoding="utf-8")
        index = index_file.read_text(encoding="utf-8")
        assert "Bendixson" in weekly
        assert "距 2027-01-04 期末考试" in weekly
        assert "- 本轮问题：" in weekly
        assert weekly.count("## 202") == 2
        assert len(re.findall(r"^\| \d{4}-\d{2}-\d{2} ", index, re.M)) == 2
        history_response = client.get("/api/history?limit=10")
        assert history_response.status_code == 200 and len(history_response.get_json()) == 2
        history_count = 2
    finally:
        shutil.rmtree(history_dir, ignore_errors=True)
        shutil.rmtree(log_dir, ignore_errors=True)
        os.environ.pop("ODE_RAG_HISTORY_DIR", None)
        os.environ.pop("ODE_RAG_LEARNING_LOG_DIR", None)

    print(
        json.dumps(
            {
                "status": "PASS",
                "documents": len(manifest),
                "pages": coverage["pages"],
                "chunks": len(chunks),
                "queries": len(QUERIES),
                "server": "OK",
                "history_records": history_count,
                "learning_log_sync": "OK",
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
