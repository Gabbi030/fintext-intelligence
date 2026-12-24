"""Record-level checks; public output contains counts only."""
from datetime import datetime

from .sources import KINDS, PILOT

LABELS = {
    "stance_llm": {"bullish", "bearish", "neutral", "unclear"},
    "noise_flag_llm": {"noise", "non_noise", "unclear"},
    "has_reason_llm": {"has_reason", "no_reason", "unclear"},
    "confidence_llm": {"high", "medium", "low"},
}


def ratio(n, d):
    return n / d if d else None


def missing(value):
    return value is None or isinstance(value, str) and not value.strip()


def day(value):
    try:
        return datetime.fromisoformat(value).date().isoformat()
    except (TypeError, ValueError):
        return None


def deduplicate(rows):
    """Prefer the designated pilot, then stable run name and input order."""
    chosen = {}
    for row in sorted(rows, key=lambda r: (r["run"] != PILOT, r["run"])):
        chosen.setdefault(row["doc_id"], row)
    return list(chosen.values())


def ids(rows):
    return {r["doc_id"] for r in rows}


def pairs(rows):
    return {(str(r["task_id"]), r["doc_id"], r["kind"]) for r in rows}


class Checks:
    def __init__(self):
        self.rows = []

    def check(self, scope, rule, total, count, warning=False):
        state = ("WARN" if warning else "FAIL") if count else "PASS"
        self.rows.append(dict(scope=scope, rule=rule, total=total, bad=count,
                              rate=ratio(count, total), status=state))
        return count == 0

    def fields(self, scope, rows, schema):
        absent = sum(any(missing(r.get(k)) for k in schema) for r in rows)
        wrong = sum(any(type(r.get(k)) is not t for k, t in schema.items()
                        if not missing(r.get(k))) for r in rows)
        self.check(scope, "必填字段缺失或空白", len(rows), absent)
        self.check(scope, "非空字段类型异常", len(rows), wrong)
        return not (absent or wrong)

    def unique(self, scope, rows, key="doc_id", warning=False):
        return self.check(scope, key + " 重复超额行", len(rows),
                          len(rows) - len({r[key] for r in rows}), warning)

    def compare(self, scope, rule, left, right):
        return self.check(scope, rule + "（并集内对称差）", len(left | right), len(left ^ right))

    def links(self, scope, rule, rows, key, domain, warning=False):
        return self.check(scope, rule, len(rows),
                          sum(r.get(key) not in domain for r in rows), warning)


def texts(source, rows, checks):
    result = []
    ok = True
    for kind in KINDS:
        subset = [r for r in rows if r["kind"] == kind]
        raw, post = source == "raw", kind == "post"
        scope = source + "/" + kind
        pk = ("post_id" if post else "reply_id") if raw else "doc_id"
        body = ("post_content" if raw else "text") if post else "reply_text"
        time = ("post_publish_time" if raw else "publish_time") if post else "reply_publish_time"
        code = ("stockbar_code" if post else "source_post_code") if raw else "stock_code"
        schema = {pk: int if raw else str, body: str, time: str, code: str}
        if not post:
            schema.update(source_post_id=int if raw else str, reply_id=int if raw else str)
        ok &= checks.fields(scope, subset, schema)
        checks.check(scope, "空文本", len(subset), sum(missing(r.get(body)) for r in subset))
        checks.check(scope, "时间无法解析", len(subset), sum(day(r.get(time)) is None for r in subset))
        for r in subset:
            doc = f"{kind}:{r.get(pk)}" if raw else r.get(pk)
            result.append(dict(doc_id=doc, kind=kind, text=r.get(body), day=day(r.get(time)),
                               code=r.get(code), parent="post:" + str(r.get("source_post_id"))))
        if not raw:
            ok &= checks.check(scope, "文档键格式或回复键不符", len(subset),
                               sum(not str(r.get(pk)).startswith(kind + ":") or
                                   (not post and r.get(pk) != "comment:" + str(r.get("reply_id")))
                                   for r in subset))
    ok &= checks.unique(source, result)
    checks.unique(source, result, "text", warning=True)
    return result if ok else None


def task_rows(rows):
    return [dict(t.get("data", {}), task_id=t.get("id"), kind=t["kind"],
                 annotated=bool(t.get("annotations"))) for t in rows]


