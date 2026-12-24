"""Build a standalone redacted replay. Only allowlisted fields leave memory."""
import json

from .annotation import ENUMS
from .ingestion import EastmoneyExport, split_items
from .processing import build_tasks, clean_documents, document_key, normalize_text, stock_code
from .quality import day, validate
from .risk import observe
from .sources import Batch, load

BATCH = "20260409_103659_002506_softmark"
DIGEST = "9108464f0e0c26a8daa86f0a5ff3326eda9b3662bea0492aea0490abd35e8778"
TARGET = "002506.SZ"


def require(condition):
    if not condition:
        raise ValueError("Historical export reconciliation failed")


def historical_snapshot(root):
    source = Batch(root, BATCH, pinned_digest=DIGEST)
    data = load(source, raw_reader=EastmoneyExport(source).items)
    require(all(v is not None for v in data.values()))
    tables, facts, checks = validate(data)
    require(not any(c["status"] == "FAIL" for c in checks))
    require(facts["annotated"] == 0 and "queue" in tables)
    rows = split_items(data["raw"])
    clean, dropped = clean_documents(rows)
    generated, mapping = build_tasks(clean, TARGET)
    # Compare actual unmasked fields before substituting tokens. A masked match alone
    # could otherwise conceal a mismatch in the input, timestamps or task order.
    reference = {r["doc_id"]: r for r in data["clean"]}
    require({r["doc_id"] for r in clean} == set(reference))
    for r in clean:
        old = reference[r["doc_id"]]
        fields = ("stock_code", "text", "reply_text", "source_post_id", "reply_id")
        require(all(r.get(k) == old.get(k) for k in fields))
        time = "publish_time" if r["kind"] == "post" else "reply_publish_time"
        require(r[time].replace(" ", "T") == old[time].removesuffix("Z"))
    exported = {t["doc_id"]: t for t in tables["tasks"]}
    for t in generated:
        row = t["data"]
        old = exported[row["doc_id"]]
        require(t["id"] == old["task_id"])
        require(all(row.get(k) == old.get(k) for k in
                    ("task_type", "text", "stock_code", "quality_flag", "short_text_flag", "source_post_id")))
    require(len(generated) == len(exported))
    original_mapping = {m["doc_id"]: m for m in data["mapping"]}
    require(all(all(original_mapping[m["doc_id"]][k] == v for k, v in m.items()) for m in mapping))
    require({r["doc_id"] for r in dropped} ==
            {"post:" + str(r["post_id"]) for r in data["filtered"]})

    # Batch-local surrogate keys preserve equality and parent joins without a reverse lookup.
    keys = {document_key(row): i for i, row in enumerate(rows, 1)}
    texts, originals, codes = {}, {}, {}

    def alias(key):
        return key.split(":")[0] + ":" + str(keys[key])

    def mask(text):
        return "T" + str(texts.setdefault(text, len(texts) + 1)) if text else ""

    def code(raw):
        value = stock_code(raw)
        if not value or value == TARGET:
            return value
        return "S" + str(codes.setdefault(value, len(codes) + 1))

    for r in rows:
        post = r["kind"] == "post"
        key = document_key(r)
        r["post_id" if post else "reply_id"] = keys[key]
        field = "post_content" if post else "reply_text"
        original = r[field]
        tag = originals.setdefault(original, len(originals) + 1)
        r[field] = f"<span id='{tag}'>" + mask(normalize_text(original)) + "</span>"
        if post:
            r.update(stockbar_code=code(r["stockbar_code"]), post_last_time=day(r["post_last_time"]),
                     post_publish_time=day(r["post_publish_time"]))
        else:
            r.update(source_post_id=keys["post:" + str(r["source_post_id"])],
                     source_post_code=code(r["source_post_code"]),
                     reply_publish_time=day(r["reply_publish_time"]))

    expected = []
    for t in tables["tasks"]:
        expected.append(dict(doc_id=alias(t["doc_id"]), task_id=t["task_id"], kind=t["kind"],
                             text=mask(t["text"]), source=code(reference[t["doc_id"]]["stock_code"]),
                             signals=observe(t), quality_flag=t["quality_flag"],
                             short_text_flag=t["short_text_flag"]))

    attempts = []
    for r in data["predictions"]:
        old = exported[r["doc_id"]]
        require(all(r[k] == old[k] for k in ("text", "task_id", "kind", "task_type", "stock_code")))
        row = {k: r[k] for k in ("run", "task_id", "task_type", "kind", "llm_status")}
        response = None
        success = r["llm_status"] == "api_ok" and not r["llm_error"]
        if success:
            labels = {k: r[k + "_llm"] for k in ENUMS}
            for name in ("claim", "evidence"):
                labels[name] = "present" if r[name + "_llm"].strip() else ""
            response = json.dumps(labels, sort_keys=True)
        row.update(doc_id=alias(r["doc_id"]), text=mask(r["text"]), stock_code=code(r["stock_code"]),
                   response=response, llm_error="provider_error" if r["llm_error"] else "",
                   review_required=r["review_required"] if success else None)
        attempts.append(row)
    gold = [dict(id=r["task_id"], kind=r["kind"], data=dict(doc_id=alias(r["doc_id"])))
            for r in tables["gold"]]
    queue = [dict(task_id=r["task_id"], doc_id=alias(r["doc_id"]), task_type=r["task_type"],
                  kind=r["kind"]) for r in data["queue"]]
    return dict(batch=BATCH, digest=DIGEST, files=len(source.audit), target=TARGET, raw=rows,
                attempts=attempts, expected=expected, queue=queue, gold=gold)
