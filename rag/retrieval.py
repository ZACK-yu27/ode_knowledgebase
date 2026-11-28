import json
import math
import pickle
import re
import unicodedata
from collections import Counter
from pathlib import Path

import jieba
import joblib
import numpy as np
from scipy import sparse

from .config import (
    BM25_PATH,
    CHUNKS_PATH,
    INDEX_META_PATH,
    TFIDF_MATRIX_PATH,
    TFIDF_VECTORIZER_PATH,
)

CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
LATIN_TOKEN = re.compile(r"[a-zA-Z][a-zA-Z0-9_'-]*|\d+(?:\.\d+)?")
STOPWORDS = {
    "的", "了", "和", "与", "及", "或", "在", "是", "有", "为", "对", "把", "被", "中",
    "上", "下", "里", "这", "那", "其", "之", "而", "并", "也", "都", "就", "一个",
    "什么", "哪些", "怎么", "如何", "为什么", "是否", "可以", "需要", "请", "请问",
    "the", "a", "an", "of", "to", "and", "or", "in", "on", "for", "is", "are",
}


def normalize_text(text):
    return unicodedata.normalize("NFKC", text or "").lower()


def tokenize(text):
    text = normalize_text(text)
    tokens = []
    tokens.extend(LATIN_TOKEN.findall(text))
    for run in CJK_RUN.findall(text):
        words = jieba.lcut(run, cut_all=False)
        tokens.extend(word for word in words if word.strip() and word not in STOPWORDS)
        if len(run) >= 2:
            tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    return [token for token in tokens if token.strip()]


def bm25_scores(query_tokens, doc_tokens, df, idf, avgdl, k1=1.5, b=0.75):
    query_counts = Counter(query_tokens)
    scores = np.zeros(len(doc_tokens), dtype=np.float32)
    for index, tokens in enumerate(doc_tokens):
        if not tokens:
            continue
        frequencies = Counter(tokens)
        doc_length = len(tokens)
        score = 0.0
        for term, query_frequency in query_counts.items():
            tf = frequencies.get(term)
            if not tf or term not in idf:
                continue
            numerator = tf * (k1 + 1)
            denominator = tf + k1 * (1 - b + b * doc_length / max(avgdl, 1e-9))
            score += idf[term] * numerator / denominator * (1 + math.log1p(query_frequency))
        scores[index] = score
    return scores


def clean_chunk_text(text):
    lines = (text or "").splitlines()
    if lines and re.match(r"^- \[ \] \*\*", lines[0]):
        lines = lines[1:]
    cleaned = []
    capturing = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("- 内容：") or stripped.startswith("- 题干："):
            capturing = True
            cleaned.append(stripped.split("：", 1)[1].strip())
            continue
        if stripped.startswith("- 页码证据：") or stripped.startswith("- 证据层级："):
            break
        if stripped.startswith("- 别名："):
            continue
        if not capturing:
            continue
        stripped = re.sub(r"^-\s*", "", stripped)
        stripped = stripped.replace("`", "")
        if stripped:
            cleaned.append(stripped)
    result = "\n".join(cleaned).strip()
    if not result:
        result = "\n".join(line.strip() for line in lines if line.strip())
    return result