def validate(data):
    """Return validated relations, aggregate diagnostics and check results."""
    checks, tables, facts = Checks(), {}, {}
    _documents(data, tables, facts, checks)
    different_codes = _tasks(data, tables, facts, checks)
    _gold(data, tables, facts, checks)
    _predictions(data, tables, facts, checks, different_codes)
    return tables, facts, checks.rows


def _documents(data, tables, facts, checks):
    for source in ("raw", "clean"):
        if data.get(source) is not None:
            records = texts(source, data[source], checks)
            if records is not None:
                tables[source] = records
                comments = [r for r in records if r["kind"] == "comment"]
                checks.links(source, "评论父帖不在本层", comments, "parent", ids(records),
                             warning=source == "clean")
    raw, clean = tables.get("raw"), tables.get("clean")
    if raw is not None:
        if data.get("crawl") is not None:
            crawl = data["crawl"]
            keys = {"post:" + str(r["post_id"]) if "post_id" in r else
                    "comment:" + str(r.get("reply_id")) for r in crawl}
            checks.compare("crawl", "拆分键核对", keys, ids(raw))
            checks.check("crawl", "混合流重复键", len(crawl), len(crawl)-len(keys))
        if data.get("manifest"):
            counts = data["manifest"].get("split", {})
            checks.check("manifest", "拆分行数不符", len(KINDS), sum(
                counts.get(k+"s") != sum(r["kind"] == k for r in raw) for k in KINDS))
    if clean is not None:
        facts["clean_count"] = len(clean)
        facts["clean_posts"] = sum(r["kind"] == "post" for r in clean)
        facts["distinct_texts"] = len({r["text"] for r in clean})
        comments = [r for r in clean if r["kind"] == "comment"]
        clean_keys = ids(clean)
        facts["parent_missing"] = sum(r["parent"] not in clean_keys for r in comments)
        if data.get("summary"):
            checks.check("cleaning_quality_report", "报告总数不符", 1,
                         int(data["summary"].get("combined_total_after") != len(clean)))
        if raw is not None:
            checks.links("clean", "无原始文档", clean, "doc_id", ids(raw))
            checks.links("clean", "评论父帖不在原始表", comments, "parent", ids(raw))
            links = {r["doc_id"]: r["parent"] for r in raw}
            checks.check("clean", "评论父帖键变化", len(comments),
                         sum(links.get(r["doc_id"]) != r["parent"] for r in comments))
            if data.get("filtered") is not None:
                preview = data["filtered"]
                removed = {k for k in ids(raw)-ids(clean) if k.startswith("post:")}
                matched = checks.compare("preview", "剔除帖子键核对", removed,
                                         {"post:" + str(r.get("post_id")) for r in preview})
                if matched and len(removed) == len(preview):
                    facts["empty_after"] = sum(r.get("filter_reason") == "empty_text_after_clean"
                                               for r in preview)


def _tasks(data, tables, facts, checks):
    clean = tables.get("clean")
    diff = set()
    if data.get("tasks") is not None and data.get("mapping") is not None:
        tasks = task_rows(data["tasks"])
        mapping = [dict(r, kind=r.get("task_type")) for r in data["mapping"]]
        good = checks.fields("tasks", tasks, dict(task_id=int, doc_id=str, task_type=str,
                                                  text=str, stock_code=str, publish_time=str))
        good &= checks.fields("mapping", mapping, dict(task_id=str, doc_id=str, task_type=str))
        if good:
            checks.check("tasks", "时间无法解析", len(tasks),
                         sum(day(r["publish_time"]) is None for r in tasks))
            for name, group in (("tasks", tasks), ("mapping", mapping)):
                good &= checks.unique(name, group)
                good &= checks.unique(name, group, "task_id")
            good &= checks.compare("mapping", "任务键、文档键及类型", pairs(tasks), pairs(mapping))
            good &= checks.check("tasks", "类型与文件不符", len(tasks),
                                 sum(r["task_type"] != r["kind"] for r in tasks))
            if clean is not None:
                good &= checks.compare("tasks", "清洗文档覆盖", ids(tasks), ids(clean))
                docs = {r["doc_id"]: r for r in clean}
                if good:
                    checks.check("tasks", "清洗正文不一致", len(tasks),
                                 sum(docs[r["doc_id"]]["text"] != r["text"] for r in tasks))
                    diff = {r["doc_id"] for r in tasks if docs[r["doc_id"]]["code"] != r["stock_code"]}
                    facts["code_mismatch"] = len(diff)
                    checks.check("tasks", "来源代码与目标代码不同", len(tasks), len(diff), True)
            if good:
                tables["tasks"] = tasks
                facts["task_count"] = len(tasks)
    return diff


