# FinText Intelligence

**Financial Text Analytics & AI-Assisted Annotation Pipeline**

**如果明天要复核这批预测，先给哪类文本安排更多人手？** 帖子的待复核率高达 95%，但评论占了 53 条待复核记录中的 34 条。按件数安排工作时，评论需要更多处理名额。要估算工时，还需记录每类文本的处理时间。

我把本科论文中的一批论坛文本整理成离线数据分析项目，从 340 条原始记录追踪到 285 条有效任务和 90 条去重成功预测。我负责跨表核对、数据质量检查、SQL 指标分析与可视化，交付了可追溯的分析报告、分层抽检建议和无需私有数据的运行示例。

**技术栈**　Python · Pandas · PyArrow · DuckDB · SQL · Matplotlib · Pytest

[分析报告](reports/round-03/analysis_report.md) · [65 项质量检查](reports/round-03/quality.md) · [聚合指标](reports/round-03/metrics.json) · [运行合成示例](#复现方式)

## 项目架构

![原始帖子与评论经核对形成 285 条任务，Gold 抽样与 AI 预测并行，预测进入复核队列，SQL 汇总后交付图表和报告](docs/diagrams/fintext-data-pipeline.v2.svg)

[放大 SVG](docs/diagrams/fintext-data-pipeline.v2.svg) · [Mermaid](docs/diagrams/fintext-data-pipeline.v2.mmd) · [可编辑 draw.io](docs/diagrams/fintext-data-pipeline.v2.drawio) · [视觉规范](docs/diagrams/STYLE_REFERENCE.md)

流程图中的四张图由分析程序生成。下文增加一张质量问题图。虚线连接 Gold 抽样与预测共同覆盖的 **69 条文档**，交集按文档键计算，无法说明标签一致性。

## 数据分析结果

| 类型 | 原始记录 | 清洗后有效任务 | 唯一成功预测 | 预测覆盖率 | 待复核 | 待复核率 |
|---|---:|---:|---:|---:|---:|---:|
| 帖子 | 77 | 22 | 20 | 90.91% | 19 | 95.00% |
| 评论 | 263 | 263 | 70 | 26.62% | 34 | 48.57% |
| **合计** | **340** | **285** | **90** | **31.58%** | **53** | **58.89%** |

历史导出中有 96 行成功记录，按文档键去重后有 90 条。覆盖率为 90/285，待复核率为 53/90。入队标志只反映流程状态，实际预测错误数未知。

Gold 抽样包含 200 条任务，其中 22 篇帖子、178 条评论。当前导出中非空人工标注数为 0，无法确认实际完成人工标注的数量。

## 业务发现

### 总体保留率为什么会掩盖帖子损失？

![帖子保留率 28.57%，评论 100%，总体 83.82%](docs/assets/portfolio/retention.svg)

评论占原始记录的 263/340，且全部保留，把总体保留率拉到 83.82%。帖子只保留 22/77。应单独检查被过滤的 55 篇帖子。历史预览将原因记为清洗后正文为空，无法还原具体是哪一步清洗造成的。

### 哪些任务需要回查来源？

![任务来源代码不匹配 117/285，评论在清洗层缺父帖 127/263](docs/assets/portfolio/data-quality-findings.svg)

- **分析对象**　117/285 条任务（41.05%）的来源代码与目标代码不同，其中 36 条有预测。建议保留两个字段并抽查文本讨论对象。仅凭代码差异不能判断文本无关。
- **评论语境**　127/263 条评论（48.29%）的父帖只在原始层可关联，复核时应保留查找原帖的入口。关联缺口无法说明模型当时看到了哪些上下文。

两项检查的统计单位不同，受影响的记录可能重叠。

### 哪些预测值得优先检查？

帖子和评论的预测覆盖率相差 64.29 个百分点。制定抽检计划时应按文本类型分层，避免用这 90 条预测直接代表全部 285 条任务。

![35 条立场不明预测全部入队，占 53 条待复核记录的 66.04%](docs/assets/portfolio/review.svg)

“立场不明”贡献了 35/53 的待复核量。可以先核实这组的主体与语境，再从未入队记录中抽样检查漏检。按立场和按文本类型是对同一队列的两种切分，不能相加。

<details>
<summary>查看日期分布与预测立场</summary>

![3 月 30 日记录 147 条，时区未确认](docs/assets/portfolio/daily.svg)

3 月 30 日占本批次清洗文本的 51.58%。需先核实每日采集完整性，才能解释峰值。

![90 条预测中立场不明 35 条、看空 30 条、中性 13 条、看多 12 条](docs/assets/portfolio/stance.svg)

“立场不明”占 38.89%，分析方向性观点时应单列。历史预测分布不能用来推断市场整体情绪。

</details>

[浏览 SVG 与 PNG](docs/assets/portfolio/) · [展示图生成脚本](scripts/render_portfolio.py)

## 技术实现

| Python 模块 | 解决的问题 |
|---|---|
| [sources.py](src/fintext/sources.py) | 验证来源、批次边界和 SHA-256 摘要，隔离缺失或校验失败的输入 |
| [quality.py](src/fintext/quality.py) | 检查字段、键、父帖关系和任务映射，核对去重预测、Gold 抽样与复核队列 |
| [metrics.py](src/fintext/metrics.py) | 只将分析所需列交给内存 DuckDB，按可用数据表运行查询 |
| [figures.py](src/fintext/figures.py) | 从汇总结果生成历史分析的四张 Matplotlib 图 |
| [analysis.py](src/fintext/analysis.py) | 串联校验、聚合、制图和报告导出，标明输入不足时无法计算的结果 |

六项独立查询分别回答以下问题。

| SQL | 分析问题 |
|---|---|
| [01_daily](sql/01_daily.sql) | 每个记录日期有多少帖子和评论？ |
| [02_retention](sql/02_retention.sql) | 各类原始记录保留了多少？ |
| [03_coverage](sql/03_coverage.sql) | 有效任务中多少能匹配到成功预测？ |
| [04_labels](sql/04_labels.sql) | 每个预测维度的标签如何分布？ |
| [05_review](sql/05_review.sql) | 按文本类型或预测立场分组，各有多少预测入队？ |
| [06_context](sql/06_context.sql) | 按清洗层父帖是否存在分组，评论的覆盖与复核情况有何差别？ |

[数据字典](docs/analysis/data_dictionary.md) · [输入契约](docs/analysis/data_contract.md) · [分析方法](docs/analysis/methodology.md) · [项目配置](pyproject.toml)

## 自动化验证

公开版通过 **21/21 项 Pytest 测试**，覆盖依赖检查、文件保护、去重和队列核对、六项 SQL 与端到端输出。按 SHA-256 清单验证输入文件，摘要不符的文件被隔离，受影响的指标标为不可用。

- **历史批次**　[质量报告](reports/round-03/quality.md)记录了 60 项通过、5 项告警、0 项失败。公开版提供汇总结果，不提供重算所需的明细。
- **合成批次**　用一篇合成帖子和一条合成评论连续运行两次，每次核验 17 个输入文件。两次生成的指标、质量报告、分析报告及四张 PNG 共 7 个文件逐字节相同。

## 模型评价

| Metric | Result |
|---|---|
| Accuracy | TBD |
| Precision | TBD |
| Recall | TBD |
| F1-score | TBD |
| Cohen's Kappa | TBD |

缺少可核验的完整人工真值及对应预测。模型评价需要冻结评估集和预测版本，标注者一致性还需要独立双标记录。详见[评价条件](docs/analysis/model_evaluation_status.md)。

## 复现方式

在仓库根目录使用 Bash、Python 3.12 和支持 `--python` 的宿主 pip。以下流程在 Linux x86_64、Python 3.12.3 上验证。使用临时虚拟环境并以可编辑模式安装，让程序从工作副本读取 SQL。安装依赖后，演示全程离线。

```bash
VENV_DIR="$(mktemp -d)"
python3 -m venv --without-pip "$VENV_DIR"
python3 -m pip --python "$VENV_DIR" install pip==26.3.1
source "$VENV_DIR/bin/activate"
python -m pip install -r docs/analysis/requirements.txt
python -m pip install -e .
python -m pip check
export MPLBACKEND=Agg
python -m fintext --help
python -m fintext doctor
python -m fintext doctor --profile data
python -m fintext analyze-batch --help
python -m pytest -q
```

`doctor` 检查模块是否可发现。继续在同一终端生成合成样本，运行完整分析并比较两次输出。输入和结果目录需为新路径，重复演示时请更换目录名。

```bash
python tests/generate_demo.py outputs/demo
python -m fintext analyze-batch --source-root outputs/demo/inputs --batch-id demo --checksums outputs/demo/checksums.tsv --output-dir outputs/run-1
python -m fintext analyze-batch --source-root outputs/demo/inputs --batch-id demo --checksums outputs/demo/checksums.tsv --output-dir outputs/run-2
diff -qr outputs/run-1 outputs/run-2
```

两次运行均应显示 `excluded` 为 0、`unavailable` 为空，且 `diff` 无输出。打开 `outputs/run-1/analysis_report.md` 查看示例报告。示例只有 2 条任务，历史批次结果见[单独的汇总报告](reports/round-03/analysis_report.md)。

## 局限与数据安全

本次仅分析 9 个有记录日期的单一历史批次。按文件记录日期分组，原始时区未知。部分来源代码与任务目标不匹配，部分评论缺少清洗后的父帖。预测只覆盖 31.58% 的任务，模型效果仍待独立验证。

仓库只提供分析代码、合成数据生成器、聚合结果和文档。原始帖子与评论、用户标识、完整预测、人工标注明细和私有配置均不公开。
