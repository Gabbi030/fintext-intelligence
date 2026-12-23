-- 评论的父帖可用性与复核工作量。分母分别为同组评论、同组预测，不能据此断言因果。
SELECT CASE WHEN parent.doc_id IS NULL THEN 'absent' ELSE 'present' END AS parent_state,
       count(*) AS comments, count(p.doc_id) AS predicted,
       count(*) FILTER (p.stance_llm='unclear') AS unclear,
       count(q.doc_id) AS queued, count(q.doc_id)/nullif(count(p.doc_id),0) AS review_rate
FROM clean c LEFT JOIN clean parent ON parent.doc_id=c.parent AND parent.kind='post'
LEFT JOIN predictions p ON c.doc_id=p.doc_id
LEFT JOIN queue q ON c.doc_id=q.doc_id
WHERE c.kind='comment' GROUP BY parent_state ORDER BY parent_state;
