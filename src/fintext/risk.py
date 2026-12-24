"""Separate text observations from decisions so redacted replays need no original text."""
import re

VERSION = "logiclite-risk-1"


def observe(task):
    text = task["text"]
    target = task["stock_code"].split(".")[0]
    codes = set(re.findall(r"\b(\d{6})(?:\.(?:SZ|SH))?\b", text, re.I))
    tags = " ".join(re.findall(r"#([^#\n]{1,40})#", text))
    entities = re.findall(r"\$[^$\n]{1,40}\$", text)
    negative = bool(re.search("跌破|下跌|主力出逃|承压|破位|止损", text))
    holding = bool(re.search("别慌|继续拿|拿着|不走|正常回调|不会继续跌|看长线", text))
    down = bool(re.search("割|清仓|跑|崩|完了|砸", text))
    up = bool(re.search("加仓|抄底|冲|看多|拿住|别慌", text))
    background = re.search("风向标|观察|参考|教学|案例|背景板|顺带|大盘|指数|板块|情绪锚", text)
    return dict(
        multi_entity_risk=bool(codes - {target}) or len(set(entities)) >= 2,
        target_entity_background_or_tool=bool(background) and target not in codes,
        short_text_with_strong_emotion=task["short_text_flag"] and (up or down),
        low_quality_extremely_short=len(text) <= 3 and task["quality_flag"] in ("low", "medium"),
        fact_vs_action_conflict=negative and holding,
        hashtag_body_conflict=bool((negative and re.search("强势|起飞|机会|翻倍|牛", tags))
                                   or (re.search("风险|避雷|回撤|下跌|减仓", tags)
                                       and re.search("反弹|修复|回升", text))),
        opposing_stances=up and down,
        defensive=bool(re.search("跌破|破位", text) and re.search("止损|走|站不回|站不住|减仓", text)),
        technical=bool(re.search("压力|支撑|区间|震荡", text)) and not (up or down),
        long_text=len(text) >= 40,
    )


def assess(signals, prediction):
    """Return suggested changes only. Never mutate a prediction or assert human review."""
    high = {name + "_unclear" for name in ("stance", "noise_flag", "has_reason")
            if prediction[name + "_llm"] == "unclear"}
    if signals["long_text"] and not (prediction["claim_llm"] and prediction["evidence_llm"]):
        high.add("long_text_missing_claim_or_evidence")
    high.update(k for k in ("target_entity_background_or_tool", "fact_vs_action_conflict",
                             "opposing_stances", "hashtag_body_conflict") if signals[k])
    medium = {k for k in ("multi_entity_risk", "short_text_with_strong_emotion",
                           "low_quality_extremely_short") if signals[k]}
    changes = {}
    stance = prediction["stance_llm"]
    if signals["fact_vs_action_conflict"] and stance == "bearish":
        changes["stance_llm"] = "neutral"
    elif signals["defensive"] and stance != "bearish":
        changes["stance_llm"] = "bearish"
    elif signals["technical"] and stance == "unclear":
        changes["stance_llm"] = "neutral"
    if changes:
        high.add("rule_disagreement")
    return dict(doc_id=prediction["doc_id"], task_id=prediction["task_id"],
                run=prediction["run"], changes=changes, review_required=bool(high or medium),
                reasons=sorted(high | medium), priority="high" if high else "medium" if medium else "low")
