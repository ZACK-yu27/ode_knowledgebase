(() => {
  const $ = (selector) => document.querySelector(selector);
  const form = $("#search-form");
  const queryInput = $("#query");
  const sourceInput = $("#source");
  const typeInput = $("#type");
  const topicInput = $("#topic");
  const results = $("#results");
  const resultCount = $("#result-count");
  const answerPanel = $("#answer-panel");
  const answerBox = $("#answer");
  const answerMode = $("#answer-mode");
  const answerWarning = $("#answer-warning");
  const askButton = $("#ask-btn");
  const pageModal = $("#page-modal");
  const pageImage = $("#page-image");
  const pageTitle = $("#page-title");
  const pageMeta = $("#page-meta");
  let historyRecords = [];

  const escapeHTML = (value) => String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");

  const inlineMarkdown = (value) => escapeHTML(value)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer">$1</a>');

  function renderMarkdown(text) {
    const lines = String(text ?? "").split(/\r?\n/);
    const output = [];
    let listOpen = false;
    const closeList = () => {
      if (listOpen) {
        output.push("</ul>");
        listOpen = false;
      }
    };
    for (const raw of lines) {
      const line = raw.trimEnd();
      if (!line.trim()) {
        closeList();
        continue;
      }
      if (line.startsWith("### ")) {
        closeList();
        output.push(`<h3>${inlineMarkdown(line.slice(4))}</h3>`);
      } else if (line.startsWith("## ")) {
        closeList();
        output.push(`<h2>${inlineMarkdown(line.slice(3))}</h2>`);
      } else if (line.startsWith("# ")) {
        closeList();
        output.push(`<h1>${inlineMarkdown(line.slice(2))}</h1>`);
      } else if (/^\s*[-*]\s+/.test(line)) {
        if (!listOpen) {
          output.push("<ul>");
          listOpen = true;
        }
        output.push(`<li>${inlineMarkdown(line.replace(/^\s*[-*]\s+/, ""))}</li>`);
      } else if (/^\s*\d+\.\s+/.test(line)) {
        if (!listOpen) {
          output.push("<ul>");
          listOpen = true;
        }
        output.push(`<li>${inlineMarkdown(line.replace(/^\s*\d+\.\s+/, ""))}</li>`);
      } else if (line.startsWith("> ")) {
        closeList();
        output.push(`<blockquote>${inlineMarkdown(line.slice(2))}</blockquote>`);
      } else {
        closeList();
        output.push(`<p>${inlineMarkdown(line)}</p>`);
      }
    }
    closeList();
    return output.join("");
  }

  function pageLabels(hit) {
    const labels = [];
    for (const doc of hit.doc_pages || []) {
      for (const page of doc.pages || []) {
        labels.push({
          source: doc.source,
          title: doc.title,
          page,
          doc_id: doc.doc_id,
        });
      }
    }
    return labels;
  }

  function visualModelFor(entryId) {
    const models = {
      logistic: ["K025", "K030", "E016", "E017"],
      limit_cycle: ["K189", "K190", "K191", "E103"],
      pendulum: ["K023", "K138", "K181", "K182"],
    };
    return Object.entries(models).find(([, ids]) => ids.includes(entryId))?.[0] || null;
  }

  function renderHit(hit) {
    const sources = (hit.sources || []).map((source) => `<span class="badge">${escapeHTML(source)}</span>`).join("");
    const kindLabels = { exam: "考点", knowledge: "知识点", question: "真题" };
    const kindLabel = kindLabels[hit.content_type] || "页面";
    const shortId = hit.entry_id || hit.id || "";
    const optional = hit.optional ? '<span class="badge optional">选学/拓展</span>' : "";
    const verification = hit.status === "needs_verification" ? '<span class="badge optional">原文待核 · 不计分</span>' : "";
    const related = (hit.related_entries || []).length ? `<span class="badge">关联 ${escapeHTML(hit.related_entries.join("、"))}</span>` : "";
    const difficulty = hit.style_profile?.difficulty_anchor ? `<span class="badge" title="教师分析，非官方难度">难度锚点：${escapeHTML(hit.style_profile.difficulty_anchor)}</span>` : "";
    const cites = pageLabels(hit).slice(0, 8).map((item) => {
      return `<button class="cite-btn" data-doc="${item.doc_id}" data-page="${item.page}" data-title="${escapeHTML(item.title)}" data-source="${escapeHTML(item.source)}">${escapeHTML(item.source)} · p.${item.page}</button>`;
    }).join("");
    const visualModel = visualModelFor(hit.entry_id);
    const visualLink = visualModel ? `<a class="cite-btn" href="/visual?model=${visualModel}&entry=${shortId}">查看相图/解曲线</a>` : "";
    return `
      <article class="result-card">
        <div class="result-top">
          <div class="rank">${String(hit.rank).padStart(2, "0")}</div>
          <h3 class="result-title">${escapeHTML(hit.title)}</h3>
          <div class="score">score ${Number(hit.score).toFixed(3)}</div>
        </div>
        <div class="badges">
          <span class="badge kind">${kindLabel}${shortId ? " · " + escapeHTML(shortId) : ""}</span>
          ${sources}${optional}${verification}${related}${difficulty}
          ${hit.topic ? `<span class="badge">${escapeHTML(hit.topic)}</span>` : ""}
        </div>
        <div class="snippet">${escapeHTML(hit.snippet || "")}</div>
        <div class="citations">${cites || '<span class="muted">该条目没有页级定位</span>'}${visualLink}</div>
      </article>`;
  }

  function renderHits(hits) {
    if (!hits || !hits.length) {
      results.innerHTML = '<div class="empty">没有命中结果。尝试缩短问题或换用明确术语。</div>';
      resultCount.textContent = "0 条";
      return;
    }
    results.innerHTML = hits.map(renderHit).join("");
    resultCount.textContent = `${hits.length} 条证据`;
  }

  function currentFilters() {
    return {
      source: sourceInput.value || null,
      type: typeInput.value || null,
      topic: topicInput.value || null,
    };
  }

  async function runSearch(event) {
    if (event) event.preventDefault();
    const query = queryInput.value.trim();
    if (!query) return;
    results.innerHTML = '<div class="loading">> 正在检索 ...</div>';
    answerPanel.classList.add("hidden");
    const params = new URLSearchParams({ q: query, top: "10" });
    const filters = currentFilters();
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
    try {
      const response = await fetch(`/api/search?${params.toString()}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "检索失败");
      renderHits(data.hits);
      if (data.history_error) {
        resultCount.textContent += `；历史归档失败：${data.history_error}`;
      }
      loadHistory();
    } catch (error) {
      results.innerHTML = `<div class="empty">检索失败：${escapeHTML(error.message)}</div>`;
    }
  }

  async function askKimi() {
    const query = queryInput.value.trim();
    if (!query) return;
    answerPanel.classList.remove("hidden");
    answerMode.textContent = "KIMI GENERATION";
    answerWarning.classList.add("hidden");
    answerBox.innerHTML = '<div class="loading">> 正在调用 Kimi，基于检索证据生成回答 ...</div>';
    askButton.disabled = true;
    askButton.textContent = "生成中";
    try {
      const response = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ q: query, top: 6, generate: true, ...currentFilters() }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "生成失败");
      answerMode.textContent = data.mode === "kimi" ? "KIMI GENERATION" : "EXTRACTIVE FALLBACK";
      const warningParts = [data.warning, data.history_error ? `历史归档失败：${data.history_error}` : null].filter(Boolean);
      if (warningParts.length) {
        answerWarning.textContent = warningParts.join("；");
        answerWarning.classList.remove("hidden");
      } else {
        answerWarning.classList.add("hidden");
      }
      answerBox.innerHTML = renderMarkdown(data.answer);
      renderHits(data.hits || []);
      loadHistory();
    } catch (error) {
      answerMode.textContent = "ERROR";
      answerBox.innerHTML = `<div class="empty">生成失败：${escapeHTML(error.message)}</div>`;
    } finally {
      askButton.disabled = false;
      askButton.textContent = "Kimi 回答";
    }
  }

  function openPage(button) {
    const docId = button.dataset.doc;
    const page = button.dataset.page;
    const title = button.dataset.title || "PDF 原页";
    const source = button.dataset.source || "";
    pageTitle.textContent = title;
    pageMeta.textContent = `${source} · PDF 第 ${page} 页`;
    pageImage.src = `/api/page/${docId}/${page}.png`;
    pageModal.classList.remove("hidden");
  }

  function closePage() {
    pageModal.classList.add("hidden");
    pageImage.src = "";
  }

  async function loadStats() {
    try {
      const response = await fetch("/api/stats");
      const data = await response.json();
      const items = [
        `${data.documents} 份文档`,
        `${data.coverage?.pages || 662} 页`,
        `${data.knowledge_entries} 知识点`,
        `${data.exam_entries} 考点`,
        `${data.question_entries || 0} 道真题`,
        `${data.chunks} 检索块`,
      ];
      $("#stats").innerHTML = items.map((item) => `<span class="stat">${escapeHTML(item)}</span>`).join("");
    } catch {
      $("#stats").innerHTML = '<span class="stat">统计加载失败</span>';
    }
  }

  function renderHistory(records) {
    const container = $("#history");
    if (!records.length) {
      container.innerHTML = '<div class="empty">暂无历史记录。下一次检索或问答会自动写入学习周报。</div>';
      return;
    }
    container.innerHTML = records.map((record, index) => {
      const mode = record.mode === "search" ? "检索" : (record.answer_mode === "kimi" ? "Kimi 回答" : "抽取式回答");
      const entries = (record.entries || []).join("、") || "无命中条目";
      const title = record.topic || "课程检索";
      const summary = record.key_conclusion || "";
      return `
        <button type="button" class="history-item" data-history-index="${index}">
          <div class="history-top">
            <span class="history-time">${escapeHTML(record.date || "")} ${escapeHTML(record.time || "")}</span>
            <span class="mode-badge">${escapeHTML(mode)}</span>
          </div>
          <div class="history-query">${escapeHTML(record.query || "")}</div>
          <div class="history-meta">${escapeHTML(title)} · ${escapeHTML(entries)}</div>
          <div class="history-summary">${escapeHTML(summary)}</div>
          <div class="history-foot">已同步 learning-log/${escapeHTML(record.week || "")}.md</div>
        </button>`;
    }).join("");
  }

  async function loadHistory() {
    try {
      const response = await fetch("/api/history?limit=40");
      const records = await response.json();
      if (!response.ok) throw new Error(records.error || "历史加载失败");
      historyRecords = records;
      renderHistory(records);
    } catch (error) {
      $("#history").innerHTML = `<div class="empty">历史记录加载失败：${escapeHTML(error.message)}</div>`;
    }
  }

  function restoreHistory(index) {
    const record = historyRecords[index];
    if (!record) return;
    queryInput.value = record.query || "";
    const filters = record.filters || {};
    sourceInput.value = filters.source || "";
    typeInput.value = filters.type || "";
    topicInput.value = filters.topic || "";
    runSearch();
  }

  form.addEventListener("submit", runSearch);
  askButton.addEventListener("click", askKimi);
  results.addEventListener("click", (event) => {
    const button = event.target.closest(".cite-btn");
    if (button && button.tagName !== "A") openPage(button);
  });
  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      queryInput.value = chip.dataset.query;
      runSearch();
    });
  });
  $("#close-modal").addEventListener("click", closePage);
  pageModal.addEventListener("click", (event) => {
    if (event.target.dataset.close === "1") closePage();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closePage();
    if (event.key === "/" && document.activeElement !== queryInput) {
      event.preventDefault();
      queryInput.focus();
    }
  });
  $("#history-refresh").addEventListener("click", loadHistory);
  $("#history").addEventListener("click", (event) => {
    const item = event.target.closest(".history-item");
    if (item) restoreHistory(Number(item.dataset.historyIndex));
  });
  loadStats();
  loadHistory();
})();
