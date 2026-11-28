# 微分方程 RAG 知识库

基于 IMA 知识库「微分方程」的本地课程知识库。它把 **17 份课程 PDF、658 页原文**、**3 套往年真题、4 页、25 题**与已有的结构化知识点/考点清单结合，提供：

- 页面级原文检索
- 知识点、考点与往年题目检索
- 教材、课件、讲义、往年真题来源过滤
- 带 PDF 页码的证据
- 浏览器原页预览
- 可选 Kimi 生成式回答
- 逐题题型、风格与难度锚点，以及 `benchmark` CLI
- 检索/问答历史，自动同步到课程根目录 `learning-log/` 的周度日志与索引

> 课程级教学身份、满分训练规范、往年真题强制出题/考核协议和每轮会话归档规则见上级目录的 [AGENTS.md](../AGENTS.md)。真题蓝图位于 [past-exams/benchmark.md](../knowledge-base/past-exams/benchmark.md)，学习历史位于 [learning-log/](../learning-log/README.md)。

## 当前语料

| 来源 | 文档数 | 页数 | 文本页面 | 扫描/图像页面 |
|---|---:|---:|---:|---:|
| 教材 | 1 | 264 | 0 | 264 |
| 课件 | 7 | 317 | 317 | 0 |
| 讲义 | 9 | 77 | 77 | 0 |
| 往年真题 | 3 | 4 | 3 | 1 |
| **合计** | **20** | **662** | **397** | **265** |

### 知识块

| 类型 | 数量 | 说明 |
|---|---:|---|
| 结构化知识点 | 262 | 来自三来源规范化并集 |
| 结构化考点 | 134 | 含“原文明确/归纳”层级 |
| 结构化条目块 | 396 | 知识点与考点合计，不含真题 |
| 往年题目块 | 25 | 独立 `question` 类型；当前 23 题可计分、2 题待核 |
| 页面文本块 | 429 | 397 个有文本页面，长页拆块 |
| 检索块总数 | 850 | 条目块 + 题目块 + 页面块 |

真题不加入教材/课件/讲义的交集、并集统计。回忆版与手写稿保留证据等级和疑点；难度锚点是教师结构分析，不是官方说明。

教材是扫描件，没有文本层，因此：

- 教材内容通过结构化知识点/考点块参与检索，并保留 PDF 页码；
- 点击检索结果中的页码可在 Web 界面直接查看原页图像；
- 没有对 264 页扫描教材做 OCR。后续可在 `data/corpus/pages/` 中补充 OCR 文本并重建索引。

## 检索设计

当前为**完全离线混合检索**：

1. **BM25**
   - 中文 jieba 分词
   - 中文二元字符补充
   - 英文与公式标识符词项
2. **TF-IDF 字符 n-gram 向量**
   - `char_wb(2,4)` 稀疏向量
   - 对中文术语、英文术语、公式碎片都较稳健
3. **元数据过滤**
   - 来源：教材 / 课件 / 讲义
   - 类型：知识点 / 考点
   - 7 个数学主题
4. **规则重排**
   - 标题词命中
   - 完整短语命中
   - 考点/知识点类型加权
   - 条目块优先于重复页面块
5. **引用**
   - 每个结构化条目和页面块带文档、页码元数据
   - Web 界面可打开 PDF 原页

> 向量层目前是 TF-IDF 稀疏向量，不是神经 embedding。这样无需下载大模型即可离线运行。`rag/retrieval.py` 的接口可以后续替换成 BGE、m3e 或其他多语言向量模型。

## 可视化模块

现有知识库前端直接提供 `/visual` 页面：主页点击“打开可视化”，或在 Logistic、极限环、数学摆相关检索卡片中点击“查看相图/解曲线”。

### 三个视图

1. **主题覆盖热力图**
   - 7 个数学主题 × 教材/课件/讲义；
   - 按规范化条目数显示覆盖强度，并提供来源组合统计。
