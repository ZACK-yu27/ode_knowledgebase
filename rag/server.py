import functools
import json
from pathlib import Path

import fitz
from flask import Flask, Response, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from .config import MANIFEST_PATH, ROOT, WEB_DIR
from .generation import answer_question
from .history import log_interaction, read_history
from .retrieval import SearchEngine
from .visual_math import phase_payload
from .visual_structured import coverage_payload, learning_payload

app = Flask(
    __name__,
    template_folder=str(WEB_DIR / "templates"),
    static_folder=str(WEB_DIR / "static"),
)
ENGINE = None


def engine():
    global ENGINE
    if ENGINE is None:
        ENGINE = SearchEngine.load()
    return ENGINE


def manifest():
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def serializable_hit(hit):
    return {key: value for key, value in hit.items() if key not in {"text", "content"}}


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/visual")
def visual_page():
    return render_template("visual.html")


@app.get("/api/visual/coverage")
def api_visual_coverage():
    return jsonify(coverage_payload())


@app.get("/api/visual/history")
def api_visual_history():
    return jsonify(learning_payload())


@app.get("/api/visual/phase")
def api_visual_phase():
    model = request.args.get("model", "")
    params = {key: value for key, value in request.args.items() if key != "model"}
    try:
        return jsonify(phase_payload(model, params))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.get("/api/stats")
def api_stats():
    stats = engine().stats()
    stats["coverage"] = json.loads((ROOT / "data/corpus/coverage.json").read_text(encoding="utf-8"))
    return jsonify(stats)


@app.get("/api/docs")
def api_docs():
    return jsonify(manifest())


@app.get("/api/history")
def api_history():
    limit = max(1, min(200, int(request.args.get("limit", 50))))
    return jsonify(read_history(limit))


@app.get("/api/search")
def api_search():
    query = request.args.get("q", "").strip()
    if not query:
        return jsonify({"error": "缺少查询词 q"}), 400
    top_k = max(1, min(20, int(request.args.get("top", 8))))
    source = request.args.get("source") or None
    content_type = request.args.get("type") or None
    topic = request.args.get("topic") or None
    hits = engine().search(query, top_k=top_k, source=source, content_type=content_type, topic=topic)
    history_id = None
    history_error = None
    try:
        record = log_interaction(
            query,
            hits,
            {"source": source, "type": content_type, "topic": topic},
            mode="search",
        )
        history_id = record["history_id"]
    except Exception as exc:
        history_error = str(exc)
    return jsonify(
        {
            "query": query,
            "hits": [serializable_hit(hit) for hit in hits],
            "stats": engine().stats(),
            "history_id": history_id,
            "history_error": history_error,
        }
    )


@app.post("/api/ask")
def api_ask():
    payload = request.get_json(silent=True) or {}
    query = (payload.get("q") or "").strip()
    if not query:
        return jsonify({"error": "缺少查询词 q"}), 400
    top_k = max(1, min(12, int(payload.get("top", 6))))
    source = payload.get("source") or None
    content_type = payload.get("type") or None
    topic = payload.get("topic") or None
    hits = engine().search(query, top_k=top_k, source=source, content_type=content_type, topic=topic)
    result = answer_question(query, hits, generate=bool(payload.get("generate")))
    history_id = None
    history_error = None
    try:
        record = log_interaction(
            query,
            hits,
            {"source": source, "type": content_type, "topic": topic},
            mode="ask",
            answer_mode=result["mode"],
            warning=result.get("warning"),
            answer_summary=result["answer"],
        )
        history_id = record["history_id"]
    except Exception as exc:
        history_error = str(exc)
    return jsonify(
        {
            "query": query,
            "hits": [serializable_hit(hit) for hit in hits],
            "history_id": history_id,
            "history_error": history_error,
            **result,
        }
    )


@functools.lru_cache(maxsize=64)
def render_page(doc_id, page_number):
    document = next((doc for doc in manifest() if doc["doc_id"] == doc_id), None)
    if not document:
        raise FileNotFoundError("文档不存在")
    if not (1 <= page_number <= document["pages"]):
        raise FileNotFoundError("页码越界")
    pdf_path = ROOT / document["pdf"]
    doc = fitz.open(str(pdf_path))
    page = doc[page_number - 1]
    pixmap = page.get_pixmap(matrix=fitz.Matrix(1.6, 1.6), alpha=False)
    data = pixmap.tobytes("png")
    doc.close()
    return data


@app.get("/api/page/<int:doc_id>/<int:page_number>.png")
def api_page(doc_id, page_number):
    try:
        data = render_page(doc_id, page_number)
    except FileNotFoundError as exc:
        return jsonify({"error": str(exc)}), 404
    return Response(data, mimetype="image/png", headers={"Cache-Control": "public, max-age=3600"})


@app.errorhandler(HTTPException)
def handle_http_exception(exc):
    return jsonify({"error": exc.description}), exc.code


@app.errorhandler(Exception)
def handle_error(exc):
    return jsonify({"error": str(exc)}), 500


def run(host="127.0.0.1", port=8765, debug=False):
    app.run(host=host, port=port, debug=debug, use_reloader=False)
