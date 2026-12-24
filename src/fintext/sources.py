"""Verify only the four selected layer directories. Never follow manifest paths."""
import csv
import hashlib
import io
import json
import re
from pathlib import Path

import pyarrow.parquet as pq

LAYERS = ("1_raw_gubaspider", "2_cleaned_harvesttext",
          "3_labeled_label-studio", "4_preview_exports")
PILOT = "api_pilot_20p70_seed20260412"
BASE = "llm_preannotate/v2_logiclite/"
KINDS = ("post", "comment")


def decode(data, suffix):
    if suffix == ".parquet":
        return pq.read_table(io.BytesIO(data)).to_pylist()
    text = data.decode("utf-8-sig")
    if suffix == ".csv":
        return list(csv.DictReader(io.StringIO(text, newline="")))
    if suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    if suffix == ".json":
        return json.loads(text)
    raise ValueError("Unsupported format")


class Batch:
    def __init__(self, root, batch, checksums=None, *, pinned_digest=None):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", batch):
            raise ValueError("Invalid batch name")
        self.root = Path(root).resolve(strict=True)
        self.batch = batch
        self.files, self.audit = {}, {}
        if (checksums is None) == (pinned_digest is None):
            raise ValueError("Choose exactly one verification method")
        expected = self._expected(checksums, batch) if checksums is not None else {}
        self._read_files(expected, pinned_digest)

    @staticmethod
    def _expected(checksums, batch):
        expected = {}
        with Path(checksums).open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                path = row["relative_path"].replace("\\", "/")
                if not any(path.startswith(f"{d}/{batch}/") for d in LAYERS):
                    continue
                if path in expected or ".." in path.split("/"):
                    raise ValueError("Ambiguous checksum entry")
                expected[path] = row["sha256"].lower()
        if not expected:
            raise ValueError("No checksums for selected batch")
        return expected

    def _read_files(self, expected, pinned_digest):
        batch = self.batch
        for i, layer in enumerate(LAYERS):
            folder = self.root / layer / batch
            if folder.resolve() != folder:
                raise ValueError("Redirected batch directory")
            for p in sorted(folder.rglob("*")):
                if p.is_symlink():
                    raise ValueError("Symlink in batch")
                if not p.is_file():
                    continue
                rel = p.relative_to(self.root).as_posix()
                # Parse exactly the bytes verified, even if files change later.
                data = p.read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                want = expected.pop(rel, None)
                status = "OK" if pinned_digest or digest == want else "MISMATCH" if want else "UNLISTED"
                self.audit[rel] = (len(data), digest, status)
                if status == "OK":
                    self.files[i, p.relative_to(folder).as_posix()] = data
        for name in expected:
            self.audit[name] = (0, "", "MISSING")
        if pinned_digest is not None:
            # Match the ordered aggregate recorded by the Round 06 audit before parsing.
            hashes = "".join(row[1] for row in self.audit.values())
            if not hashes or hashlib.sha256(hashes.encode()).hexdigest() != pinned_digest:
                raise ValueError("Historical batch digest mismatch")

    def read(self, layer, path):
        return decode(self.files[layer, path], Path(path).suffix)

    def predictions(self):
        pattern = re.compile(BASE + r"([^/]+)/(posts|comments)/[^/]+_api_llm_predictions\.json")
        result = []
        for layer, name in self.files:
            match = pattern.fullmatch(name)
            if layer == 2 and match:
                for row in self.read(layer, name):
                    result.append(dict(row, run=match[1], kind=match[2][:-1]))
        return result

    def pair(self, layer, template):
        return [dict(row, kind=k) for k in KINDS
                for row in self.read(layer, template.format(k=k))]

    def gold(self):
        rows = []
        for kind in KINDS:
            name, = [n for i, n in self.files if i == 2 and
                     re.fullmatch(fr"gold_set_{kind}s_\d+_fixed.json", n)]
            rows.extend(dict(t, kind=kind) for t in self.read(2, name))
        return rows


def load(batch, *, raw_reader=None):
    """Keep independent analyses available when a source group fails."""
    jobs = {
        "raw": raw_reader or (lambda: batch.pair(0, "{k}s_raw.jsonl")),
        "clean": lambda: batch.pair(1, "{k}s_clean.parquet"),
        "tasks": lambda: batch.pair(2, "labelstudio_tasks_{k}s_v2_logiclite.json"),
        "mapping": lambda: batch.read(2, "task_id_mapping_v2_logiclite.csv"),
        "gold": batch.gold,
        "predictions": batch.predictions,
        "queue": lambda: batch.pair(2, BASE + PILOT +
                                    "/{k}s/labelstudio_tasks_{k}s_v2_logiclite_api_review_queue.csv"),
        "filtered": lambda: batch.read(3, "filtered_posts_preview.csv"),
        "crawl": lambda: batch.read(0, "crawl_raw.jsonl"),
        "manifest": lambda: batch.read(0, "manifest.json")["record_counts"],
        "summary": lambda: batch.read(1, "cleaning_quality_report.json")["summary"],
    }
    tables = {}
    for key, fn in jobs.items():
        try:
            tables[key] = fn()
        except (KeyError, ValueError, TypeError, csv.Error):
            tables[key] = None
    # A partial ledger must not silently change the duplicate denominator.
    for path, (_, _, status) in batch.audit.items():
        if status != "OK" and BASE in path and path.endswith("_api_llm_predictions.json"):
            tables["predictions"] = None
    return tables
