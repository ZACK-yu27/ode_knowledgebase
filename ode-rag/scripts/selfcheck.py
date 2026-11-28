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
    ("往年真题 极限环", ("PE2019-Q07", "PE2019-Q08", "PE2025R-Q06", "PEUND01-Q07", "PEUND01-Q08")),
    ("解对参数求偏导", ("PE2019-Q02", "PEUND01-Q02")),
    ("首次积分 真题", ("PEUND01-Q08", "PE2025R-Q09", "PE2019-Q04", "PEUND01-Q04")),
]


def check_restore_classification():
    from unittest.mock import patch
    from scripts import restore_corpus

    root_items = [
        {"title": "常微分方程.pdf", "media_id": "textbook", "media_type": 1},
        {"title": "19岭南学院微分方程.pdf", "media_id": "exam-19", "media_type": 1},
        {"title": "23级常微分方程期末考试题回忆版.pdf", "media_id": "exam-23", "media_type": 1},
        {"title": "课件", "media_id": "slides-folder", "media_type": 99},
        {"title": "讲义", "media_id": "handouts-folder", "media_type": 99},
    ]
    slides = [
        {"title": f"ode{index:02d}p.pdf", "media_id": f"slide-{index}", "media_type": 1}
        for index in range(1, 8)
    ]
    handouts = [
        {"title": f"chap{chapter}.pdf", "media_id": f"handout-{index}", "media_type": 1}
        for index, chapter in enumerate([6, 7, 8, 9, 10, 20, 21, 22, 23], 1)
    ]

    def fake_list(kb_id, folder_id=None):
        if folder_id is None:
            return root_items
        return slides if folder_id == "slides-folder" else handouts

    with patch.object(restore_corpus, "list_knowledge", side_effect=fake_list):
        documents = restore_corpus.collect_documents("kb")
    assert len(documents) == 17
    assert sum(doc["source"] == "教材" for doc in documents) == 1
    assert all("期末" not in doc["title"] and "岭南" not in doc["title"] for doc in documents)


def check_exam_archive(manifest, coverage):
    assert coverage["pages"] == 662
    assert len(manifest) == 20
    doc_by_id = {doc["doc_id"]: doc for doc in manifest}
    for doc_id, pages in [(18, 1), (19, 2), (20, 1)]:
        assert doc_by_id[doc_id]["pages"] == pages
        assert doc_by_id[doc_id]["source"] == "往年真题"
        assert (ROOT / doc_by_id[doc_id]["pdf"]).exists()

    sources = json.loads((ROOT / "data/exams/sources.json").read_text(encoding="utf-8"))
    assert len(sources) == 3
    for source in sources:
        original = ROOT / source["original_file"]
        assert original.exists()
        assert hashlib.sha256(original.read_bytes()).hexdigest() == source["sha256"]

    paper_dir = ROOT.parent / "knowledge-base/past-exams"
    paper_files = {
        "PE2019": "2019-2020-lingnan-A.md",
        "PE2025R": "2025-01-14-grade2023-recall.md",
        "PEUND01": "undated-handwritten-image-01.md",
    }
    expected_counts = {"PE2019": 8, "PE2025R": 9, "PEUND01": 8}
    all_ids = []
    for paper_id, filename in paper_files.items():
        text = (paper_dir / filename).read_text(encoding="utf-8")
        ids = re.findall(rf"^- \[ \] \*\*({paper_id}-Q\d{{2}})　", text, re.M)
        assert len(ids) == expected_counts[paper_id]
        assert ids == [f"{paper_id}-Q{index:02d}" for index in range(1, expected_counts[paper_id] + 1)]
        all_ids.extend(ids)
    assert len(all_ids) == 25 and len(set(all_ids)) == 25
    recall = (paper_dir / paper_files["PE2025R"]).read_text(encoding="utf-8")
    q04 = recall.split("**PE2025R-Q04　", 1)[1].split("- [ ] **PE2025R-Q05", 1)[0]
    assert "- 转写状态：needs_verification" in q04


