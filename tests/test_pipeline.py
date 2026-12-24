"""No historical files, network, credentials, or third-party services are needed."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fintext import annotation as ai, pipeline, risk
from fintext.__main__ import main
from fintext.evaluation import evaluate
from fintext.ingestion import EastmoneyExport, ingest, split_items
from fintext.processing import build_tasks, clean_documents, normalize_text
from fintext.quality import task_rows, validate
from fintext.replay import BATCH, DIGEST, historical_snapshot
from fintext.sources import Batch, LAYERS, PILOT


def example():
    return split_items(pipeline.demo()["raw"])


def tasks():
    return task_rows(build_tasks(clean_documents(example())[0], "000001")[0])


class IngestionTests(unittest.TestCase):
    def test_offline_export_allowlist(self):
        class Source:
            def pair(self, layer, template):
                return [dict(row, user_id="hidden") for row in example()]

        self.assertEqual(ingest(EastmoneyExport(Source())), example())
        for row in ({}, {"reply_id": 1}, dict(example()[0], kind="comment")):
            with self.assertRaises(ValueError):
                split_items([row])

    def test_digest_mismatch_blocks_parsing(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder) / LAYERS[0] / "demo"
            directory.mkdir(parents=True)
            (directory / "bad.json").write_bytes(b"{")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                Batch(folder, "demo", pinned_digest=DIGEST)


class ProcessingTests(unittest.TestCase):
    def test_clean_and_keep_short_text(self):
        self.assertEqual(normalize_text("   <p>甲</p> \t 乙 \x00 "), "甲 乙")
        self.assertEqual(normalize_text("<img src='demo'>"), "")
        raw = example()
        raw[2]["reply_text"] = "好"
        clean, dropped = clean_documents(raw)
        self.assertEqual(dropped, [dict(doc_id="post:2", reason="empty_text_after_clean", row=2)])
        self.assertTrue(clean[1]["short_text_flag"])
        self.assertEqual(clean[1]["reply_text"], "好")

    def test_revision_precedence_and_ties(self):
        post, _, comment, _ = example()
        clean, discarded = clean_documents([
            post, dict(post, post_content="new", post_last_time="2031-01-01"),
            dict(post, post_content="late", post_last_time="2031-01-01"),
            comment, dict(comment, reply_text="later")])
        self.assertEqual([clean[0]["text"], clean[1]["reply_text"]], ["new", "later"])
        self.assertEqual([r["row"] for r in discarded], [1, 3, 4])
        with self.assertRaises(ValueError):
            clean_documents([comment, dict(comment, source_post_id=99)])

    def test_mapping_and_source_fallback(self):
        raw = example()
        raw[2]["source_post_code"] = "600000"
        clean, _ = clean_documents(raw)
        self.assertEqual([r["doc_id"] for r in clean], ["post:1", "comment:1", "comment:2"])
        self.assertEqual(clean[1]["stock_code"], "000001.SZ")
        self.assertEqual(clean[2]["parent_status"], "raw_only")
        labeled, mapping = build_tasks(clean, "000001")
        self.assertEqual(mapping[2]["source_post_id"], "2")
        self.assertEqual(labeled[2]["data"]["source_stock_code"], "000002.SZ")
        self.assertEqual(labeled[2]["data"]["stock_code"], "000001.SZ")
        orphan = clean_documents([raw[2]])[0][0]
        self.assertEqual((orphan["parent_status"], orphan["stock_code"]), ("missing", "600000.SH"))
        _, _, checks = validate(dict(raw=raw[2:], clean=[orphan]))
        self.assertTrue(any(c["status"] == "FAIL" for c in checks))

    def test_repeated_raw_rows_have_one_document(self):
        source = pipeline.demo()
        source["raw"] *= 2
        data, _, _ = pipeline.rebuild(source, "mock")
        self.assertEqual([len(data[k]) for k in ("raw", "clean", "tasks")], [4, 3, 3])
        self.assertFalse(any(c["status"] == "FAIL" for c in validate(data)[2]))


class AnnotationTests(unittest.TestCase):
    def test_versioned_json_and_enum_validation(self):
        msg = ai.request(tasks()[0])
        self.assertEqual(json.loads(msg[1]["content"])["stock_code"], "000001.SZ")
        obj = json.loads(ai.mock_response(msg))
        raw = json.dumps(dict(obj, noise_flag=" Non-Noise "))
        self.assertEqual(ai.parse_response(raw)["noise_flag_llm"], "non_noise")
        bad = ["{", "[]", "null", raw + " text", '{"a":1,"a":2}', json.dumps(dict(obj, extra=1)),
               json.dumps(dict(obj, confidence=None)), json.dumps(dict(obj, stance="other"))]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                ai.parse_response(value)

    def test_batches_isolate_failures(self):
        def offline(messages):
            if "继续拿" in messages[1]["content"]:
                raise TimeoutError("private diagnostic")
            return ai.mock_response(messages)

        with self.assertRaises(ValueError):
            list(ai.generate_attempts(tasks(), provider=offline))
        with self.assertRaises(ValueError):
            list(ai.generate_attempts(tasks(), enable_api=True))
        rows = list(ai.generate_attempts(tasks(), 2, provider=offline, enable_api=True))
        self.assertNotIn("private diagnostic", str(rows))
        ok, failed = ai.validate_attempts(tasks(), rows, 2, "api")
        self.assertEqual([r["batch"] for r in ok], [1, 2])
        self.assertEqual((failed[0]["index"], failed[0]["reason"]), (2, "provider_error"))
        with self.assertRaises(ValueError):
            list(ai.chunks(rows, 0))

    def test_validate_every_attempt_including_duplicates(self):
        t = tasks()
        first = next(ai.generate_attempts(t))
        attempts = [first, dict(first, text="wrong"), dict(first, task_id=8),
                    dict(first, stock_code="wrong"), dict(first, llm_error="error"),
                    dict(first, response="{}"), dict(first, llm_status="api_ok")]
        valid, failed = ai.validate_attempts(t, attempts, 3, "mock")
        self.assertEqual(len(valid), 1)
        self.assertEqual([r["reason"] for r in failed], ["text_mismatch", "task_mismatch",
                          "task_mismatch", "invalid_status", "invalid_response", "invalid_status"])

    def test_no_self_scoring_or_unclear_placeholders(self):
        pred = [dict(doc_id="x", stance_llm="bullish")]
        for refs in (pred, [dict(doc_id="x", source="human_adjudication", verified=True,
                                 adjudicator="a", stance="unclear")]):
            self.assertEqual(set(evaluate(pred, pred, refs).values()), {"TBD"})

    def test_separate_adjudications_and_independent_raters(self):
        votes = [dict(doc_id=i, source="human", independent=True, rater=r, stance=label)
                 for i, label in enumerate(("bullish", "bearish")) for r in ("A", "B")]
        refs = [dict(v, source="human_adjudication", adjudicator="C", verified=True) for v in votes[::2]]
        result = evaluate([dict(doc_id=0, stance_llm="bearish"), dict(doc_id=1, stance_llm="bearish")],
                          votes, refs)
        self.assertEqual(result["Accuracy"], .5)
        self.assertEqual(result["Cohen's Kappa"], 1)
        self.assertAlmostEqual(result["F1"], 1/3)


class RiskTests(unittest.TestCase):
    def test_ambiguity_multi_entity_conflict_and_no_mutation(self):
        t = dict(tasks()[0], text="000001 600000 下跌但继续拿")
        row = next(ai.generate_attempts([t]))
        row.update(ai.parse_response(row["response"]), stance_llm="bearish")
        decision = risk.assess(risk.observe(t), row)
        self.assertEqual(decision["priority"], "high")
        self.assertIn("multi_entity_risk", decision["reasons"])
        self.assertIn("fact_vs_action_conflict", decision["reasons"])
        self.assertEqual(decision["changes"]["stance_llm"], "neutral")
        self.assertEqual(row["stance_llm"], "bearish")
        row["stance_llm"] = "unclear"
        self.assertIn("stance_unclear", risk.assess(risk.observe(t), row)["reasons"])


class PipelineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.enterContext(patch.object(pipeline, "OUTPUTS", self.root))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("offline only")))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def cli(self, dest, *args):
        return main(["pipeline", "--output-dir", str(self.root / dest), *args])

    def test_redaction_preserves_links_but_not_private_fields(self):
        raw = example()
        raw[0].update(post_id=87654321, post_content="<p>private-body</p>", user_id="private-user")
        raw[2].update(source_post_id=87654321)
        clean, _ = clean_documents(raw)
        items, mapping = build_tasks(clean, "002506")
        t = task_rows(items)[0]
        p = dict(t, run=PILOT, review_required=True, llm_status="api_ok", llm_error="",
                 stance_llm="unclear", noise_flag_llm="noise", has_reason_llm="no_reason",
                 confidence_llm="low", claim_llm="private-claim", evidence_llm="private-evidence")
        queue = [dict(mapping[0], kind="post")]
        source = dict(raw=raw, clean=clean, tasks=items, mapping=mapping, gold=[], predictions=[p],
                      queue=queue, filtered=[dict(post_id=2, filter_reason="empty_text_after_clean")])
        with patch("fintext.replay.Batch"), patch("fintext.replay.load", return_value=source):
            snapshot = historical_snapshot(self.root)
        for value in ("87654321", "private-", "user_id", "000002"):
            self.assertNotIn(value, json.dumps(snapshot))
        rebuilt, _, _ = pipeline.rebuild(snapshot, "history")
        self.assertEqual(rebuilt["raw"][2]["source_post_id"], rebuilt["raw"][0]["post_id"])
        self.assertEqual(snapshot["attempts"][0]["text"], rebuilt["tasks"][0]["data"]["text"])

    def test_mock_end_to_end_and_output_protection(self):
        self.assertEqual(self.cli("new", "--batch-size", "2"), 0)
        run = self.root / "new"
        manifest = json.loads((run / "manifest.json").read_bytes())
        self.assertEqual((manifest["queries"], len(manifest["figures"]), manifest["batches"]), (6, 4, 2))
        self.assertEqual(manifest["counts"]["unique"], 3)
        self.assertFalse(manifest["network"])
        for name in ("human_labels", "adjudications"):
            self.assertEqual(json.loads((run / "private" / (name+".json")).read_bytes()), [])
        for name, sha in manifest["artifacts"].items():
            self.assertEqual(pipeline.digest((run / name).read_bytes()), sha)
        self.assertNotIn("comment:1", (run / "metrics.json").read_text())
        self.assertEqual(self.cli("new"), 2)
        self.assertEqual(self.cli("../outside"), 2)
        self.assertEqual(self.cli("nested", "--source-root", str(self.root)), 2)

    def test_history_replay_without_real_files(self):
        snap = pipeline.demo()
        ts = tasks()
        attempts = [dict(r, llm_status="api_ok", run=PILOT, review_required=True)
                    for r in ai.generate_attempts(ts)]
        attempts.extend([dict(attempts[0], run="prior"),
                         dict(attempts[1], run="failed", llm_status="api_error",
                              llm_error="provider_error", response=None)])
        expected = [dict(t, source=t["source_stock_code"], signals=risk.observe(t)) for t in ts]
        queue = [dict(kind=t["kind"], task_id=str(t["task_id"]), doc_id=t["doc_id"],
                      task_type=t["kind"]) for t in ts]
        snap.update(batch=BATCH, digest=DIGEST, expected=expected, attempts=attempts, queue=queue, gold=[])
        with patch.object(pipeline, "historical_snapshot", return_value=snap):
            self.assertEqual(self.cli("first", "--source-root", str(self.root / "source")), 0)
        first = self.root / "first"
        self.assertEqual(self.cli("second", "--replay-dir", str(first)), 0)
        metrics = (first / "metrics.json").read_bytes()
        self.assertEqual(metrics, (self.root / "second/metrics.json").read_bytes())
        facts = json.loads(metrics)["facts"]
        self.assertEqual((facts["unique"], facts["duplicates"], facts["failed_attempts"]), (3, 1, 1))
        (first / "private/snapshot.json").write_bytes(b"{}")
        self.assertEqual(self.cli("bad", "--replay-dir", str(first)), 2)
        self.assertFalse((self.root / "bad/metrics.json").exists())

    def test_invalid_prediction_blocks_analysis(self):
        with patch.object(ai, "generate_attempts", return_value=[dict(task_id=1, doc_id="invalid")]):
            self.assertEqual(self.cli("bad"), 2)
        folder = self.root / "bad"
        self.assertFalse((folder / "metrics.json").exists())
        self.assertEqual(json.loads((folder / "manifest.json").read_text())["status"], "failed")
        self.assertTrue((folder / "private/failures.json").exists())
