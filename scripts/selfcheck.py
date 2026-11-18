#!/usr/bin/env python
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time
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

        from rag.visual_math import phase_payload
        from rag.visual_structured import coverage_payload, learning_payload

        visual_coverage = coverage_payload()
        assert len(visual_coverage["topics"]) == 7
        assert visual_coverage["totals"]["entries"] == 396
        learning = learning_payload()
        assert learning["total"] == history_count
        for model in ["logistic", "limit_cycle", "pendulum"]:
            payload = phase_payload(model, {})
            assert payload["trajectory"] and payload["field"]
            assert payload["doc_pages"]
        logistic = phase_payload("logistic", {})
        assert abs(logistic["trajectory"][-1]["y"] - 100) < 1
        limit_cycle = phase_payload("limit_cycle", {"r0": 0.5, "t_end": 40})
        last = limit_cycle["trajectory"][-1]
        assert abs((last["x"] ** 2 + last["y"] ** 2) ** 0.5 - 1) < 0.05
        pendulum = phase_payload("pendulum", {})
        params = pendulum["params"]
        initial = pendulum["trajectory"][0]
        final = pendulum["trajectory"][-1]
        initial_energy = 0.5 * params["m"] * params["l"] ** 2 * initial["y"] ** 2 + params["m"] * params["g"] * params["l"] * (1 - math.cos(initial["x"]))
        final_energy = 0.5 * params["m"] * params["l"] ** 2 * final["y"] ** 2 + params["m"] * params["g"] * params["l"] * (1 - math.cos(final["x"]))
        assert final_energy <= initial_energy + 1e-6
        for bad_model, bad_params in [("unknown", {}), ("logistic", {"K": -1}), ("pendulum", {"m": 0})]:
            try:
                phase_payload(bad_model, bad_params)
            except ValueError:
                pass
            else:
                raise AssertionError(f"非法参数未拒绝: {bad_model} {bad_params}")

        before_hashes = {
            path: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [history_file, weekly_file, index_file]
        }
        assert client.get("/static/visual.js").status_code == 200
        assert client.get("/static/visual.css").status_code == 200
        home = client.get("/")
        assert home.status_code == 200 and 'href="/visual"' in home.get_data(as_text=True)
        assert client.get("/visual").status_code == 200
        coverage_response = client.get("/api/visual/coverage")
        assert coverage_response.status_code == 200
        coverage_data = coverage_response.get_json()
        assert len(coverage_data["topics"]) == 7
        assert coverage_data["totals"]["entries"] == 396
        learning_response = client.get("/api/visual/history")
        assert learning_response.status_code == 200
        assert learning_response.get_json()["total"] == history_count
        assert learning_response.get_json()["analysis_window"] == history_count
        for model in ["logistic", "limit_cycle", "pendulum"]:
            response = client.get(f"/api/visual/phase?model={model}")
            assert response.status_code == 200
            assert response.get_json()["trajectory"]
        start = time.monotonic()
        allowed_extreme = client.get("/api/visual/phase?model=pendulum&g=100&l=0.001&t_end=3.97")
        assert allowed_extreme.status_code == 200
        assert time.monotonic() - start < 3.0
        invalid_response = client.get("/api/visual/phase?model=unknown")
        assert invalid_response.status_code == 400
        for bad in ["abc", "", "nan", "inf", "-inf"]:
            assert client.get(f"/api/visual/phase?model=logistic&K={bad}").status_code == 400
        extreme_frequency = client.get("/api/visual/phase?model=pendulum&g=100&l=0.001&t_end=100")
        assert extreme_frequency.status_code == 400
        extreme_damping = client.get("/api/visual/phase?model=pendulum&mu=100&m=0.001&t_end=100")
        assert extreme_damping.status_code == 400
        assert client.get("/api/page/999/999.png").status_code == 404
        for payload in [logistic, limit_cycle, pendulum]:
            for doc in payload["doc_pages"]:
                assert doc["doc_id"] in doc_by_id
                for page in doc["pages"]:
                    assert 1 <= page <= doc_by_id[doc["doc_id"]]["pages"]
        history_after_visual = client.get("/api/history?limit=10")
        assert len(history_after_visual.get_json()) == history_count
        after_hashes = {
            path: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in [history_file, weekly_file, index_file]
        }
        assert after_hashes == before_hashes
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
                "visual_api": "OK",
                "visual_models": 3,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
