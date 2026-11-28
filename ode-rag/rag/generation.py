import shutil
import subprocess
from pathlib import Path

from .config import KIMI_CMD, ROOT


class GenerationError(RuntimeError):
    pass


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


def citation_labels(hit):
    labels = []
    for doc in hit.get("doc_pages", []):
        pages = compress_pages(doc.get("pages", []))
        page_part = f"PDF 第{pages}页" if pages else "原文"
        labels.append(f"{doc.get('source', '')}《{doc.get('title', '')}》{page_part}")
    return labels


def format_sources(hit):
    labels = citation_labels(hit)
    return "；".join(labels) if labels else "未标注页码"


def extractive_answer(question, hits):
    if not hits:
        return "没有检索到足够相关的材料。可以换用更具体的术语，或先查看知识库统计。"
    lines = [f"根据知识库中检索到的 {len(hits)} 条证据，最相关的内容如下：", ""]
    for hit in hits[:6]:
        title = hit["title"]
        types = " / ".join(hit.get("sources", [])) or "来源未标注"
        lines.append(f"- **{title}**（{types}；{format_sources(hit)}）")
        snippet = hit.get("snippet", "").strip()
        if snippet:
            lines.append(f"  - {snippet}")
    lines.extend(
        [
            "",
            "以上为检索式答案，只重组了命中的原文片段。需要连贯讲解时，可使用 Kimi 生成模式。",
        ]
    )
    return "\n".join(lines)


def build_prompt(question, hits):
    evidence = []
    for index, hit in enumerate(hits[:8], 1):
        text = (hit.get("content") or hit.get("text") or "").strip()
        if len(text) > 2600:
            text = text[:2600] + "…"
        evidence.append(
            f"[证据 {index}]\n"
            f"标题：{hit['title']}\n"
            f"来源：{'、'.join(hit.get('sources', []))}\n"
            f"引用：{format_sources(hit)}\n"
            f"内容：{text}"
        )
    return (
        "你是微分方程课程助教。只能依据下面的检索证据回答，不要补写证据中没有的数学结论。"
        "回答使用中文，先直接回答问题，再给出推理或步骤，最后列出证据来源。"
        "引用必须写成：[教材《常微分方程.pdf》PDF 第x页] 这样的形式。"
        "往年真题只证明过去出现过相应题型，不代表未来必考；回忆稿缺项或 needs_verification 状态必须明确保留，不得补成确定原题。"
        "如果证据不足以回答，明确说明证据不足。\n\n"
        f"问题：{question}\n\n"
        + "\n\n".join(evidence)
    )


def generate_with_kimi(question, hits, timeout=240):
    command = shutil.which(KIMI_CMD)
    if not command:
        raise GenerationError(f"未找到 Kimi CLI: {KIMI_CMD}")
    if not hits:
        raise GenerationError("没有可供生成回答的检索证据")
    prompt = build_prompt(question, hits)
    try:
        result = subprocess.run(
            [command, "-p", prompt, "--output-format", "text"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise GenerationError(f"Kimi 生成超时（{timeout}s）") from exc
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "").strip()
        raise GenerationError(message or "Kimi 生成失败")
    answer = (result.stdout or "").strip()
    if not answer:
        raise GenerationError("Kimi 返回空回答")
    return answer


def answer_question(question, hits, generate=False):
    if generate:
        try:
            return {
                "answer": generate_with_kimi(question, hits),
                "mode": "kimi",
                "warning": None,
            }
        except GenerationError as exc:
            return {
                "answer": extractive_answer(question, hits),
                "mode": "extractive-fallback",
                "warning": str(exc),
            }
    return {
        "answer": extractive_answer(question, hits),
        "mode": "extractive",
        "warning": None,
    }