2. **交互式数学模型**
   - Logistic：方向场与解曲线；
   - 极限环：相平面轨迹与方向场；
   - 数学摆：角度—角速度相图。
3. **学习档案概览**
   - 按主题、ISO 周、回答模式统计历史；
   - 展示下次复习日期与最近记录；
   - 只读，查看页面不会产生新学习记录。

### API

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/visual` | 打开现有前端的可视化页面 |
| GET | `/api/visual/coverage` | 主题 × 来源覆盖数据 |
| GET | `/api/visual/history` | 学习历史统计 |
| GET | `/api/visual/phase?model=logistic&r=0.6&K=100&y0=20&t_end=20` | Logistic 解与方向场 |
| GET | `/api/visual/phase?model=limit_cycle&r0=0.5&theta0=0&t_end=20` | 极限环轨迹 |
| GET | `/api/visual/phase?model=pendulum&g=9.81&l=1&mu=0.1&m=1&theta0=0.8&omega0=0&t_end=20` | 数学摆相图 |

模型参数有限且经过校验。非法模型、负数/零容量、非有限参数返回 400。相关条目和 PDF 页码由 `entries.jsonl` 自动关联，前端可直接打开原页。

可视化不替代定理证明、条件检查或教材证据。没有明确模型和参数时不生成图；普通定义、证明、计算和检索不需要自动配图。

## 快速开始

课程根目录已经提供 `.venv`，直接依赖见 `requirements.txt`，完整传递依赖锁定在 `requirements.lock.txt`。依赖安装命令：

```powershell
# 在课程根目录
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
```

`restore_corpus.py` 额外需要系统 Node.js ≥ 18；`--kimi` 生成模式额外需要本机已登录的 Kimi CLI。这两项不是 Python 包，无法放进 venv。

在项目目录运行：

```powershell
cd ode-rag

# 1. 从 IMA 恢复 17 份课程 PDF 与逐页文本（需要系统 Node.js）
..\.venv\Scripts\python.exe scripts\restore_corpus.py

# 2. 首次导入三份本地真题原件；之后用 --reuse 幂等重建
..\.venv\Scripts\python.exe scripts\import_exams.py --official-2019 "19岭南学院微分方程.pdf" --recall-2025 "23级常微分方程期末考试题回忆版.pdf" --handwritten-image "cc4471bbd7da4370c2815e5f4c0c24a9.jpg"
..\.venv\Scripts\python.exe scripts\import_exams.py --reuse

# 3. 解析结构化条目、25 道题并生成检索块
..\.venv\Scripts\python.exe scripts\build_knowledge.py

