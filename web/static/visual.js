(() => {
  const $ = (selector) => document.querySelector(selector);
  const state = { coverage: null, learning: null, phase: null };
  const paramSpec = {
    logistic: [
      ["r", "增长率 r", 0.01], ["K", "承载量 K", 1], ["y0", "初值 y₀", 1], ["t_end", "终止时间", 1],
    ],
    limit_cycle: [
      ["r0", "初始半径 r₀", 0.05], ["theta0", "初始角度 θ₀", 0.1], ["t_end", "终止时间", 1],
    ],
    pendulum: [
      ["g", "重力加速度 g", 0.1], ["l", "摆长 l", 0.1], ["mu", "阻尼 μ", 0.05],
      ["m", "质量 m", 0.1], ["theta0", "初始角度 θ₀", 0.1], ["omega0", "初始角速度 ω₀", 0.1], ["t_end", "终止时间", 1],
    ],
  };
  let currentView = "coverage";
  let currentModel = "logistic";
  let focusEntry = null;

  function escapeHTML(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;").replaceAll("'", "&#039;");
  }

  async function fetchJSON(url) {
    const response = await fetch(url);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `请求失败 ${response.status}`);
    return data;
  }

  function switchView(view) {
    currentView = view;
    document.querySelectorAll(".tab").forEach((button) => button.classList.toggle("active", button.dataset.view === view));
    document.querySelectorAll(".visual-view").forEach((section) => section.classList.add("hidden"));
    $(`#view-${view}`).classList.remove("hidden");
    if (view === "coverage") {
      state.coverage = null;
      loadCoverage();
    }
    if (view === "math") loadPhase();
    if (view === "history") {
      state.learning = null;
      loadLearning();
    }
  }

  async function loadCoverage() {
    if (state.coverage) {
      renderCoverage(state.coverage);
      return;
    }
    try {
      state.coverage = await fetchJSON("/api/visual/coverage");
      renderCoverage(state.coverage);
    } catch (error) {
      $("#coverage-chart").innerHTML = `<div class="empty">覆盖数据加载失败：${escapeHTML(error.message)}</div>`;
    }
  }

  function svgNode(tag, attrs = {}, text = null) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
    if (text !== null) node.textContent = text;
    return node;
  }

  function renderCoverage(data) {
    const totals = data.totals;
    $("#coverage-summary").innerHTML = [
      `${totals.entries} 个条目`, `${totals.knowledge} 知识点`, `${totals.exams} 考点`,
      `教材 ${totals.by_source.教材}`, `课件 ${totals.by_source.课件}`, `讲义 ${totals.by_source.讲义}`,
    ].map((item) => `<span class="stat">${escapeHTML(item)}</span>`).join("");

    const svg = svgNode("svg", { class: "coverage-svg", viewBox: `0 0 940 ${100 + data.topics.length * 54}`, role: "img" });
    const colX = { 教材: 410, 课件: 560, 讲义: 710 };
    svg.appendChild(svgNode("text", { x: 12, y: 24, fill: "#70f0a8", "font-size": 13 }, "主题 / 来源"));
    Object.entries(colX).forEach(([source, x]) => svg.appendChild(svgNode("text", { x, y: 24, fill: "#ffd166", "font-size": 13, "text-anchor": "middle" }, source)));
    const max = Math.max(...data.topics.flatMap((topic) => Object.values(topic.counts)), 1);
    data.topics.forEach((topic, index) => {
      const y = 58 + index * 54;
      const label = topic.name.length > 28 ? topic.name.slice(0, 27) + "…" : topic.name;
      svg.appendChild(svgNode("text", { x: 12, y: y + 13, fill: "#c8e6d9", "font-size": 12 }, `${topic.id} · ${label}`));
      ["教材", "课件", "讲义"].forEach((source) => {
        const count = topic.counts[source];
        const ratio = count / max;
        svg.appendChild(svgNode("rect", {
          x: colX[source] - 48, y: y - 4, width: 96, height: 28,
          fill: `rgba(112,240,168,${0.12 + 0.78 * ratio})`, stroke: "#276a59", "stroke-width": 1,
        }));
        svg.appendChild(svgNode("text", { x: colX[source], y: y + 14, fill: ratio > 0.5 ? "#03150d" : "#b8d5cd", "font-size": 13, "text-anchor": "middle" }, `${count}`));
      });
    });
    $("#coverage-chart").replaceChildren(svg);

    const membership = Object.entries(data.set_membership).sort((a, b) => b[1] - a[1]);
    $("#coverage-membership").innerHTML = membership.map(([key, count]) =>
      `<div class="membership-item"><strong>${count}</strong>${escapeHTML(key)}</div>`
    ).join("");
  }

  function renderParams() {
    const spec = paramSpec[currentModel];
    $("#math-params").innerHTML = spec.map(([name, label, step]) => {
      const value = state.phase?.model === currentModel ? state.phase.params[name] : "";
      return `<label class="param-field">${escapeHTML(label)}<input name="${name}" type="number" step="${step}" value="${value}"></label>`;
    }).join("");
  }

  async function loadPhase() {
    const error = $("#math-error");
    error.classList.add("hidden");
    const newModel = !state.phase || state.phase.model !== currentModel;
    try {
      if (newModel) {
        state.phase = await fetchJSON(`/api/visual/phase?model=${currentModel}`);
        renderParams();
      }
      const inputs = Object.fromEntries([...document.querySelectorAll("#math-params input")].map((input) => [input.name, input.value]));
      const params = new URLSearchParams({ model: currentModel, ...inputs });
      const data = await fetchJSON(`/api/visual/phase?${params.toString()}`);
      state.phase = data;
      renderPhase(data);
    } catch (error) {
      const canvas = $("#phase-canvas");
      if (canvas) {
        const ctx = canvas.getContext("2d");
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.fillStyle = "#ff7b89";
        ctx.font = "14px monospace";
        ctx.fillText("当前参数无法生成图形，请调整后重试", 24, 36);
      }
      error.textContent = error.message;
      error.classList.remove("hidden");
    }
  }

  function renderPhase(data) {
    $("#math-title").textContent = data.title;
    $("#math-formula").textContent = data.formula;
    $("#math-notes").innerHTML = `<ul>${(data.notes || []).map((note) => `<li>${escapeHTML(note)}</li>`).join("")}</ul>`;
    const focusText = focusEntry ? ` · 当前卡片条目：<code>${escapeHTML(focusEntry)}</code>` : "";
    $("#math-related").innerHTML = `关联条目：${(data.related_entries || []).map((entry) => `<code>${escapeHTML(entry)}</code>`).join(" · ")}${focusText}`;
    const citations = [];
    for (const doc of data.doc_pages || []) {
      for (const page of (doc.pages || []).slice(0, 6)) {
        citations.push(`<a class="cite-btn" href="/api/page/${doc.doc_id}/${page}.png" target="_blank" rel="noreferrer">${escapeHTML(doc.source)}《${escapeHTML(doc.title)}》PDF p.${page}</a>`);
      }
    }
    $("#math-citations").innerHTML = citations.join("");
    drawPhase(data);
  }

  function drawPhase(data) {
    const canvas = $("#phase-canvas");
    const ratio = window.devicePixelRatio || 1;
    const width = Math.max(640, canvas.clientWidth || canvas.parentElement.clientWidth || 900);
    const height = Math.round(width * 0.56);
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.fillStyle = "#04111a";
    ctx.fillRect(0, 0, width, height);

    const margin = { left: 64, right: 22, top: 24, bottom: 52 };
    const plotW = width - margin.left - margin.right;
    const plotH = height - margin.top - margin.bottom;
    const all = [...data.trajectory, ...data.field];
    let xmin = Math.min(...all.map((p) => p.x));
    let xmax = Math.max(...all.map((p) => p.x));
    let ymin = Math.min(...all.map((p) => p.y));
    let ymax = Math.max(...all.map((p) => p.y));
    if (data.model === "logistic") {
      xmin = 0;
      xmax = data.params.t_end;
      ymin = Math.min(0, ymin);
      ymax = Math.max(data.params.K, ymax);
    }
    if (xmax === xmin) { xmax += 1; xmin -= 1; }
    if (ymax === ymin) { ymax += 1; ymin -= 1; }
    const padX = (xmax - xmin) * 0.05;
    const padY = (ymax - ymin) * 0.08;
    xmin -= padX; xmax += padX; ymin -= padY; ymax += padY;
    if (data.model === "logistic") {
      ymin = Math.max(0, ymin);
    }
    const mapX = (x) => margin.left + ((x - xmin) / (xmax - xmin)) * plotW;
    const mapY = (y) => margin.top + plotH - ((y - ymin) / (ymax - ymin)) * plotH;
    const format = (value) => {
      if (value === 0) return "0";
      if (Math.abs(value) >= 1000) return value.toExponential(1);
      if (Math.abs(value) < 0.01) return value.toFixed(3);
      return value.toFixed(2).replace(/\.00$/, "");
    };

    ctx.strokeStyle = "#143d46";
    ctx.lineWidth = 1;
    ctx.fillStyle = "#719b91";
    ctx.font = "11px monospace";
    for (let i = 0; i <= 5; i++) {
      const x = margin.left + (plotW * i) / 5;
      const y = margin.top + (plotH * i) / 5;
      ctx.beginPath(); ctx.moveTo(x, margin.top); ctx.lineTo(x, margin.top + plotH); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(margin.left, y); ctx.lineTo(margin.left + plotW, y); ctx.stroke();
      ctx.fillText(format(xmin + (xmax - xmin) * i / 5), x - 16, height - 30);
      ctx.fillText(format(ymax - (ymax - ymin) * i / 5), 12, y + 4);
    }
    const axisLabels = { logistic: ["t", "y"], limit_cycle: ["x", "y"], pendulum: ["θ", "ω"] };
    const [xLabel, yLabel] = axisLabels[data.model];
    ctx.fillStyle = "#9cc9bb";
    ctx.fillText(xLabel, width - 30, height - 10);
    ctx.fillText(yLabel, 14, 17);

    const scaleX = plotW / (xmax - xmin);
    const scaleY = plotH / (ymax - ymin);
    function arrow(x, y, dx, dy) {
      const px = dx * scaleX;
      const py = dy * scaleY;
      const speed = Math.hypot(px, py);
      if (speed < 1e-9) return;
      const angle = Math.atan2(-py, px);
      const size = 5 + Math.min(8, Math.log1p(speed) * 1.5);
      const x2 = x + Math.cos(angle) * size;
      const y2 = y - Math.sin(angle) * size;
      ctx.strokeStyle = "rgba(123,200,246,.45)";
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x2, y2); ctx.stroke();
      const wing1 = angle + Math.PI * 0.82;
      const wing2 = angle - Math.PI * 0.82;
      ctx.beginPath();
      ctx.moveTo(x2, y2); ctx.lineTo(x2 + Math.cos(wing1) * 3, y2 - Math.sin(wing1) * 3);
      ctx.moveTo(x2, y2); ctx.lineTo(x2 + Math.cos(wing2) * 3, y2 - Math.sin(wing2) * 3);
      ctx.stroke();
    }
    data.field.forEach((point) => arrow(mapX(point.x), mapY(point.y), point.dx, point.dy));

    if (data.model === "limit_cycle") {
      ctx.save();
      ctx.setLineDash([5, 4]);
      ctx.strokeStyle = "#ffd166";
      ctx.lineWidth = 2;
      ctx.beginPath();
      for (let i = 0; i <= 180; i++) {
        const angle = (i / 180) * Math.PI * 2;
        const x = mapX(Math.cos(angle));
        const y = mapY(Math.sin(angle));
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.closePath(); ctx.stroke();
      ctx.restore();
    }
    if (data.model === "logistic") {
      [0, data.params.K].forEach((level) => {
        ctx.save(); ctx.setLineDash([5, 4]); ctx.strokeStyle = "#ffd166"; ctx.beginPath();
        ctx.moveTo(mapX(0), mapY(level)); ctx.lineTo(mapX(data.params.t_end), mapY(level)); ctx.stroke(); ctx.restore();
      });
    }

    ctx.strokeStyle = "#70f0a8";
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    data.trajectory.forEach((point, index) => {
      const x = mapX(point.x);
      const y = mapY(point.y);
      if (index === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
    const first = data.trajectory[0];
    const last = data.trajectory[data.trajectory.length - 1];
    for (const [point, color] of [[first, "#7bc8f6"], [last, "#ff7b89"]]) {
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.arc(mapX(point.x), mapY(point.y), 4, 0, Math.PI * 2); ctx.fill();
    }
    ctx.fillStyle = "#7bc8f6"; ctx.fillText("起点", mapX(first.x) + 8, mapY(first.y) - 8);
    ctx.fillStyle = "#ff7b89"; ctx.fillText("终点", mapX(last.x) + 8, mapY(last.y) + 15);
  }

  async function loadLearning() {
    if (state.learning) {
      renderLearning(state.learning);
      return;
    }
    try {
      state.learning = await fetchJSON("/api/visual/history");
      renderLearning(state.learning);
    } catch (error) {
      $("#history-summary").innerHTML = `<div class="empty">学习档案加载失败：${escapeHTML(error.message)}</div>`;
    }
  }

  function renderLearning(data) {
    const modeCount = Object.values(data.by_mode).reduce((a, b) => a + b, 0);
    $("#history-summary").innerHTML = [
      `${data.total} 条记录`, `${Object.keys(data.by_topic).length} 个主题`, `${Object.keys(data.by_week).length} 周有记录`, `${modeCount} 次检索/问答`,
    ].map((item) => `<span class="stat">${escapeHTML(item)}</span>`).join("");
    renderBars("#history-topics", data.by_topic);
    renderBars("#history-weeks", data.by_week, true);
    const reviews = data.next_reviews || [];
    $("#history-reviews").innerHTML = reviews.length ? `<table><thead><tr><th>主题</th><th>下次复习</th></tr></thead><tbody>${reviews.map((item) => `<tr><td>${escapeHTML(item.topic)}</td><td>${escapeHTML(item.next_review)}</td></tr>`).join("")}</tbody></table>` : '<div class="empty">暂无复习日期</div>';
    const recent = data.recent || [];
    $("#history-recent").innerHTML = recent.length ? `<table><thead><tr><th>时间</th><th>问题</th><th>条目</th><th>复习</th></tr></thead><tbody>${recent.map((record) => `<tr><td>${escapeHTML(record.date)} ${escapeHTML(record.time)}</td><td>${escapeHTML(record.query)}</td><td>${escapeHTML((record.entries || []).join("、"))}</td><td>${escapeHTML(record.next_review)}</td></tr>`).join("")}</tbody></table>` : '<div class="empty">暂无历史记录</div>';
  }

  function renderBars(selector, values, sortByLabel = false) {
    const entries = Object.entries(values || {}).sort(sortByLabel ? (a, b) => a[0].localeCompare(b[0]) : (a, b) => b[1] - a[1]);
    const max = Math.max(...entries.map(([, count]) => count), 1);
    $(selector).innerHTML = entries.length ? entries.map(([label, count]) => `
      <div class="bar-row">
        <div class="bar-label" title="${escapeHTML(label)}">${escapeHTML(label)}</div>
        <div class="bar-track"><div class="bar-fill" style="width:${(count / max) * 100}%"></div></div>
        <div class="bar-value">${count}</div>
      </div>`).join("") : '<div class="empty">暂无数据</div>';
  }

  document.querySelectorAll(".tab").forEach((button) => button.addEventListener("click", () => switchView(button.dataset.view)));
  $("#model-select").addEventListener("change", (event) => {
    currentModel = event.target.value;
    focusEntry = null;
    state.phase = null;
    renderParams();
    loadPhase();
  });
  $("#recalculate").addEventListener("click", loadPhase);
  window.addEventListener("resize", () => { if (state.phase && currentView === "math") drawPhase(state.phase); });

  const urlModel = new URLSearchParams(location.search).get("model");
  focusEntry = new URLSearchParams(location.search).get("entry");
  if (urlModel && paramSpec[urlModel]) {
    currentModel = urlModel;
    $("#model-select").value = currentModel;
    switchView("math");
  } else {
    switchView("coverage");
  }
  loadCoverage();
  loadLearning();
})();