def _gold(data, tables, facts, checks):
    tasks = tables.get("tasks")
    if data.get("gold") is not None:
        gold = task_rows(data["gold"])
        if checks.fields("gold", gold, dict(doc_id=str, task_id=int)) and checks.unique("gold", gold):
            if "tasks" in tables:
                checks.check("gold", "未映射任务", len(gold), len(pairs(gold)-pairs(tasks)))
            tables["gold"] = gold
            facts.update(gold=len(gold), annotated=sum(r["annotated"] for r in gold),
                         gold_posts=sum(r["kind"] == "post" for r in gold))


def _predictions(data, tables, facts, checks, diff):
    trial = data.get("predictions")
    if trial is None:
        return
    mock = data.get("mode") == "mock"
    expected = "mock_ok" if mock else "api_ok"
    success = [r for r in trial if r.get("llm_status") == expected and
               "llm_error" in r and missing(r["llm_error"])]
    facts.update(attempt_rows=len(trial), successes=len(success))
    checks.check("mock" if mock else "api", "状态或错误字段缺失", len(trial),
                 sum(missing(r.get("llm_status")) or "llm_error" not in r for r in trial))
    schema = dict(doc_id=str, task_id=int, task_type=str, review_required=bool,
                  **dict.fromkeys(LABELS, str))
    if not checks.fields("success", success, schema):
        return
    checks.unique("success", success, warning=True)
    selected = deduplicate(success)
    facts.update(unique=len(selected), duplicates=len(success)-len(selected),
                 duplicate_rate=ratio(len(success)-len(selected), len(success)))
    main = [r for r in success if r["run"] == ("mock" if mock else PILOT)]
    good = checks.unique("pilot", main)
    good &= checks.check("success", "任务类型不符", len(success),
                         sum(r["task_type"] != r["kind"] for r in success))
    if "tasks" in tables:
        domain = pairs(tables["tasks"])
        good &= checks.check("success", "预测游离或任务键不符", len(success),
                             sum(not pairs([r]) <= domain for r in success))
    if not good or not selected:
        return
    facts["labels_valid"] = checks.check("selected", "未知预测枚举", len(selected),
        sum(any(r[k] not in allowed for k, allowed in LABELS.items()) for r in selected))
    tables["predictions"] = selected
    facts["outside_pilot"] = len(ids(selected)-ids(main))
    if "gold" in tables:
        facts["overlap"] = len(ids(selected) & ids(tables["gold"]))
    if "code_mismatch" in facts:
        facts["pred_mismatch"] = len(ids(selected) & diff)
    if "tasks" in tables:
        tasks_by_key = {t["doc_id"]: t for t in tables["tasks"]}
        checks.check("selected", "任务正文或目标代码不符", len(selected), sum(
            any(r.get(k) != tasks_by_key[r["doc_id"]][k] for k in ("text", "stock_code"))
            for r in selected))
    queue = data.get("queue")
    if queue is not None and _queue_matches(queue, main, checks) and not facts["outside_pilot"]:
        tables["queue"] = queue


def _queue_matches(queue, main, checks):
    if not checks.fields("queue", queue, dict(doc_id=str, task_id=str, task_type=str)):
        return False
    domain = pairs(main)
    ok = checks.unique("queue", queue)
    ok &= checks.links("queue", "不在主预测中", queue, "doc_id", ids(main))
    ok &= checks.check("queue", "任务或类型不符", len(queue),
                       sum(r["kind"] != r["task_type"] or not pairs([r]) <= domain for r in queue))
    required = {r["doc_id"] for r in main if r["review_required"]}
    ok &= checks.compare("queue", "review_required 与队列", required, ids(queue))
    return ok