# 4. 构建 BM25 + TF-IDF 混合索引
..\.venv\Scripts\python.exe scripts\build_index.py
```

若已经在当前终端激活 `.venv`，可以把 `..\.venv\Scripts\python.exe` 简写为 `python`。后续命令默认使用该虚拟环境。

## 使用方式

### 命令行检索

```bash
python run.py search "极限环存在性怎么判断"
python run.py search "Picard 定理的条件" --source 讲义 --type knowledge
python run.py search "格林函数" --topic 07_边值问题
python run.py search "稳定性" --json
python run.py search "往年真题 极限环" --source 往年真题 --type question
```

### 往年真题 Benchmark

```bash
python run.py benchmark
python run.py benchmark --paper PE2019
python run.py benchmark --question PE2025R-Q04
python run.py benchmark --paper PE2019 --json
```

该命令只读，不产生检索历史。输出每卷题量、可计分题量、主题与难度分布、K/E 映射和风格档案。后续 agent 出题必须为每题记录 `benchmark_basis` 并审计难度对齐，完整规则见上级 `AGENTS.md` 和 `../knowledge-base/past-exams/benchmark.md`。

### 检索式回答

```bash
python run.py ask "教材和课件对稳定性的讲法有什么区别"
```

默认返回“检索证据 + 抽取式摘要”，不会调用任何外部模型。

### Kimi 生成式回答

```bash
python run.py ask "为什么 Picard 定理需要 Lipschitz 条件？" --kimi
```

该模式会：

1. 先执行本地混合检索；
2. 只把命中的证据交给本机 `kimi -p`；
3. 要求回答按 `[来源《文档》PDF 第x页]` 格式引用；
4. 如果 Kimi 调用失败，自动返回抽取式答案并给出警告。

需要本机已安装并登录 Kimi CLI。可通过环境变量覆盖命令：

```bash
set ODE_RAG_KIMI_CMD=kimi
```

### Web 界面

```bash
python run.py serve --port 8765
```

浏览器打开 <http://127.0.0.1:8765>。

界面功能：

- 关键词/自然语言检索
- 来源、类型、主题过滤
- 结果评分与证据片段
- 点击页码打开 PDF 原页
- “Kimi 回答”按钮
- 历史记录面板：显示时间、模式、主题和条目编号，点击可恢复问题与筛选条件
- 像素风界面，移动端可缩放

### 历史记录

```bash
python run.py history --limit 20
```

每次 CLI 或 Web 检索/问答都会写入：

- `data/history/history.jsonl`：结构化历史记录；
- `../learning-log/YYYY-Www.md`：按 ISO 周追加的学习摘要；
- `../learning-log/index.md`：学习索引。

只保存问题、命中条目、页码、回答模式和摘要，不保存完整对话或整页教材。

### 统计

```bash
python run.py stats
```

## API

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/search?q=...&source=教材&type=exam&topic=05_非线性` | 混合检索并写入历史 |
| POST | `/api/ask` | 检索、回答并同步学习档案 |
| GET | `/api/history?limit=50` | 查询最近历史记录 |
| GET | `/api/stats` | 语料和索引统计 |
| GET | `/api/docs` | 20 份文档清单（17 份课程资料 + 3 套真题） |
| GET | `/api/page/<doc_id>/<page>.png` | 渲染 PDF 原页 |

`/api/ask` 请求示例：

```json
{
  "q": "极限环存在性怎么判断",
  "top": 6,
  "source": null,
  "type": "knowledge",
  "topic": "05_非线性",
  "generate": true
}
```

## 目录结构

```text
ode-rag/
├── README.md
├── run.py                    CLI 与 Web 启动入口
├── requirements.txt
├── config.example.env
├── rag/
│   ├── config.py             路径与运行配置
│   ├── ima.py                IMA OpenAPI 客户端
│   ├── knowledge.py          分册解析与检索块生成
│   ├── exam_corpus.py        真题原件、哈希、恢复与合并
│   ├── exam_questions.py     25 题解析、校验与风格档案
│   ├── retrieval.py          BM25 + TF-IDF + 过滤 + 重排
│   ├── generation.py         抽取式回答与 Kimi 生成
│   ├── history.py            JSONL 历史与 learning-log 周度同步
│   ├── visual_structured.py  覆盖与学习统计
│   ├── visual_math.py        数学模型与数值轨迹
│   └── server.py             Flask API
├── scripts/
│   ├── restore_corpus.py     恢复 17 份课程资料并合并本地真题
│   ├── import_exams.py       导入/重建三套真题
│   ├── build_knowledge.py    生成条目、题目与页面块
│   ├── build_index.py        构建混合索引
│   └── selfcheck.py          端到端自检
├── data/
│   ├── corpus/
│   │   ├── pdfs/             课程 PDF 与真题预览 PDF（本地保留）
│   │   ├── exams/            三份真题原件（本地保留，不提交 Git）
│   │   ├── pages/            每份文档的逐页文本 JSON
│   │   ├── manifest.json     20 份文档清单与哈希
│   │   ├── pages.jsonl       全部页面文本
│   │   └── coverage.json     662 页覆盖摘要
│   ├── exams/
│   │   ├── sources.json      真题原件登记与原始 SHA-256
│   │   ├── questions.jsonl   25 个结构化题目与风格档案
│   │   └── ima_sync.json     三份原件的 IMA 同步状态
│   ├── knowledge/
│   │   ├── entries.jsonl     396 个结构化 K/E 条目
│   │   ├── chunks.jsonl      850 个检索块
│   │   └── stats.json
│   ├── index/
│   │   ├── bm25.pkl
│   │   ├── tfidf_vectorizer.joblib
│   │   ├── tfidf_matrix.npz
│   │   └── meta.json
│   └── history/              用户检索/问答历史（不提交 Git）
│       └── history.jsonl
├── web/
│   ├── templates/index.html
│   ├── templates/visual.html
│   └── static/
│       ├── app.js
│       ├── visual.js
│       ├── style.css
│       └── visual.css
```

