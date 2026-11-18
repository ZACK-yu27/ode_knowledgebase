#!/usr/bin/env python
import json
import sys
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

    from rag.server import app

    client = app.test_client()
    assert client.get("/").status_code == 200
    assert client.get("/api/stats").status_code == 200
    response = client.get("/api/search?q=极限环")
    assert response.status_code == 200 and response.get_json()["hits"]
    page = client.get("/api/page/1/1.png")
    assert page.status_code == 200 and page.content_type == "image/png"

    print(
        json.dumps(
            {
                "status": "PASS",
                "documents": len(manifest),
                "pages": coverage["pages"],
                "chunks": len(chunks),
                "queries": len(QUERIES),
                "server": "OK",
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
