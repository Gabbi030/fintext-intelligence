# 分析数据字典

本表列出实际计算、关联和解释所需的字段。必填指本轮相应检查或指标需要该字段。斜线分隔的字段按来源顺序对应。CSV 先读为字符串，JSON 保留原始类型。时间列物理存储为 string，解析为 datetime 后取日期。

| 来源代号 | 数据层及文件 |
|---|---|
| RP / RC | 原始 posts_raw.jsonl / comments_raw.jsonl。crawl_raw.jsonl 为相同键的混合流 |
| CP / CC | 清洗 posts_clean.parquet / comments_clean.parquet |
| T | 标注 labelstudio_tasks_{posts,comments}_v2_logiclite.json |
| M | 标注 task_id_mapping_v2_logiclite.csv |
| G | 抽样 gold_set_{posts,comments}_*_fixed.json |
| A | v2 各轮 *_api_llm_predictions.json |
| Q | 主试验 *_api_review_queue.csv |
| V | 预览 filtered_posts_preview.csv |

## 文本及血缘

| 字段 | 数据类型 | 中文含义 | 来源 | 必填 | 唯一性 | 关联关系 | 用途 |
|---|---|---|---|---|---|---|---|
| post_id | integer | 原始帖子键 | RP | 是 | 层内主键 | CP 的 post: 后缀、RC 父键 | 原始量和留存 |
| reply_id | integer / string | 回复键 | RC / CC | 是 | 层内唯一 | CC 的 comment: 后缀 | 核对评论留存 |
| source_post_id | integer / string | 父帖子键 | RC / CC | 是 | 多对一 | RP.post_id | 父帖缺口 |
| post_content / reply_text | string | 帖子正文 / 评论内容 | RP / RC | 是 | 否 | 各自主键 | 空白和重复 |
| post_title | string | 帖子标题 | RP | 否 | 否 | post_id | 不用标题补正文 |
| post_publish_time / reply_publish_time | datetime | 原始发布时间 | RP / RC | 是 | 否 | 各自主键 | 解析和时间窗 |
| stockbar_code / source_post_code | string | 股吧代码 / 父帖来源代码 | RP / RC | 是 | 否 | 原始文档 | 来源识别，保留前导零 |
| doc_id | string | 带类型前缀的文档键 | CP、CC | 是 | 两表合并主键 | T、G、M、A、Q | 跨层连接 |
| comment_id | string | 评论标识 | CC | 否 | 本批与 reply_id 相同 | T.data.comment_id | 辅助核对 |
| text / reply_text | string | 清洗后的正文 | CP / CC | 是 | 否 | T.data.text | 非空与去重诊断 |
| text_raw | string | 历史清洗表保留的文本 | CP | 否 | 否 | 本行 doc_id | 不作额外样本 |
| publish_time / reply_publish_time | datetime | 清洗表发布时间 | CP / CC | 是 | 否 | T.data.publish_time | 日度计数 |
| stock_code | string | 清洗层来源代码 | CP、CC | 是 | 否 | 对照 T.data.stock_code | 实体差异 |
| source_platform | string | 来源平台 | CP、CC | 否 | 否 | T.data.source_platform | 确认来源 |
| quality_flag / short_text_flag | string / boolean | 既有质量档位 / 短文本标记 | CP、CC | 否 | 否 | 文档键 | 历史阈值 UNKNOWN，不追加过滤 |
| text_length | integer | 历史文本长度 | CP、CC | 否 | 否 | 文档键 | 长度算法 UNKNOWN |
| post_id / filter_reason | string | 剔除帖键与记录的原因 | V | 是 | 键应唯一、原因可重复 | 原始减清洗的帖子键 | 解释净减少 |

## 任务及模型输出

| 字段 | 数据类型 | 中文含义 | 来源 | 必填 | 唯一性 | 关联关系 | 用途 |
|---|---|---|---|---|---|---|---|
| id | integer | 导出任务键 | T、G | 是 | T 内主键 | M.task_id | 任务计数及核对 |
| data.doc_id | string | 任务对应文档 | T、G | 是 | 各集合内唯一 | CP、CC.doc_id | 样本交集 |
| data.task_type | string | post 或 comment | T | 是 | 否 | M.task_type | 分层统计 |
| data.text / data.publish_time | string / datetime | 任务正文和发布时间 | T | 是 | 否 | 清洗正文与日期 | 检查正文、解析时间 |
| data.stock_code | string | 任务指定目标 | T | 是 | 否 | A.stock_code | 比较来源与目标 |
| annotations | UNKNOWN，本批未出现 | 导出人工标注容器 | G | 否 | 否 | G.id | 非空任务计数，不推定完成 |
| task_id | string / integer / string | 任务外键 | M / A / Q | 是 | M 唯一，A 跨试验重复 | T.id 转字符串 | 关联核对 |
| doc_id | string | 文档外键 | M、A、Q | 是 | M、主试验成功行和 Q 各自唯一 | T.data.doc_id | 去重、覆盖、复核 |
| task_type | string | 文本类型 | M、A、Q | 是 | 否 | T.data.task_type | 类型核对 |
| text / stock_code | string | 预测输入文本及目标 | A | 是 | 否 | T.data | 一致性校验 |
| llm_status / llm_error | string | 历史状态与错误信息 | A | 是 | 否 | 所在试验、文档 | 成功筛选，允许空错误 |
| stance_llm | string | 模型立场 | A | 是 | 否 | 文档键 | bullish、bearish、neutral、unclear |
| noise_flag_llm | string | 噪音判断 | A | 是 | 否 | 文档键 | noise、non_noise、unclear |
| has_reason_llm | string | 理由判断 | A | 是 | 否 | 文档键 | has_reason、no_reason、unclear |
| confidence_llm | string | 模型自报置信度 | A | 是 | 否 | 文档键 | high、medium、low |
| claim_llm / evidence_llm | string | 模型主张和证据摘要 | A | 否 | 否 | 文档键 | 自由文本不输出 |
| review_required | boolean | 是否需要人工复核 | A | 是 | 否 | Q.doc_id | 双向集合校验 |
| review_priority / review_reasons | string | 历史优先级和原因记录 | Q | 否 | 否 | Q.doc_id | 不作为错误标签 |

辅助核对还使用 manifest.json 的 record_counts.split.posts、comments 和 cleaning_quality_report.json 的 summary.combined_total_after，均为整数汇总字段，不作主键或新增观测。用户和位置字段不参与分析，不发布字段值。
