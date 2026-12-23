# 批次质量检查

| 范围 | 检查规则 | 总数 | 异常数 | 异常比例 | 结果 |
|---|---|---|---|---|---|
| raw/post | 必填字段缺失或空白 | 77 | 0 | 0.00% | PASS |
| raw/post | 非空字段类型异常 | 77 | 0 | 0.00% | PASS |
| raw/post | 空文本 | 77 | 0 | 0.00% | PASS |
| raw/post | 时间无法解析 | 77 | 0 | 0.00% | PASS |
| raw/comment | 必填字段缺失或空白 | 263 | 0 | 0.00% | PASS |
| raw/comment | 非空字段类型异常 | 263 | 0 | 0.00% | PASS |
| raw/comment | 空文本 | 263 | 0 | 0.00% | PASS |
| raw/comment | 时间无法解析 | 263 | 0 | 0.00% | PASS |
| raw | doc_id 重复超额行 | 340 | 0 | 0.00% | PASS |
| raw | text 重复超额行 | 340 | 51 | 15.00% | WARN |
| raw | 评论父帖不在本层 | 263 | 0 | 0.00% | PASS |
| clean/post | 必填字段缺失或空白 | 22 | 0 | 0.00% | PASS |
| clean/post | 非空字段类型异常 | 22 | 0 | 0.00% | PASS |
| clean/post | 空文本 | 22 | 0 | 0.00% | PASS |
| clean/post | 时间无法解析 | 22 | 0 | 0.00% | PASS |
| clean/post | 文档键格式或回复键不符 | 22 | 0 | 0.00% | PASS |
| clean/comment | 必填字段缺失或空白 | 263 | 0 | 0.00% | PASS |
| clean/comment | 非空字段类型异常 | 263 | 0 | 0.00% | PASS |
| clean/comment | 空文本 | 263 | 0 | 0.00% | PASS |
| clean/comment | 时间无法解析 | 263 | 0 | 0.00% | PASS |
| clean/comment | 文档键格式或回复键不符 | 263 | 0 | 0.00% | PASS |
| clean | doc_id 重复超额行 | 285 | 0 | 0.00% | PASS |
| clean | text 重复超额行 | 285 | 8 | 2.81% | WARN |
| clean | 评论父帖不在本层 | 263 | 127 | 48.29% | WARN |
| crawl | 拆分键核对（并集内对称差） | 340 | 0 | 0.00% | PASS |
| crawl | 混合流重复键 | 340 | 0 | 0.00% | PASS |
| manifest | 拆分行数不符 | 2 | 0 | 0.00% | PASS |
| cleaning_quality_report | 报告总数不符 | 1 | 0 | 0.00% | PASS |
| clean | 无原始文档 | 285 | 0 | 0.00% | PASS |
| clean | 评论父帖不在原始表 | 263 | 0 | 0.00% | PASS |
| clean | 评论父帖键变化 | 263 | 0 | 0.00% | PASS |
| preview | 剔除帖子键核对（并集内对称差） | 55 | 0 | 0.00% | PASS |
| tasks | 必填字段缺失或空白 | 285 | 0 | 0.00% | PASS |
| tasks | 非空字段类型异常 | 285 | 0 | 0.00% | PASS |
| mapping | 必填字段缺失或空白 | 285 | 0 | 0.00% | PASS |
| mapping | 非空字段类型异常 | 285 | 0 | 0.00% | PASS |
| tasks | 时间无法解析 | 285 | 0 | 0.00% | PASS |
| tasks | doc_id 重复超额行 | 285 | 0 | 0.00% | PASS |
| tasks | task_id 重复超额行 | 285 | 0 | 0.00% | PASS |
| mapping | doc_id 重复超额行 | 285 | 0 | 0.00% | PASS |
| mapping | task_id 重复超额行 | 285 | 0 | 0.00% | PASS |
| mapping | 任务键、文档键及类型（并集内对称差） | 285 | 0 | 0.00% | PASS |
| tasks | 类型与文件不符 | 285 | 0 | 0.00% | PASS |
| tasks | 清洗文档覆盖（并集内对称差） | 285 | 0 | 0.00% | PASS |
| tasks | 清洗正文不一致 | 285 | 0 | 0.00% | PASS |
| tasks | 来源代码与目标代码不同 | 285 | 117 | 41.05% | WARN |
| gold | 必填字段缺失或空白 | 200 | 0 | 0.00% | PASS |
| gold | 非空字段类型异常 | 200 | 0 | 0.00% | PASS |
| gold | doc_id 重复超额行 | 200 | 0 | 0.00% | PASS |
| gold | 未映射任务 | 200 | 0 | 0.00% | PASS |
| api | 状态或错误字段缺失 | 192 | 0 | 0.00% | PASS |
| success | 必填字段缺失或空白 | 96 | 0 | 0.00% | PASS |
| success | 非空字段类型异常 | 96 | 0 | 0.00% | PASS |
| success | doc_id 重复超额行 | 96 | 6 | 6.25% | WARN |
| pilot | doc_id 重复超额行 | 90 | 0 | 0.00% | PASS |
| success | 任务类型不符 | 96 | 0 | 0.00% | PASS |
| success | 预测游离或任务键不符 | 96 | 0 | 0.00% | PASS |
| selected | 未知预测枚举 | 90 | 0 | 0.00% | PASS |
| selected | 任务正文或目标代码不符 | 90 | 0 | 0.00% | PASS |
| queue | 必填字段缺失或空白 | 53 | 0 | 0.00% | PASS |
| queue | 非空字段类型异常 | 53 | 0 | 0.00% | PASS |
| queue | doc_id 重复超额行 | 53 | 0 | 0.00% | PASS |
| queue | 不在主预测中 | 53 | 0 | 0.00% | PASS |
| queue | 任务或类型不符 | 53 | 0 | 0.00% | PASS |
| queue | review_required 与队列（并集内对称差） | 53 | 0 | 0.00% | PASS |
