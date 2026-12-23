"""Generate two synthetic documents locally for the CLI and integration tests."""
import argparse
import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from fintext.sources import BASE, LAYERS, PILOT


def prediction(i, review=False, run=PILOT):
    return dict(kind="comment", task_type="comment", task_id=i, doc_id=f"comment:{i}",
                review_required=review, llm_status="api_ok", llm_error="", run=run,
                stance_llm="neutral", noise_flag_llm="noise", confidence_llm="low",
                has_reason_llm="no_reason", text="sample", stock_code="demo")


def queue(i):
    return dict(kind="comment", task_type="comment", task_id=str(i), doc_id=f"comment:{i}")


def task(i):
    return dict(kind="comment", id=i, data=dict(doc_id=f"comment:{i}", task_type="comment",
                stock_code="demo", publish_time="2024-02-01", text="sample"))


def clean(i, date="2024-02-01"):
    return dict(kind="comment", doc_id=f"comment:{i}", reply_id=str(i), source_post_id="9",
                reply_text="sample", reply_publish_time=date, stock_code="demo")


def make_batch(base):
    root = base / "inputs"
    sums = base / "checksums.tsv"
    manifest = ["sha256\trelative_path"]

    def write(layer, name, value):
        file = root / LAYERS[layer] / "demo" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        if file.suffix == ".parquet":
            pq.write_table(pa.Table.from_pylist(value), file)
        elif file.suffix == ".jsonl":
            file.write_text("".join(json.dumps(row)+"\n" for row in value))
        else:
            file.write_text(value if isinstance(value, str) else json.dumps(value))
        digest = hashlib.sha256(file.read_bytes()).hexdigest()
        manifest.append(f"{digest}\t{file.relative_to(root)}")
        return file

    date = "2024-02-01"
    raw = [dict(post_id=9, post_content="sample", post_publish_time=date, stockbar_code="demo"),
           dict(reply_id=1, source_post_id=9, reply_text="sample",
                reply_publish_time=date, source_post_code="demo")]
    write(0, "manifest.json", {"record_counts":{"split":{"posts":1,"comments":1}}})
    write(0, "crawl_raw.jsonl", raw)
    write(1, "cleaning_quality_report.json", {"summary":{"combined_total_after":2}})
    write(2, "task_id_mapping_v2_logiclite.csv",
          "task_id,doc_id,task_type\n9,post:9,post\n1,comment:1,comment\n")
    write(3, "filtered_posts_preview.csv", "post_id,filter_reason\n")
    for i, (kind, key) in enumerate([("post",9),("comment",1)]):
        doc = f"{kind}:{key}"
        write(0, kind+"s_raw.jsonl", [raw[i]])
        record = clean(key) if i else dict(doc_id=doc, text="sample", publish_time=date,
                                           stock_code="demo")
        write(1, kind+"s_clean.parquet", [record])
        item = task(key)
        item["data"].update(doc_id=doc, task_type=kind)
        write(2, f"labelstudio_tasks_{kind}s_v2_logiclite.json", [item])
        write(2, f"gold_set_{kind}s_1_fixed.json", [item])
        prefix = BASE + PILOT + f"/{kind}s/labelstudio_tasks_{kind}s_v2_logiclite_api_"
        pred = dict(prediction(key, True), doc_id=doc, task_type=kind)
        write(2, prefix+"llm_predictions.json", [pred])
        last = write(2, prefix+"review_queue.csv",
                     f"task_id,doc_id,task_type\n{key},{doc},{kind}\n")
    sums.write_text("\n".join(manifest)+"\n")
    return root, sums, last


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    destination = parser.parse_args().destination
    destination.mkdir(parents=True, exist_ok=False)
    make_batch(destination)
    print("Created synthetic batch demo (1 post, 1 comment).")
