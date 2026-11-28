#!/usr/bin/env python
import json
import math
import pickle
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.config import (  # noqa: E402
    BM25_PATH,
    CHUNKS_PATH,
    INDEX_DIR,
    INDEX_META_PATH,
    KNOWLEDGE_STATS_PATH,
    MANIFEST_PATH,
    TFIDF_MATRIX_PATH,
    TFIDF_VECTORIZER_PATH,
    ensure_dirs,
)
from rag.retrieval import normalize_text, tokenize  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")


def main():
    ensure_dirs()
    chunks = [json.loads(line) for line in CHUNKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not chunks:
        raise RuntimeError("chunks.jsonl 为空")
    texts = [f"{chunk['title']}\n{chunk['text']}" for chunk in chunks]
    tokenized = [tokenize(text) for text in texts]
    document_frequency = Counter()
    for tokens in tokenized:
        document_frequency.update(set(tokens))
    total = len(tokenized)
    idf = {
        term: math.log(1 + (total - frequency + 0.5) / (frequency + 0.5))
        for term, frequency in document_frequency.items()
    }
    avgdl = sum(len(tokens) for tokens in tokenized) / total
    bm25 = {
        "doc_tokens": tokenized,
        "df": dict(document_frequency),
        "idf": idf,
        "avgdl": avgdl,
        "k1": 1.5,
        "b": 0.75,
    }
    with BM25_PATH.open("wb") as handle:
        pickle.dump(bm25, handle, protocol=pickle.HIGHEST_PROTOCOL)

    vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(2, 4),
        min_df=1,
        max_features=300000,
        sublinear_tf=True,
        norm="l2",
    )
    matrix = vectorizer.fit_transform([normalize_text(text) for text in texts])
    joblib.dump(vectorizer, TFIDF_VECTORIZER_PATH)
    sparse.save_npz(TFIDF_MATRIX_PATH, matrix)

    knowledge_stats = json.loads(KNOWLEDGE_STATS_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    meta = {
        "built_at": datetime.now(timezone.utc).isoformat(),
        "documents": len(manifest),
        "pages": sum(doc["pages"] for doc in manifest),
        "chunks": len(chunks),
        "entry_chunks": sum(1 for chunk in chunks if chunk["kind"] == "entry"),
        "page_chunks": sum(1 for chunk in chunks if chunk["kind"] == "page"),
        "knowledge_entries": knowledge_stats["entries"]["knowledge"],
        "exam_entries": knowledge_stats["entries"]["exam"],
        "question_entries": knowledge_stats["questions"]["total"],
        "scorable_questions": knowledge_stats["questions"]["scorable"],
        "bm25_terms": len(idf),
        "tfidf_features": matrix.shape[1],
        "tfidf_analyzer": "char_wb(2,4)",
        "retrieval": "bm25+tfidf-cosine+metadata-filters+title-boost",
    }
    INDEX_META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
