"""Synthetic inputs only. No path to research assets is required."""
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq

from fintext.analysis import run
from fintext.figures import draw
from fintext.metrics import aggregate
from fintext.quality import Checks, day, deduplicate, ratio, validate
from fintext.sources import Batch, decode, LAYERS


from generate_demo import clean, make_batch, prediction, queue, task


class AnalysisTests(unittest.TestCase):
    def test_csv_and_parquet_preserve_identifiers(self):
        data = [{"code": "001"}]
        self.assertEqual(decode(b"code\n001\n", ".csv"), data)
        stream = io.BytesIO()
        pq.write_table(pa.Table.from_pylist(data), stream)
        self.assertEqual(decode(stream.getvalue(), ".parquet"), data)

    def test_jsonl(self):
        self.assertEqual(decode(b'{"n":1}\n\n{"n":2}', ".jsonl"), [{"n":1}, {"n":2}])

    def test_bad_hash_excluded_and_unrelated_batch_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            f = root / LAYERS[0] / "sample" / "a.json"
            f.parent.mkdir(parents=True)
            f.write_bytes(b"[]")
            manifest = root / "sums.tsv"
            digest = hashlib.sha256(f.read_bytes()).hexdigest()
            manifest.write_text(f"sha256\trelative_path\n{digest}\t{f.relative_to(root)}\n"
                                f"{digest}\t{LAYERS[0]}/other/a.json\n")
            b = Batch(root, "sample", manifest)
            self.assertEqual(b.read(0, "a.json"), [])
            self.assertEqual(len(b.audit), 1)
            f.write_bytes(b"unreadable")
            b = Batch(root, "sample", manifest)
            self.assertEqual(b.files, {})
            self.assertEqual(next(iter(b.audit.values()))[-1], "MISMATCH")
            with self.assertRaises(ValueError):
                Batch(root, "../sample", manifest)

    def test_refuse_source_and_existing_output(self):
        with tempfile.TemporaryDirectory() as folder:
            for out in (folder, Path(folder)/"nested"):
                with self.assertRaises(ValueError):
                    run(SimpleNamespace(output_dir=out, source_root=folder))

    def test_key_and_null_checks(self):
        c = Checks()
        self.assertTrue(c.unique("clean", [clean(1), clean(2)]))
        self.assertFalse(c.unique("clean", [clean(1), clean(1)]))
        self.assertFalse(c.fields("clean", [{"text": "  "}, {}, {"text": 4}], {"text": str}))
        self.assertEqual([r["bad"] for r in c.rows], [0,1,2,1])
        self.assertIsNone(ratio(0, 0))
        self.assertIsNone(day("2024-02-31"))

    def test_raw_link_and_date(self):
        raw = [dict(kind="post", post_id=9, post_content="other", post_publish_time="2024-02-01",
                    stockbar_code="demo"),
               dict(kind="comment", reply_id=1, source_post_id=9, reply_text="sample",
                    reply_publish_time="2024-02-01", source_post_code="demo")]
        _, facts, checks = validate(dict(raw=raw, clean=[clean(1, "bad")]))
        self.assertEqual(facts["parent_missing"], 1)
        bad = {r["rule"] for r in checks if r["bad"]}
        self.assertIn("时间无法解析", bad)
        self.assertNotIn("无原始文档", bad)
        self.assertNotIn("评论父帖不在原始表", bad)
        _, _, checks = validate(dict(raw=raw, clean=[clean(3)]))
        self.assertTrue(any(r["rule"]=="无原始文档" and r["bad"]==1 for r in checks))

    def test_mapping_and_orphans(self):
        data = dict(tasks=[task(1)], mapping=[queue(1)], predictions=[prediction(2)])
        tables, _, _ = validate(data)
        self.assertIn("tasks", tables)
        self.assertNotIn("predictions", tables)
        data["mapping"] = [queue(2)]
        self.assertNotIn("tasks", validate(data)[0])

    def test_pilot_precedence_and_failure_filter(self):
        older = prediction(1, False, "earlier")
        pilot = prediction(1, True)
        failed = dict(prediction(2), llm_status="api_error")
        self.assertEqual(deduplicate([older, pilot]), [pilot])
        self.assertEqual(deduplicate([pilot, older]), [pilot])
        _, facts, _ = validate(dict(predictions=[failed, older, pilot]))
        self.assertEqual(facts["successes"], 2)
        self.assertEqual(facts["unique"], 1)

    def test_queue_bidirectional(self):
        for rows in ([], [queue(2)], [queue(1), queue(1)], [queue(9)]):
            data = dict(predictions=[prediction(1, True), prediction(2)], queue=rows)
            self.assertNotIn("queue", validate(data)[0])
        data["queue"] = [queue(1)]
        self.assertIn("queue", validate(data)[0])

    def test_overlapping_synthetic_cohorts(self):
        # Deliberately different sizes from the private batch.
        data = dict(predictions=[prediction(i, i%3==0) for i in range(10)]
                    + [prediction(i, run="small") for i in range(4)],
                    queue=[queue(i) for i in range(0,10,3)], gold=[task(i) for i in range(5, 21)])
        t, f, _ = validate(data)
        self.assertEqual((f["successes"], f["unique"], len(t["queue"]), f["gold"], f["overlap"]),
                         (14, 10, 4, 16, 5))

    def test_sql_daily_coverage_retention_labels_review_and_context(self):
        data = dict(predictions=[prediction(1, True)], queue=[queue(1)],
                    tasks=[task(1),task(2)], mapping=[queue(1),queue(2)],
                    clean=[clean(1), clean(2)])
        t, _, _ = validate(data)
        t["raw"] = [{"kind":"comment"}]*4
        out = aggregate(t)
        self.assertEqual(out["daily"], [dict(day="2024-02-01",posts=0,comments=2,total=2)])
        self.assertEqual(out["coverage"][0]["coverage"], .5)
        self.assertEqual(out["retention"][0]["retention"], .5)
        self.assertEqual(out["review"][0]["review_rate"], 1)
        self.assertEqual(out["context"][0]["comments"], 2)
        self.assertEqual(len(out["labels"]), 4)
        self.assertTrue(all(r["share"]==1 for r in out["labels"]))

    def test_render_only_aggregate_charts(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "figures"
            names = draw({"daily":[dict(day="2024-02-01",posts=1,comments=1,total=2)]}, target)
            self.assertEqual(names, ["daily"])
            self.assertTrue((target/"daily.png").read_bytes().startswith(b"\x89PNG"))

    def test_complete_synthetic_cli_and_partial_rerun(self):
        import json
        from fintext.__main__ import main

        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            root, sums, last = make_batch(base)
            args = ["analyze-batch", "--source-root", str(root), "--batch-id", "demo",
                    "--checksums", str(sums), "--output-dir"]
            self.assertEqual(main(args+[str(base/"out")]), 0)
            result = json.loads((base/"out/metrics.json").read_text())
            self.assertEqual(result["facts"]["overlap"], 2)
            self.assertEqual(len(list((base/"out/figures").glob("*.png"))), 4)
            self.assertNotIn("comment:1", json.dumps(result))
            last.write_text("changed")
            self.assertEqual(main(args+[str(base/"partial")]), 2)
            partial = json.loads((base/"partial/metrics.json").read_text())
            self.assertEqual(partial["excluded_files"], 1)
            self.assertNotIn("review", partial["results"])
            self.assertIn("daily", partial["results"])