def extract_snippet(text, query, length=420):
    text = re.sub(r"\s+", " ", clean_chunk_text(text)).strip()
    if not text:
        return ""
    query_tokens = [token for token in tokenize(query) if len(token) >= 2]
    positions = [text.lower().find(token) for token in query_tokens]
    positions = [position for position in positions if position >= 0]
    if positions:
        center = min(positions)
        start = max(0, center - length // 4)
    else:
        start = 0
    end = min(len(text), start + length)
    snippet = text[start:end].strip()
    if start:
        snippet = "…" + snippet
    if end < len(text):
        snippet += "…"
    return snippet


class SearchEngine:
    def __init__(self, chunks, bm25, vectorizer, matrix, meta):
        self.chunks = chunks
        self.bm25 = bm25
        self.vectorizer = vectorizer
        self.matrix = matrix
        self.meta = meta
        self.doc_tokens = bm25["doc_tokens"]
        self.df = bm25["df"]
        self.idf = bm25["idf"]
        self.avgdl = bm25["avgdl"]

    @classmethod
    def load(cls):
        chunks = [json.loads(line) for line in CHUNKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
        with BM25_PATH.open("rb") as handle:
            bm25 = pickle.load(handle)
        vectorizer = joblib.load(TFIDF_VECTORIZER_PATH)
        matrix = sparse.load_npz(TFIDF_MATRIX_PATH)
        meta = json.loads(INDEX_META_PATH.read_text(encoding="utf-8"))
        if len(chunks) != matrix.shape[0]:
            raise ValueError(f"chunk 数量与向量矩阵不一致: {len(chunks)} != {matrix.shape[0]}")
        return cls(chunks, bm25, vectorizer, matrix, meta)

    def stats(self):
        return {
            "chunks": len(self.chunks),
            "entries": sum(1 for chunk in self.chunks if chunk["kind"] == "entry"),
            "questions": sum(1 for chunk in self.chunks if chunk["kind"] == "question"),
            "pages": sum(1 for chunk in self.chunks if chunk["kind"] == "page"),
            "documents": self.meta.get("documents", 0),
            "knowledge_entries": self.meta.get("knowledge_entries", 0),
            "exam_entries": self.meta.get("exam_entries", 0),
            "question_entries": self.meta.get("question_entries", 0),
            "scorable_questions": self.meta.get("scorable_questions", 0),
        }

    def _auto_filters(self, query, source, content_type):
        sources_mentioned = [item for item in ["教材", "课件", "讲义"] if item in query]
        if source is None and len(sources_mentioned) == 1 and not any(word in query for word in ["比较", "区别", "差异", "共同"]):
            source = sources_mentioned[0]
        if source is None and "真题" in query:
            source = "往年真题"
        if content_type is None:
            if "真题" in query:
                content_type = "question"
            elif "考点" in query:
                content_type = "exam"
            elif any(word in query for word in ["知识点", "定义", "定理", "性质"]):
                content_type = "knowledge"
        return source, content_type

    def search(self, query, top_k=8, source=None, content_type=None, topic=None):
        query = query.strip()
        if not query:
            return []
        source, content_type = self._auto_filters(query, source, content_type)
        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        allowed = []
        for index, chunk in enumerate(self.chunks):
            if source and source not in chunk.get("source", []):
                continue
            if content_type and chunk.get("content_type") != content_type:
                continue
            if topic and topic not in chunk.get("topic", ""):
                continue
            allowed.append(index)
        if not allowed:
            return []

        allowed_set = set(allowed)
        filtered_doc_tokens = [self.doc_tokens[index] if index in allowed_set else [] for index in range(len(self.chunks))]
        bm25 = bm25_scores(query_tokens, filtered_doc_tokens, self.df, self.idf, self.avgdl)

        query_vector = self.vectorizer.transform([normalize_text(query)])
        cosine = np.asarray((self.matrix @ query_vector.T).todense()).ravel()
        for index in range(len(cosine)):
            if index not in allowed_set:
                cosine[index] = 0.0

        bm25_max = float(bm25.max()) if bm25.size else 0.0
        cosine_max = float(cosine.max()) if cosine.size else 0.0
        if bm25_max > 0:
            bm25 = bm25 / bm25_max
        if cosine_max > 0:
            cosine = cosine / cosine_max

        query_lower = normalize_text(query)
        query_phrase = re.sub(r"\s+", "", query_lower)
        ranked = []
        for index, chunk in enumerate(self.chunks):
            if index not in allowed_set:
                continue
            title = normalize_text(chunk.get("title", ""))
            title_tokens = set(tokenize(title))
            overlap = len(set(query_tokens) & title_tokens)
            title_boost = min(0.25, overlap * 0.03)
            if query_phrase and query_phrase in re.sub(r"\s+", "", title):
                title_boost += 0.2
            type_boost = 0.0
            if content_type and chunk.get("content_type") == content_type:
                type_boost += 0.05
            if chunk["kind"] in {"entry", "question"}:
                type_boost += 0.04
            score = 0.62 * float(bm25[index]) + 0.38 * float(cosine[index]) + title_boost + type_boost
            if score <= 0:
                continue
            ranked.append((score, index))
        ranked.sort(reverse=True)

        hits = []
        seen_entries = set()
        seen_signatures = set()
        for score, index in ranked:
            chunk = self.chunks[index]
            signature = (chunk.get("entry_id"), tuple(chunk.get("source", [])), chunk.get("title"))
            if chunk.get("entry_id"):
                if chunk["entry_id"] in seen_entries:
                    continue
                seen_entries.add(chunk["entry_id"])
            elif signature in seen_signatures:
                continue
            seen_signatures.add(signature)
            hits.append(
                {
                    "rank": len(hits) + 1,
                    "score": round(float(score), 6),
                    "id": chunk["id"],
                    "kind": chunk["kind"],
                    "content_type": chunk.get("content_type", "page"),
                    "entry_id": chunk.get("entry_id"),
                    "title": chunk["title"],
                    "topic": chunk.get("topic", ""),
                    "sources": chunk.get("source", []),
                    "doc_pages": chunk.get("doc_pages", []),
                    "related_entries": chunk.get("related_entries", []),
                    "status": chunk.get("status"),
                    "provenance": chunk.get("provenance"),
                    "style_profile": chunk.get("style_profile"),
                    "optional": chunk.get("optional", False),
                    "exam_type_by_source": chunk.get("exam_type_by_source", {}),
                    "snippet": extract_snippet(chunk.get("text", ""), query),
                    "content": clean_chunk_text(chunk.get("text", "")),
                    "text": chunk.get("text", ""),
                }
            )
            if len(hits) >= top_k:
                break
        return hits
