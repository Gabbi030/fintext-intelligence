-- 每个历史预测维度单独计数，分母为全部有效唯一预测，非人工真值。
WITH labels AS (
    UNPIVOT predictions ON stance_llm, noise_flag_llm, has_reason_llm, confidence_llm
    INTO NAME dimension VALUE category
)
SELECT dimension, category, count(*) AS n,
       count(*) / (SELECT count(*) FROM predictions) AS share
FROM labels GROUP BY dimension, category ORDER BY dimension, n DESC, category;
