-- 复核队列按 doc_id 关联。总体、文本类型、预测立场分别以组内唯一预测为分母。
SELECT CASE WHEN grouping(p.kind)=0 THEN 'kind'
            WHEN grouping(p.stance_llm)=0 THEN 'stance' ELSE 'all' END AS dimension,
       coalesce(p.kind,p.stance_llm,'all') AS category,
       count(*) AS predicted, count(q.doc_id) AS queued,
       count(q.doc_id) / nullif(count(*),0) AS review_rate
FROM predictions p LEFT JOIN (SELECT DISTINCT doc_id FROM queue) q USING (doc_id)
GROUP BY GROUPING SETS ((), (p.kind), (p.stance_llm))
ORDER BY dimension, category;