def check_question_data(manifest):
    import subprocess
    import tempfile
    from rag.exam_questions import build_questions, parse_question_blocks

    questions = build_questions(manifest)
    assert len(questions) == 25
    assert len({question["id"] for question in questions}) == 25
    assert sum(question["status"] == "verified" for question in questions) == 23
    required_profile = {
        "task_verbs", "methods", "calculation_load", "reasoning_demand",
        "integration_level", "difficulty_anchor",
    }
    for question in questions:
        assert required_profile <= set(question["style_profile"])
        assert question["related_entries"]
        assert question["doc_pages"]

    valid_entry_ids = {"E026"}
    manifest_by_id = {18: {"doc_id": 18, "source": "往年真题", "title": "19岭南学院微分方程.pdf", "pages": 1}}
    valid_block = """# 测试卷\n\n- [ ] **PE2019-Q01　测试题**\n  - 题干：求方程通解。\n  - 主题：01_基本概念_一阶方程与模型\n  - 关联条目：E026\n  - 页码证据：[^18^] PDF 第1页\n  - 转写状态：verified\n  - 考查动作：求通解\n  - 核心方法：Bernoulli 代换\n  - 计算量：中\n  - 推理证明要求：计算推导\n  - 综合度：单一方法\n  - 难度锚点：标准\n  - 备注：无\n"""
    invalid_blocks = [
        valid_block.replace("E026", "E999"),
        valid_block.replace("PDF 第1页", "PDF 第99页"),
        valid_block.replace("  - 难度锚点：标准\n", ""),
        valid_block + valid_block.split("- [ ] **", 1)[1].join(["- [ ] **", ""]),
    ]
    with tempfile.TemporaryDirectory(prefix="ode-rag-question-validation-") as directory:
        path = Path(directory) / "questions.md"
        for block in invalid_blocks:
            path.write_text(block, encoding="utf-8")
            try:
                parse_question_blocks(path, manifest_by_id, valid_entry_ids)
            except ValueError:
                pass
            else:
                raise AssertionError("非法题目块未被拒绝")

    paper = subprocess.run(
        [sys.executable, "run.py", "benchmark", "--paper", "PE2019", "--json"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
    )
    paper_payload = json.loads(paper.stdout)
    assert paper_payload["paper_id"] == "PE2019" and len(paper_payload["questions"]) == 8
    single = subprocess.run(
        [sys.executable, "run.py", "benchmark", "--question", "PE2025R-Q04", "--json"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
    )
    assert json.loads(single.stdout)["status"] == "needs_verification"
    summary = subprocess.run(
        [sys.executable, "run.py", "benchmark", "--json"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
    )
    assert json.loads(summary.stdout)["summary"]["scorable"] == 23


def main():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    coverage = json.loads(COVERAGE_PATH.read_text(encoding="utf-8"))
    check_restore_classification()
    check_exam_archive(manifest, coverage)
    check_question_data(manifest)
    engine = SearchEngine.load()
    chunks = [json.loads(line) for line in CHUNKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(chunks) == 850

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
    stats = engine.stats()
    assert stats["entries"] == 396 and stats["questions"] == 25 and stats["pages"] == 429
    question_hits = engine.search("极限环", top_k=20, source="往年真题", content_type="question")
    assert question_hits and all(hit["kind"] == "question" for hit in question_hits)
    assert all(hit["sources"] == ["往年真题"] for hit in question_hits)
    assert all(hit["related_entries"] and hit["style_profile"] for hit in question_hits)
    assert all(hit["status"] in {"verified", "needs_verification"} for hit in question_hits)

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
        home_text = home.get_data(as_text=True)
        assert home.status_code == 200 and 'href="/visual"' in home_text
        assert 'value="往年真题"' in home_text and 'value="question"' in home_text
        assert "17 份课程资料 + 3 套真题" in home_text
        for doc_id, page_number in [(18, 1), (19, 2), (20, 1)]:
            exam_page = client.get(f"/api/page/{doc_id}/{page_number}.png")
            assert exam_page.status_code == 200 and exam_page.content_type == "image/png"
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
                "question_entries": stats["questions"],
                "scorable_questions": stats["scorable_questions"],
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
