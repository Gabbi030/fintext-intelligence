-- 按清洗表原始日期前缀计数，每个 doc_id 一次。无法解析的日期不进日表。
SELECT day, count(*) FILTER (kind='post') AS posts,
       count(*) FILTER (kind='comment') AS comments, count(*) AS total
FROM clean WHERE day IS NOT NULL GROUP BY day ORDER BY day;
