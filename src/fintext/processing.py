"""Deterministic post/comment processing. No filesystem or network side effects."""
import re
from datetime import datetime

from .quality import day
from .sources import KINDS


def normalize_text(text):
    if text is None:
        return ""
    if not isinstance(text, str):
        raise ValueError("Invalid body type")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[\x00-\x1f\x7f]", "", text)
    return " ".join(text.split())


def stock_code(value):
    code = str(value or "").strip()
    if re.fullmatch(r"[0-9]{6}", code):
        return code + (".SZ" if code[0] in "023" else ".SH")
    return code


def document_key(row):
    return ("post:" + str(row["post_id"]) if row["kind"] == "post"
            else "comment:" + str(row["reply_id"]))


def clean_documents(rows):
    """Choose valid revisions, keeping a ledger of every suppressed source row."""
    selected, discarded = {}, []
    for n, row in enumerate(rows, 1):
        post = row["kind"] == "post"
        key = document_key(row)
        text = normalize_text(row["post_content" if post else "reply_text"])
        if not text:
            discarded.append(dict(doc_id=key, row=n, reason="empty_text_after_clean"))
            continue
        published = row["post_publish_time" if post else "reply_publish_time"]
        revision = (row.get("post_last_time") or published) if post else published
        if not day(published) or not day(revision):
            raise ValueError("Unparseable source timestamp")
        rank = (datetime.fromisoformat(revision), -n if post else n)
        prev = selected.get(key)
        if prev:
            if not post and prev[1]["source_post_id"] != row["source_post_id"]:
                raise ValueError("Conflicting thread roots")
            discarded.append(dict(doc_id=key, row=n if rank < prev[0] else prev[3],
                                  reason="superseded"))
            if rank < prev[0]:
                continue
        selected[key] = rank, row, text, n

    # Keep the parent index even where an image-only root was filtered out.
    roots = {r["post_id"]: stock_code(r["stockbar_code"]) for r in rows if r["kind"] == "post"}
    for _, row, _, _ in selected.values():
        if row["kind"] == "post":
            roots[row["post_id"]] = stock_code(row["stockbar_code"])
    clean = []
    for key, (_, row, text, n) in selected.items():
        post = row["kind"] == "post"
        short = len(text) < (10 if post else 4)
        medium = len(text) < (50 if post else 8) or re.search(r"https?://|www\.", text, re.I)
        low = len(text) < (20 if post else 4)
        doc = dict(doc_id=key, kind=row["kind"], source_row=n,
                   short_text_flag=short, quality_flag="low" if low else "medium" if medium else "high")
        if post:
            doc.update(text=text, publish_time=row["post_publish_time"],
                       stock_code=roots[row["post_id"]], code_basis="post")
        else:
            root = row["source_post_id"]
            parent = "post:" + str(root)
            doc.update(reply_text=text, reply_id=str(row["reply_id"]), source_post_id=str(root),
                       reply_publish_time=row["reply_publish_time"], thread_root_id=parent,
                       parent_status="clean" if parent in selected else "raw_only" if root in roots else "missing",
                       stock_code=roots.get(root) or stock_code(row["source_post_code"]),
                       code_basis="post" if roots.get(root) else "comment")
        clean.append(doc)
    return clean, discarded


def build_tasks(clean, target):
    tasks, mapping = [], []
    for kind in KINDS:
        for doc in (r for r in clean if r["kind"] == kind):
            i = len(tasks) + 1
            post = kind == "post"
            data = dict(doc_id=doc["doc_id"], task_type=kind, label_schema_version="v2_logiclite",
                        text=doc["text" if post else "reply_text"],
                        publish_time=doc["publish_time" if post else "reply_publish_time"],
                        stock_code=stock_code(target) or doc["stock_code"],
                        source_stock_code=doc["stock_code"], short_text_flag=doc["short_text_flag"],
                        quality_flag=doc["quality_flag"])
            if not post:
                data.update(source_post_id=doc["source_post_id"], parent_status=doc["parent_status"])
            tasks.append(dict(id=i, kind=kind, data=data))
            mapping.append(dict(task_id=str(i), task_type=kind, doc_id=doc["doc_id"],
                                source_post_id=doc.get("source_post_id", doc["doc_id"].split(":")[1])))
    return tasks, mapping
