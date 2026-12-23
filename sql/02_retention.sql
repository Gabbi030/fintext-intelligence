-- 分类型及总体行数保留率，分母为原始拆分表的同类行数。
WITH stages AS (
    SELECT kind, 1 AS n_raw, 0 AS n_clean FROM raw
    UNION ALL
    SELECT kind, 0, 1 FROM clean
)
SELECT coalesce(kind,'all') AS kind, sum(n_raw) AS original, sum(n_clean) AS kept,
       sum(n_clean) / nullif(sum(n_raw),0) AS retention
FROM stages GROUP BY ROLLUP(kind) ORDER BY kind;
