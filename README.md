# FinText Intelligence

**股吧里的分歧，能否帮助解释 A 股短期收益的变化？**

两只股票的平均情绪都接近零，一只可能以中性评论为主，另一只却可能多空交锋激烈。仅看平均值，很难区分这两种讨论。这个项目把分析单位从单条帖评转为**一只股票在一个交易日的讨论**，分别考察观点方向、反驳关系和证据分歧。

| 研究样本 · 2026 年 3 月 | 原始帖评 | 有效文本 | 清洗保留率 | 股票—交易日观测 |
|---|---:|---:|---:|---:|
| 定向选取 4 只 A 股 | 20,154 条 | 14,548 条 | 72.18% | 88 个 |

[Repository Structure](#repository-structure) · [样本与清洗](#sample) · [标签与指标](#features) · [分析与发现](#findings) · [工程验证](#engineering) · [图表与复现](#复现方式)

## Repository Structure

从 [`pipeline.py`](src/fintext/pipeline.py) 查看离线流程，从 [`metrics.py`](src/fintext/metrics.py) 追踪 SQL 指标的计算。运行合成示例请看[复现方式](#复现方式)。

```text
fintext-intelligence/
|-- src/fintext/       # Python 核心包
|   |-- __main__.py    # 命令行入口
|   |-- pipeline.py    # 组织清洗、预标注与质量核验
|   |-- metrics.py     # 调用 DuckDB 执行 SQL
|   `-- analysis.py    # 汇总结果并生成报告
|-- sql/               # 六组分析查询
|-- tests/             # 合成数据与自动化测试
|-- scripts/           # 来源核验与图表生成
|-- docs/              # 数据契约、研究图表与可编辑图源
`-- reports/round-03/  # 独立工程批次的聚合结果
```

<details>
<summary>展开完整目录树、模块职责与 SQL 说明</summary>

```text
fintext-intelligence/
|-- README.md
|-- pyproject.toml
|-- .gitignore
|-- src/
|   `-- fintext/
|       |-- __init__.py
|       |-- __main__.py
|       |-- analysis.py
|       |-- annotation.py
|       |-- doctor.py
|       |-- evaluation.py
|       |-- figures.py
|       |-- ingestion.py
|       |-- metrics.py
|       |-- pipeline.py
|       |-- processing.py
|       |-- quality.py
|       |-- replay.py
|       |-- risk.py
|       `-- sources.py
|-- sql/
|   |-- 01_daily.sql
|   |-- 02_retention.sql
|   |-- 03_coverage.sql
|   |-- 04_labels.sql
|   |-- 05_review.sql
|   `-- 06_context.sql
|-- tests/
|   |-- generate_demo.py
|   |-- test_analysis.py
|   |-- test_doctor.py
|   |-- test_pipeline.py
|   `-- test_source_audit.py
|-- scripts/
|   |-- audit_sources.py
|   `-- render_portfolio.py
|-- docs/
|   |-- analysis/
|   |   |-- data_contract.md
|   |   |-- data_dictionary.md
|   |   |-- methodology.md
|   |   |-- model_evaluation_status.md
|   |   `-- requirements.txt
|   |-- assets/
|   |   |-- research/
|   |   |   |-- 01-sample.svg
|   |   |   |-- 02-design.drawio
|   |   |   |-- 02-design.mmd
|   |   |   |-- 02-design.svg
|   |   |   |-- 03-labels.svg
|   |   |   |-- 04-features.svg
|   |   |   |-- 05-volume.svg
|   |   |   `-- 06-coverage-by-date.svg
|   |   `-- portfolio/
|   |       |-- daily.png
|   |       |-- daily.svg
|   |       |-- data-quality-findings.png
|   |       |-- data-quality-findings.svg
|   |       |-- retention-coverage-v4.png
|   |       |-- retention-coverage-v4.svg
|   |       |-- retention.png
|   |       |-- retention.svg
|   |       |-- review.png
|   |       |-- review.svg
|   |       |-- stance.png
|   |       `-- stance.svg
|   |-- diagrams/
|   |   |-- STYLE_REFERENCE.md
|   |   |-- fintext-annotation-v4.drawio
|   |   |-- fintext-annotation-v4.mmd
|   |   |-- fintext-annotation-v4.svg
|   |   |-- fintext-data-pipeline.v2.drawio
|   |   |-- fintext-data-pipeline.v2.mmd
|   |   |-- fintext-data-pipeline.v2.svg
|   |   |-- fintext-pipeline-v4.drawio
|   |   |-- fintext-pipeline-v4.mmd
|   |   |-- fintext-pipeline-v4.svg
|   |   |-- fintext-traceability-v4.drawio
|   |   |-- fintext-traceability-v4.mmd
|   |   `-- fintext-traceability-v4.svg
|   `-- portfolio/
|       |-- render_coverage_v4.py
|       `-- render_research.py
`-- reports/
    `-- round-03/
        |-- analysis_report.md
        |-- metrics.json
        `-- quality.md
```

### Core Python Package

[核心包](src/fintext/)按文档键串联离线处理的各个环节。

| 环节 | 模块职责 |
|---|---|
| 运行入口 | `__init__.py` 声明版本，`__main__.py` 提供命令行入口，`doctor.py` 检查 Python 版本与依赖可用性。 |
| 导入与清洗 | `sources.py` 校验批次文件摘要并解析数据，`ingestion.py` 从已有导出中提取帖评字段，`processing.py` 清理正文、去重选版并建立主帖关联和任务映射。 |
| 预标注与复核 | `annotation.py` 构建提示、解析响应并校验标签，`risk.py` 识别歧义与立场冲突，给出复核原因和优先级。 |
| 流程与回放 | `pipeline.py` 组织合成演示或离线回放，记录运行清单。`replay.py` 核对授权历史批次，生成脱敏快照。 |
| 质量与评价 | `quality.py` 核对主键、任务、预测及队列。`evaluation.py` 根据人工裁决或独立双标计算相应指标，证据不足时保留 TBD。 |
| 汇总与交付 | `metrics.py` 调用 DuckDB 执行 SQL，`figures.py` 从聚合结果绘图，`analysis.py` 组织批次分析并导出报告。 |

### SQL Analytics

[六组查询](sql/)按各自的统计单位汇总。

| 查询 | 回答的问题 |
|---|---|
| `01_daily.sql` | 每个记录日期有多少条清洗后的帖子和评论？ |
| `02_retention.sql` | 各类原始记录有多少比例通过清洗？ |
| `03_coverage.sql` | 有效任务中有多少文档存在成功预测？ |
| `04_labels.sql` | 去重后的预测在每个标签维度如何分布？ |
| `05_review.sql` | 分文本类型和预测立场看，各组有多少预测进入复核队列？ |
| `06_context.sql` | 按清洗层能否关联主帖分组，评论的预测数和复核率有何差异？ |

### Testing

[测试目录](tests/)中的 `generate_demo.py` 生成合成批次。自动化测试覆盖环境诊断、来源完整性、离线流程、异常处理及 SQL 汇总。

### Documentation and Visual Assets

- [分析文档](docs/analysis/)收录数据契约、字段字典、统计方法、评价状态和依赖清单。
- [研究图表](docs/assets/research/)收录论文图表及独立批次的日期分布图。[工程图表](docs/assets/portfolio/)展示清洗、覆盖、质量和复核情况。
- [架构图](docs/diagrams/)展示处理流程、标注校验与数据追踪。`.svg` 用于展示，`.drawio` 和 Mermaid `.mmd` 是可编辑源文件。
- [绘图脚本](docs/portfolio/)重建研究图、日期图和覆盖率对比图。[辅助脚本](scripts/)用于核对来源清单和绘制工程汇总图。

### Reports

[独立批次报告](reports/round-03/)包含分析解读 `analysis_report.md`、聚合指标 `metrics.json` 和质量检查明细 `quality.md`。

</details>

<a name="sample"></a>

## 样本如何进入分析

论文采用东方财富股吧的帖子和评论，以及 Tushare 日频行情。先筛选关注度较高的股票，再结合短期价格动量和讨论分化特征选样，观察窗口为 **2026 年 3 月 1 日至 31 日**。这种设计便于比较不同讨论环境，结论限于所选股票与月份。

![表 6 各股原始帖评、清洗后有效总数和保留率。协鑫集成 73.61%，立讯精密 71.90%，大东南 71.03%，康盛股份 71.98%。](docs/assets/research/01-sample.svg)

**康盛股份贡献的有效文本最多，协鑫集成的保留率最高。** 两个问题需要分别看有效条数和组内比例。总体保留率按 14,548 ÷（4,986 帖 + 15,168 评论）计算。表 6 仅报告各股清洗后的合计数，无法据此拆分有效帖子和评论。

论文的清洗与质量控制分三步。

1. **明确文档身份。** 区分主帖和评论，保留发布时间、所属主帖和股票代码，识别空文、重复记录与无意义符号。
2. **保留有用的短句。** 先标记长度，再判断短句能否表达明确立场，避免按字数一律剔除。
3. **核对观点指向。** 多股同现时以目标股票为判断对象，结合上下文区分作者的实际立场与正文提到的其他股票。信息不足时保留“无法判断”。

![论文研究设计。从股吧文本和日行情出发，经过选样、清洗、标注，按四股各二十二个交易日聚合，再比较后续收益。](docs/assets/research/02-design.svg)

<a name="features"></a>

## 从立场标注到股日指标

**作者看多还是看空，和作者有没有给出依据，是两个问题。** 论文先判立场，再看主张、理由以及对其他观点的回应。附录 A 记载 200 条人工金标（22 帖、178 条评论），用于校准边界和示例。论文描述的后续流程包括大语言模型预标注、分层抽查和人工复核。

![论文标签框架。附录 A 记载 22 帖和 178 条评论。工程抽样任务与论文人工金标的逐条对应关系未确认。](docs/assets/research/03-labels.svg)

把同一股票、同一交易日的记录放在一起，分别以明确立场的文本、有效回应关系或进入逻辑识别的样本为分母。这样能区分讨论量增加与反驳比例上升。

![股日指标定义。情绪均值描述净方向，情绪分布指标待核验，反驳与证据冲突分别衡量直接回应和依据分歧。](docs/assets/research/04-features.svg)

> **指标核验发现**　按论文式（2），情绪分布极化度等于 1 减去情绪均值的绝对值。全部中性和多空各半都会得到 1。式（2）推得的范围也与表 7 不符，因此保留原定义，暂不据此解释极化强弱。证据冲突的计数单位同样需要回查原始程序。

<a name="findings"></a>

## 统计分析与主要发现

**研究方法。** 论文以未来 T+1、T+3 累计超额收益为被解释变量，逐步加入文本指标，再控制公司规模、换手率、收益波动率、非流动性及上市时长。模型包含个股和时间固定效应，并比较 T+2、T+5 替代窗口。88 个股日是基础面板的规模，具体回归样本随窗口变化。

![表 7 有效文本数。每股日最少 72 条、最多 248 条，平均 165.3 条。图示为最小值至最大值。](docs/assets/research/05-volume.svg)

| 观察 | 能支持的解释 |
|---|---|
| 各股日文本量差异明显 | 论文表 7 报告每股日平均 165.3 条，按表 6 的有效总量除以 88 可得到相同的一位小数。跨股日比较需要同时关注样本量和比例。 |
| 立场方向和论证分歧呈现不同关联 | 论文第 4 章报告，平均情绪与后续累计超额收益呈正向关联，证据冲突占比呈负向关联。反驳占比的表现随窗口和模型设定变化。 |
| 结论适用范围有限 | 样本为定向抽取，论文披露单人标注。价格变化也可能反过来影响发言，现有证据不支持因果推断、全市场推广或投资预测能力。 |

以上研究结果均为 **Paper-reported**。表 8、表 9 的拟合度行标有“within，模拟”，原始行情对齐明细、估计程序及完整输出尚待核实。这里仅转述论文的研究方法和关联方向，不报告复现系数、显著性或拟合优度。

<a name="engineering"></a>

## 工程验证 · 一个独立的历史批次

目标股票为协鑫集成（002506），批次为 `20260409_103659_002506_softmark`。这里验证文档能否追溯、覆盖分母是否正确，以及清洗和预标注如何改变样本构成。没有逐行清单可将该批次等同于论文中的协鑫集成全月样本。

| 分析环节 | 处理方法 | 核验结果 |
|---|---|---|
| 清洗与关联 | Python 读取历史 Scrapy 导出，清理 HTML，按键和时间选版，保留原始主帖索引 | 77 帖、263 评论共 340 条。55 帖清洗后无正文，余 22 帖、263 评论，共 285 个任务。 |
| 预标注校验 | 核对任务、文档、正文和目标，保留失败行，按文档键选取成功记录 | 192 行历史尝试中成功、失败各 96 行。成功行去除 6 行重复后，90 个文档有成功预测。尝试行数无法换算为请求次数。 |
| 分组分析 | Pandas 整理字段，DuckDB 用左连接保留未预测任务，再按帖评分别统计 | 20/22 帖、70/263 评论有成功预测，合计 90/285。评论覆盖较低，直接汇总预测会放大帖子在讨论中的占比。 |

![历史批次按帖子和评论分别比较清洗保留率和预测覆盖率，前者以原始记录为分母，后者以有效任务为分母。](docs/assets/portfolio/retention-coverage-v4.svg)

**质量核验。** 117/285 个任务的来源代码与目标代码不同，需要结合正文判断观点归属。127/263 条评论在清洗层缺主帖，均能回查原始主帖。若只对清洗后的主帖做内连接，这部分评论就会被丢弃。

<details>
<summary>查看质量问题、候选立场及按记录日期的预测分布</summary>

![来源代码差异和清洗层主帖缺失分别以任务和评论为分母，可能重叠。](docs/assets/portfolio/data-quality-findings.svg)

![90 个历史候选中立场不明 35、看空 30、中性 13、看多 12。](docs/assets/portfolio/stance.svg)

![3 月 23–31 日各记录日期的清洗任务及其中有成功预测的文档数。](docs/assets/research/06-coverage-by-date.svg)

日期来自清洗记录。按文档键关联去重预测，统计当天记录中有成功预测的文档数。这些日期包括周末，尚未对齐交易日，也不代表推理时间。

</details>

### SQL 分析与复核安排

[六组 DuckDB 查询](sql/)分别统计每日文档量、清洗保留率、预测覆盖率、标签分布、复核队列及父帖关联情况。[覆盖率查询](sql/03_coverage.sql)保留没有成功预测的任务，[复核查询](sql/05_review.sql)只统计有成功预测的文档。两者回答的问题不同。

| 文本 | 成功预测文档 / 有效任务 | 建议复核 / 成功预测文档 | 建议复核率 |
|---|---:|---:|---:|
| 帖子 | 20 / 22 | 19 / 20 | 95.00% |
| 评论 | 70 / 263 | 34 / 70 | 48.57% |
| 合计 | 90 / 285 | 53 / 90 | 58.89% |

**按件数安排复核，评论需要更多名额。** 帖子的入队比例更高，但评论贡献了 34 件。估算工时还需记录各类处理时长。换一个角度看，[35 个立场不明的候选](docs/assets/portfolio/review.svg)全部入队，占 35/53。可以优先核对这些文本的主体和语境，再从未入队文档中分层抽查漏检。按立场与按文本类型统计的是同一批文档，两组数字不能相加。

[聚合报告](reports/round-03/analysis_report.md) · [六组统计结果](reports/round-03/metrics.json) · [质量检查](reports/round-03/quality.md) · [SQL 口径](docs/analysis/methodology.md) · [数据契约](docs/analysis/data_contract.md)

### 人工核验与评价边界

- `review_required` 只代表风险提示。模型候选、规则建议、人工标记和最终裁决分别保存。
- 工程恢复的 200 个抽样任务中，有 69 个文档也有成功预测。该交集仅说明覆盖关系。未恢复可核验的人工标签，无法判断预测对错，也不能确认工程抽样与论文金标逐条相同。
- [模型评价](docs/analysis/model_evaluation_status.md)需要独立测试集与经核验的人工裁决，排除 `unclear` 占位值。Kappa 另需两位标注者在裁决前独立给出的配对标签。

| Accuracy | Precision | Recall | F1 | Cohen's Kappa |
|---|---|---|---|---|
| TBD | TBD | TBD | TBD | TBD |

## 个人贡献与可查证材料

我的工作包括梳理论文的抽样和指标口径、核对跨表文档键、分析覆盖偏差与复核工作量，并将核验过程整理成可运行的示例和可编辑图表。以下材料可分别检查这些步骤。

| 要核对的问题 | 可查看的成果 |
|---|---|
| 样本如何变成股日观测？ | [研究图表与设计图源](docs/assets/research/) · [汇总绘图脚本](docs/portfolio/render_research.py) |
| 清洗后还能找到原帖吗？ | [工程流程](docs/diagrams/fintext-pipeline-v4.svg) · [清洗与选版](src/fintext/processing.py) · [文档追踪](docs/diagrams/fintext-traceability-v4.svg) |
| LLM 候选如何校验？ | [异常处理图](docs/diagrams/fintext-annotation-v4.svg) · [结构化输入与解析](src/fintext/annotation.py) · [复核规则](src/fintext/risk.py) |
| 如何检查统计分母？ | [字段说明](docs/analysis/data_dictionary.md) · [保留率与覆盖率绘图脚本](docs/portfolio/render_coverage_v4.py) · [工程图源](docs/diagrams/) |

## 复现方式

在仓库根目录使用 Python 3.12 和 Bash。首次安装依赖需要软件源，之后可离线运行。下列示例使用全新的输出目录，重复运行时请更换目录名。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r docs/analysis/requirements.txt
python -m pip check
export PYTHONPATH="$PWD/src" MPLBACKEND=Agg
python -B -m fintext --help
python -B -m fintext doctor --profile data
python -B -m fintext pipeline --output-dir outputs/demo-01
python -B -m unittest discover -s tests -v
python -B docs/portfolio/render_research.py outputs/figures-demo
```

打开 `outputs/demo-01/analysis_report.md` 查看合成示例。默认流程用虚构帖评和模拟响应验证清洗、任务映射、异常处理及 SQL 汇总。绘图脚本用已列明的汇总数重建研究图和工程日期图，无法从中还原逐条数据。

<details>
<summary>验证独立的文件导入与分析结果能否重复生成</summary>

沿用上面的环境。生成器建立一个含两个任务的合成批次及校验清单。以下两次分析使用同一输入，输出应显示 `excluded` 为 0、`unavailable` 为空，且目录比较无差异。

```bash
python -B tests/generate_demo.py outputs/demo
python -B -m fintext analyze-batch --source-root outputs/demo/inputs --batch-id demo --checksums outputs/demo/checksums.tsv --output-dir outputs/run-1
python -B -m fintext analyze-batch --source-root outputs/demo/inputs --batch-id demo --checksums outputs/demo/checksums.tsv --output-dir outputs/run-2
diff -qr outputs/run-1 outputs/run-2
```

</details>

历史批次的逐条核对需要获授权的源文件。公开仓库只提供汇总证据、处理代码与合成示例，不包含论文原件、真实逐条数据或人工标注导出。示例不执行网络采集或在线模型调用。
