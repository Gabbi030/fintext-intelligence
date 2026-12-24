"""Offline, create-only replay of the audited batch or a synthetic mock batch."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import annotation, risk
from .analysis import publish
from .evaluation import evaluate
from .ingestion import split_items
from .metrics import QUERIES, aggregate
from .processing import build_tasks, clean_documents, document_key
from .quality import task_rows, validate
from .replay import BATCH, DIGEST, historical_snapshot, require

OUTPUTS = Path(__file__).resolve().parents[2] / "outputs"


def demo():
    date = "2030-02-01"
    raw = [
        dict(post_id=1, post_publish_time=date, post_content="<b>看多</b>，订单增长", stockbar_code="000001"),
        dict(post_id=2, post_publish_time=date, post_content="<img>", stockbar_code="000002"),
        dict(reply_id=1, source_post_id=1, reply_publish_time=date, reply_text="跌破但继续拿",
             source_post_code="000001"),
        dict(reply_id=2, source_post_id=2, reply_publish_time=date, reply_text="参考 000003，不确定",
             source_post_code="000002"),
    ]
    return dict(batch="synthetic", raw=raw, target="000001.SZ")


def digest(content):
    return hashlib.sha256(content).hexdigest()


def save(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        stream.write("\n")


def load_snapshot(folder):
    meta = json.loads((folder / "manifest.json").read_bytes())
    content = (folder / "private/snapshot.json").read_bytes()
    require(meta["status"] == "succeeded" and digest(content) == meta["input_sha256"])
    snapshot = json.loads(content)
    require(snapshot["batch"] == BATCH and snapshot["digest"] == DIGEST)
    return snapshot


def rebuild(snapshot, mode):
    raw = split_items(snapshot["raw"])
    clean, discarded = clean_documents(raw)
    # SQL counts one source document per key, including roots with no valid body.
    canonical = {document_key(row): row for row in raw}
    for doc in clean:
        canonical[doc["doc_id"]] = raw[doc["source_row"] - 1]
    raw = list(canonical.values())
    if mode == "history":
        expected = {t["doc_id"]: t for t in snapshot["expected"]}
        require(len(clean) == len(expected))
        for doc in clean:
            old = expected[doc["doc_id"]]
            require(doc["stock_code"] == old["source"])
            # Length and URL information cannot be reconstructed from a body token.
            doc.update(quality_flag=old["quality_flag"], short_text_flag=old["short_text_flag"])
    tasks, mapping = build_tasks(clean, snapshot["target"])
    flat = task_rows(tasks)
    signals = {}
    for t in flat:
        key = t["doc_id"]
        if mode == "history":
            require(all(t[k] == expected[key][k] for k in ("task_id", "text", "kind")))
            signals[key] = expected[key]["signals"]
        else:
            signals[key] = risk.observe(t)
    return dict(raw=raw, clean=clean, tasks=tasks, mapping=mapping, mode=mode), discarded, signals


def process(snapshot, mode, size, out, manifest):
    private = out / "private"
    data, discarded, signals = rebuild(snapshot, mode)
    for name in ("clean", "tasks", "mapping"):
        save(private / (name + ".json"), data[name])
    save(private / "discarded.json", discarded)
    tables, _, checks = validate(data)
    if any(c["status"] == "FAIL" for c in checks) or not tables.get("tasks"):
        save(out / "quality_failure.json", checks)
        raise ValueError("Document or task integrity failure")
    tasks = tables["tasks"]
    history = mode == "history"
    attempts = snapshot["attempts"] if history else list(annotation.generate_attempts(tasks, size))
    save(private / "attempts.json", attempts)
    good, failures = annotation.validate_attempts(tasks, attempts, size, mode)
    save(private / "failures.json", failures)
    manifest.update(attempts=len(attempts), batches=(len(attempts)+size-1)//size,
                    failures=dict(Counter(f["reason"] for f in failures)))
    if not good or any(f["reason"] != "provider_error" for f in failures):
        raise ValueError("Broken prediction contract")
    if not history:
        for r in good:
            r["review_required"] = risk.assess(signals[r["doc_id"]], r)["review_required"]
        data["queue"] = [dict(task_id=str(r["task_id"]), task_type=r["kind"],
                              kind=r["kind"], doc_id=r["doc_id"]) for r in good if r["review_required"]]
    else:
        data.update(queue=snapshot["queue"], gold=snapshot["gold"])
    # Preserve the historical denominator. Failed rows carry status, never labels.
    data["predictions"] = good + [r for r in attempts if r["llm_error"]]
    tables, facts, checks = validate(data)
    if any(c["status"] == "FAIL" for c in checks) or "queue" not in tables:
        save(out / "quality_failure.json", checks)
        raise ValueError("Prediction or queue integrity failure")
    selected = tables["predictions"]
    decisions = [risk.assess(signals[r["doc_id"]], r) for r in selected]
    recommended = {r["doc_id"] for r in decisions if r["review_required"]}
    queued = {r["doc_id"] for r in tables["queue"]}
    save(private / "predictions.json", selected)
    save(private / "rule_suggestions.json", decisions)
    save(private / "queue.json", tables["queue"])
    save(private / "human_labels.json", [])
    save(private / "adjudications.json", [])
    facts.update(evaluation=evaluate(selected), raw_posts=sum(r["kind"] == "post" for r in data["raw"]),
                 raw_rows=len(snapshot["raw"]),
                 raw_comments=sum(r["kind"] == "comment" for r in data["raw"]),
                 clean_comments=facts["clean_count"] - facts["clean_posts"],
                 queued=len(queued), recommended=len(recommended), queue_difference=len(queued ^ recommended),
                 revisions=sum(bool(r["changes"]) for r in decisions), failed_attempts=len(failures),
                 discarded=dict(Counter(d["reason"] for d in discarded)))
    if history:
        facts["empty_after"] = facts["discarded"].get("empty_text_after_clean", 0)
    results = aggregate(tables, facts["labels_valid"])
    missing = [name[3:] for name in QUERIES if name[3:] not in results]
    figures = publish(out, facts, checks, results, missing, mode=mode)
    manifest.update(counts=facts, figures=figures, queries=len(results),
                    quality=dict(Counter(c["status"] for c in checks)))
    if missing:
        raise ValueError("Incomplete analysis")


def run(args):
    mode = "history" if args.source_root or args.replay_dir else "mock"
    out = Path(args.output_dir).resolve()
    if (OUTPUTS.resolve() != OUTPUTS or not out.is_relative_to(OUTPUTS) or out == OUTPUTS
            or out.exists() or Path(args.output_dir).is_symlink() or args.batch_size < 1):
        raise ValueError("Use a new directory under outputs/ and a positive batch size")
    for source in (args.source_root, args.replay_dir):
        if source and out.is_relative_to(Path(source).resolve()):
            raise ValueError("Cannot write inside input")
    out.mkdir(parents=True, exist_ok=False)
    private = out / "private"
    private.mkdir(mode=0o700)
    manifest = dict(run_id=uuid4().hex, started=datetime.now(timezone.utc).isoformat(), mode=mode,
                    batch_size=args.batch_size, status="failed", network=False,
                    schema="v2_logiclite", rules=risk.VERSION, processing="eastmoney-offline-1",
                    prompt=annotation.PROMPT_VERSION if mode == "mock" else "unknown",
                    prediction_source="mock_response" if mode == "mock" else "legacy_postprocessed_export")
    try:
        if args.source_root:
            snapshot = historical_snapshot(args.source_root)
        elif args.replay_dir:
            snapshot = load_snapshot(Path(args.replay_dir))
        else:
            snapshot = demo()
        file = private / "snapshot.json"
        save(file, snapshot)
        content = file.read_bytes()
        manifest.update(input_sha256=digest(content), batch=snapshot["batch"],
                        source_digest=snapshot.get("digest"), source_files=snapshot.get("files"))
        process(json.loads(content), mode, args.batch_size, out, manifest)
        manifest["status"] = "succeeded"
    except (OSError, ValueError, KeyError, TypeError) as exc:
        manifest["error_class"] = type(exc).__name__
    finally:
        manifest["finished"] = datetime.now(timezone.utc).isoformat()
        manifest["artifacts"] = {p.relative_to(out).as_posix(): digest(p.read_bytes())
                                 for p in sorted(out.rglob("*")) if p.is_file()}
        save(out / "manifest.json", manifest)
    print(json.dumps(dict(status=manifest["status"], mode=mode, counts=manifest.get("counts", {}))))
    return 0 if manifest["status"] == "succeeded" else 2
