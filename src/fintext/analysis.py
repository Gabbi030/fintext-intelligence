"""Offline batch orchestration and aggregate-only Markdown export."""
import json
from pathlib import Path

from .figures import draw
from .metrics import aggregate, QUERIES
from .quality import validate, ratio
from .sources import Batch, load

NA = "UNAVAILABLE"


def fmt(value):
    if value is None:
        return NA
    return f"{value:.2%}" if isinstance(value, float) else str(value)


def table(headers, rows):
    if not rows:
        return NA
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|"*len(headers)]
    for row in rows:
        lines.append("| " + " | ".join(map(fmt, row.values())) + " |")
    return "\n".join(lines)


def quality_table(checks):
    return table(["范围", "检查规则", "总数", "异常数", "异常比例", "结果"], checks)


def report(f, results, checks, figures, unavailable, mode=None):
    mock = mode == "mock"
    lines = ["# FinText Intelligence · " + ("合成数据离线验证" if mock else "金融文本数据工程与预标注"),
             "## 1. 项目背景",
             "仅使用虚构帖子、评论和模拟响应。以下数字仅验证处理逻辑。" if mock else
             "本报告只统计提供的输入。合成示例用于验证流程，不能推断真实数据分布。" if mode is None else
             "东方财富论坛中的帖子和回复共享讨论语境，却使用不同的记录键和时间字段。"
             "本次以 002506.SZ 为任务目标，沿历史文件核对从采集到待复核的各个环节。"
             "每一层单独计数，避免把文件副本、重试和预标注当作新增文本。",
             "## 2. 业务问题",
             "清洗保留了多少讨论？任务与原文能否逐条对应？有限的人工复核资源应优先投入哪些预测？",
             "## 3. 数据来源与规模"]
    add = lines.append

    def image(name, caption):
        if name in figures:
            add(f"![{caption}](figures/{name}.png)")

    def show(key, headers):
        add(table(headers.split(), results.get(key)))

    daily = results.get("daily", [])
    retention = {r["kind"]: r for r in results.get("retention", [])}
    if daily:
        add(f"清洗表记录日期从 {daily[0]['day']} 到 {daily[-1]['day']}，共 {len(daily)} 个有记录的日期。")
    show("retention", "类型 原始记录 清洗文档 保留率")
    add(f"已核对映射的任务 {f.get('task_count', NA)} 条。")
    if "gold" in f:
        add(f"Gold 抽样 {f['gold']} 条，"
        f"其中非空 annotations 为 {f.get('annotated', NA)} 条。"
        f"抽样与唯一成功预测重叠 {f.get('overlap', NA)} 个文档。抽中本身不能证明人工已完成标注。")
        add(f"抽样构成为帖子 {f['gold_posts']} 条、评论 {f['gold']-f['gold_posts']} 条。")
    if unavailable:
        add("**UNAVAILABLE**　以下来源组或查询缺少已核验的必要输入或未通过契约检查：" +
            "、".join(unavailable) + "。受影响的图表随对应查询跳过。")
    if "all" in retention and "post" in retention:
        post = retention["post"]
        add(f"从原始到清洗层，帖子净减少 {post['original']-post['kept']} 条。"
            "总体保留率受到评论体量的影响，需要同时关注帖子这一独立分母。")
    add("## 4. 数据处理流程")
    if mode:
        add(("从虚构记录构建任务并解析模拟响应。" if mock else
             "先核对历史批次摘要与原文，随后在脱敏副本上重建任务并校验历史预标注。")
            + "保留每次尝试，按文档选择成功结果。规则修订、人工标记与裁决分开保存。")
    else:
        add("先校验每个文件的 SHA-256，再用拆分后的 JSONL 计原始记录，以 Parquet 计清洗文档。"
        "核对 v2 任务和映射表后，按 doc_id 连接成功预测。相同文档优先取指定主试验。"
        "从 JSON 读取复核布尔值，与独立队列 CSV 双向核对。预览、模板和 mock 文件不参与样本累加。")
    image("retention", "原始记录与清洗文档")
    add("## 5. 数据质量分析")
    add(f"共执行 {len(checks)} 条规则。下表列出所有非零异常。WARN 提示需要解释的差异，"
        "FAIL 表示契约不满足。[查看完整规则和分母](quality.md)。")
    exceptions = [r for r in checks if r["bad"]]
    add(quality_table(exceptions) if exceptions else "本次已执行规则无异常。")
    if mode:
        add(f"共隔离 {f['failed_attempts']} 条失败记录。规则建议复核 {f['recommended']} 条，"
            f"与队列的文档键对称差为 {f['queue_difference']}。另存 {f['revisions']} 条修改建议，未改变统计标签。")
    if "empty_after" in f and not mode:
        add(f"剔除帖子的键集合与预览核对相符。其中 {f['empty_after']} 条记录的导出原因是清洗后正文为空。"
            "该原因来自当时的导出，无法据此重建各清洗步骤。")
    if "distinct_texts" in f:
        add(f"清洗后有 {f['distinct_texts']} 种不同正文。相同短句可以来自不同回复，保留不同文档键。")
    if "code_mismatch" in f:
        add(f"清洗来源代码与任务目标不同的有 {f['code_mismatch']} 条，其中 {f.get('pred_mismatch', NA)} 条进入预测。"
            "任务统一指定目标并不能证明原文讨论该股票。后续应独立标注实体相关性。")
    add("## 6. 描述性统计")
    if f.get("clean_count"):
        n, p = f["clean_count"], f["clean_posts"]
        add(f"清洗后帖子占 {p/n:.2%}，评论占 {(n-p)/n:.2%}。把两类合并会让高频回复主导总体分布。")
    if daily:
        peak = max(daily, key=lambda r: r["total"])
        add(f"峰值出现在 {peak['day']}，共 {peak['total']} 条，其中评论 {peak['comments']} 条，"
            f"占可解析日期文本的 {peak['total']/sum(r['total'] for r in daily):.2%}。"
            "采集窗口边界与每日采集完整性尚未核实，不能据此认定市场热度发生同幅变化。")
    show("daily", "日期 帖子 评论 合计")
    image("daily", "清洗后每日讨论量")
    add("## 7. AI 辅助标注")
    if "successes" in f:
        source = "模拟预测" if mock else "输入预测 JSON"
        add(f"{source}共 {f['attempt_rows']} 行，按状态和错误字段筛得 {f['successes']} 行成功记录，"
            f"其中重复超额 {f.get('duplicates', NA)} 行，占成功行的 {fmt(f.get('duplicate_rate'))}。"
            f"去重后为 {f.get('unique', NA)} 个文档。文件行数不能用于估算实际请求次数或费用。")
    add("### 覆盖率 · 分母为各类有效任务")
    show("coverage", "类型 任务 唯一预测 覆盖率")
    add("### 预测分布 · 每个维度以唯一预测数为分母")
    add("模拟输出仅用于测试。" if mock else
        "下列字段来自输入预测。置信等级未经校准，立场标签不能代表真实市场情绪。")
    show("labels", "字段 标签 数量 维度内占比")
    image("stance", "模型预测立场")
    add("### 复核队列 · 分母为组内唯一预测")
    add("总体、文本类型与预测立场是同一队列的不同切分，不可跨维度相加。入队代表需要复核，不能当作预测错误。")
    show("review", "维度 类别 预测 入队 待复核率")
    image("review", "预测立场与复核工作量")
    add("## 8. 业务发现")
    by_type = {r["kind"]: r for r in results.get("coverage", [])}
    review = {r["category"]: r for r in results.get("review", [])}
    if {"post", "comment", "all"} <= review.keys():
        add(f"**区分入队概率和工作量。** 帖子待复核率 {fmt(review['post']['review_rate'])}，"
            f"评论为 {fmt(review['comment']['review_rate'])}。实际队列中有 {review['post']['queued']} 条帖子和"
            f" {review['comment']['queued']} 条评论。按入队率设计质检规则，按绝对量安排人力。")
    if {"post", "comment"} <= by_type.keys():
        a, b = by_type["post"], by_type["comment"]
        add(f"**覆盖结构影响总体解释。** 帖子覆盖率 {fmt(a['coverage'])}，评论覆盖率 {fmt(b['coverage'])}。"
            "预测样本与任务总体的构成需要分别报告。规划全量复核时应按文本类型分层估算。")
    if "unclear" in review and review["all"]["queued"]:
        u, total = review["unclear"], review["all"]["queued"]
        add(f"**优先拆解立场不明的原因。** unclear 类有 {u['queued']}/{u['predicted']} 条入队，"
            f"贡献了全部复核量的 {u['queued']/total:.2%}。可在复核界面区分主体不明、上下文不足与表达含混，"
            "同时抽查未入队记录，避免只观察高风险样本。")
    add("### 清洗表中能否找到父帖")
    show("context", "父帖状态 评论数 成功预测 立场不明 入队 待复核率")
    context = {r["parent_state"]:r for r in results.get("context", [])}
    if {"absent", "present"} <= context.keys():
        add(f"父帖未保留组的待复核率为 {fmt(context['absent']['review_rate'])}，"
            f"父帖保留组为 {fmt(context['present']['review_rate'])}。"
            "这只衡量数据表能否关联，不能确定模型是否看到了父帖。比较两组无法识别补充上下文的因果效果。")
    add("## 9. 局限性")
    add(("合成数据不用于实证推论。" if mock else "统计范围限于输入批次。" if mode is None else
         "本批次围绕单只目标股票，样本小、时间短，且含其他来源代码。")
        + "原始时区为 UNKNOWN，"
        "按清洗文件日期直接分组，不换算交易日。缺少经过核验的人工真值和独立双标结果，"
        "Accuracy、Precision、Recall、F1、Cohen’s Kappa 均为 TBD。"
        "无法据此推断市场收益、投资效果或人工成本节省。")
    add("## 10. 后续优化建议")
    add("1. 核对空正文剔除记录，抽查来源与目标不一致的任务并验证父帖语境。\n"
        "2. 按文本类型、实体匹配和复核状态分层盲抽。先收集独立双标和裁决结果，再评估标注一致性与模型效果。\n"
        "3. 对同一批评论配对比较仅正文和补充父帖两种输入，记录复核时长与改判原因，再决定是否扩大试验。")
    return "\n\n".join(lines) + "\n"


