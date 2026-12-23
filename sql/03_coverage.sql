-- 任务左连接已去重成功预测，分母是该类已核对映射的有效任务数。
SELECT coalesce(t.kind,'all') AS kind, count(*) AS tasks, count(p.doc_id) AS predicted,
       count(p.doc_id) / nullif(count(*),0) AS coverage
FROM tasks t LEFT JOIN predictions p USING (doc_id, kind)
GROUP BY ROLLUP(t.kind) ORDER BY kind;
