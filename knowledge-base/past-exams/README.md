# 微分方程往年期末真题

本目录保存三套往年期末材料的**逐题规范化档案**，并与 `ode-rag/data/exams/` 的结构化题目、原件哈希和 IMA 同步状态配套。

## 试卷索引

| 试卷 | 题数 | 证据性质 | 原卷信息 | 档案 |
|---|---:|---|---|---|
| 2019–2020 学年岭南学院 A 卷 | 8 | 正式试卷 | 100 分，闭卷 120 分钟 | [逐题档案](2019-2020-lingnan-A.md) |
| 2023 级期末考试题回忆版 | 9 | 回忆版 | 文件标注 2025-01-14；总分和时长未知 | [逐题档案](2025-01-14-grade2023-recall.md) |
| 手写真题稿（年份待核） | 8 | 手写回忆材料 | 年份、总分和时长未知 | [逐题档案](undated-handwritten-image-01.md) |
| **合计** | **25** |  |  | [Benchmark 蓝图](benchmark.md) |

## IMA 同步

三份原件已按原文件名同步到 IMA「微分方程」知识库根目录：

- `19岭南学院微分方程.pdf`
- `23级常微分方程期末考试题回忆版.pdf`
- `cc4471bbd7da4370c2815e5f4c0c24a9.jpg`

同步记录与 SHA-256 见 `ode-rag/data/exams/ima_sync.json`。恢复脚本已用实际上传后的目录验证：根目录真题 PDF 不会被误识别为教材。

## 使用边界

- 真题是第四类来源“往年真题”，不加入教材、课件、讲义的三来源交集/并集统计。
- `official_paper`、`recall`、`handwritten_recall` 的证据等级不同；后两者不能冒充官方原卷。
- `verified` 表示题干已有可核对依据；`needs_verification` 表示缺项或文字仍待核，不进入可计分 benchmark。
- 难度锚点、计算量、综合度和关联 K/E 是教师分析，不是命题教师公布的说明。
- 三套材料用于对齐出题风格与训练难度，不代表今年必考，不提供虚构命题概率。
- 原卷未提供参考答案和逐题分值；任何后续解析或量规必须标为“非官方教师解析”。

## 训练入口

- 完整出题、考察和复盘规则：根目录 `AGENTS.md` 的“往年真题 Benchmark”章节。
- 逐题映射、跨卷分布和难度锚点：[benchmark.md](benchmark.md)。
- 本地检索：在 `ode-rag/` 下运行 `../.venv/Scripts/python.exe run.py search "往年真题 极限环" --source 往年真题 --type question`。
- 查看结构化蓝图：`../.venv/Scripts/python.exe run.py benchmark`。