def run(args):
    out = Path(args.output_dir).resolve()
    root = Path(args.source_root).resolve()
    if out.is_relative_to(root) or out.exists() or Path(args.output_dir).is_symlink():
        raise ValueError("Choose a new output directory outside the source tree")
    batch = Batch(root, args.batch_id, args.checksums)
    problems = [key for key, (_, _, state) in batch.audit.items() if state != "OK"]
    for key in problems:
        print("Excluded source:", repr(key))
    data = load(batch)
    tables, facts, checks = validate(data)
    results = aggregate(tables, facts.get("labels_valid", False))
    unavailable = [k for k, v in data.items() if v is None]
    unavailable += [q[3:] for q in QUERIES if q[3:] not in results]
    out.mkdir(parents=True, exist_ok=False)
    figures = publish(out, facts, checks, results, unavailable, excluded=len(problems))
    print(json.dumps(dict(files=len(batch.audit), excluded=len(problems), unavailable=unavailable,
                          checks=len(checks), figures=figures)))
    return 2 if problems or unavailable or any(r["status"] == "FAIL" for r in checks) else 0


def publish(out, facts, checks, results, unavailable, *, excluded=0, mode=None):
    figures = draw(results, out / "figures", mock=mode == "mock")
    payload = dict(facts=facts, results=results, checks=checks, unavailable=unavailable,
                   excluded_files=excluded)
    files = {"metrics.json": json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
             "quality.md": "# 批次质量检查\n\n" + quality_table(checks) + "\n",
             "analysis_report.md": report(facts, results, checks, figures, unavailable, mode)}
    for name, content in files.items():
        with (out/name).open("x", encoding="utf-8") as stream:
            stream.write(content)
    return figures