## 数据来源与可复现性

- 前 17 份课程 PDF 从 IMA 知识库「微分方程」动态获取；恢复脚本只把根目录的《常微分方程.pdf》识别为教材，避免根目录真题 PDF 混源。
- 三份真题原件由 `import_exams.py` 本地登记，`restore_corpus.py` 在恢复课程资料后通过 `exam_corpus.py` 幂等合并；二者不会相互覆盖。
- 三份真题原件另同步到 IMA 根目录，同步哈希见 `data/exams/ima_sync.json`；IMA 不会替代本地逐题档案。
- 默认报告目录为同级目录 `../knowledge-base`，可用 `ODE_RAG_REPORT_DIR` 覆盖。
- IMA 凭证由现有 `ima_api.cjs` 从用户配置读取，不写入项目文件；重新下载课程原文需要 Node.js 与已配置凭证。
- PDF、真题原件与索引不提交 Git；仓库保留可重建脚本、结构化文本和前端。

## 自检

```bash
python scripts/selfcheck.py
```

自检会验证：

- 20 份文档、662 页覆盖，doc 18–20 与三份原件 SHA-256
- 396 个 K/E 条目、25 个题目块、850 个总检索块；23 题当前可计分
- 非法题号、未知 K/E、越界页码和缺失风格字段会被拒绝
- IMA 根目录存在真题 PDF 时仍只恢复 17 份课程资料
- 每个页码引用均在文档页数范围内
- 11 组课程/真题问题的前 5 条召回及真题来源过滤
- Flask 首页、检索 API、课程与真题 PDF 原页渲染
- 检索与问答各产生一条历史，JSONL、周度学习日志和索引同步一致
- 覆盖图、学习统计和三个数学模型接口，以及非法参数处理

当前结果：

```json
{"status":"PASS","documents":20,"pages":662,"chunks":850,"question_entries":25,"scorable_questions":23,"queries":11,"server":"OK","history_records":2,"learning_log_sync":"OK","visual_api":"OK","visual_models":3}
```

Kimi 生成链路也已用真实问题验证，能返回带教材/课件页码引用的回答。

## 已知限制

- 教材 264 页暂未 OCR；教材细节依赖已有结构化条目，而不是原始页面全文。
- TF-IDF 向量不是神经语义向量，同义改写召回的稳定性弱于 BGE/m3e 等模型。
- Kimi 生成模式需要本机 Kimi CLI 登录；默认抽取式回答不会调用外部服务。
- 页面预览按需从 PDF 渲染，首次打开会稍慢。
- 当前是本地单用户服务，没有认证、限流和多用户隔离。

## 后续可扩展

1. 对教材做 OCR/视觉转写，补全 264 页页面文本。
2. 增加神经 embedding 和多语言重排模型。
3. 把“交集/并集/完整清单”做成结构化查询 API。
4. 增加对话历史、按主题生成复习提纲、错题本。
5. 部署为内网服务时加入认证和审计。
