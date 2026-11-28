import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
CORPUS_DIR = DATA_DIR / "corpus"
PDF_DIR = CORPUS_DIR / "pdfs"
PAGE_DIR = CORPUS_DIR / "pages"
KNOWLEDGE_DIR = DATA_DIR / "knowledge"
EXAMS_DIR = DATA_DIR / "exams"
EXAM_ORIGINAL_DIR = CORPUS_DIR / "exams"
INDEX_DIR = DATA_DIR / "index"
WEB_DIR = ROOT / "web"

MANIFEST_PATH = CORPUS_DIR / "manifest.json"
COVERAGE_PATH = CORPUS_DIR / "coverage.json"
PAGES_JSONL_PATH = CORPUS_DIR / "pages.jsonl"
EXAM_SOURCES_PATH = EXAMS_DIR / "sources.json"
QUESTIONS_PATH = EXAMS_DIR / "questions.jsonl"
ENTRIES_PATH = KNOWLEDGE_DIR / "entries.jsonl"
CHUNKS_PATH = KNOWLEDGE_DIR / "chunks.jsonl"
KNOWLEDGE_STATS_PATH = KNOWLEDGE_DIR / "stats.json"
BM25_PATH = INDEX_DIR / "bm25.pkl"
TFIDF_VECTORIZER_PATH = INDEX_DIR / "tfidf_vectorizer.joblib"
TFIDF_MATRIX_PATH = INDEX_DIR / "tfidf_matrix.npz"
INDEX_META_PATH = INDEX_DIR / "meta.json"

REPORT_DIR = Path(
    os.environ.get(
        "ODE_RAG_REPORT_DIR",
        ROOT.parent / "knowledge-base",
    )
).resolve()
IMA_API = Path.home() / ".kimi-code/skills/ima-skill/ima_api.cjs"
KB_NAME = os.environ.get("ODE_RAG_KB_NAME", "微分方程")
KIMI_CMD = os.environ.get("ODE_RAG_KIMI_CMD", "kimi")


def ensure_dirs():
    for path in [PDF_DIR, PAGE_DIR, KNOWLEDGE_DIR, EXAMS_DIR, EXAM_ORIGINAL_DIR, INDEX_DIR]:
        path.mkdir(parents=True, exist_ok=True)
