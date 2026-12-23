"""Synthetic checks for source integrity and snapshot boundaries."""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("source_audit", ROOT / "scripts/audit_sources.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class SourceAuditTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / "outputs"
        scratch.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_output_outside_new_project_is_rejected_before_source_access(self):
        args = ["audit_sources.py", "--data-root", str(self.root), "--output-dir", str(ROOT.parent)]
        with patch.object(sys, "argv", args):
            with self.assertRaisesRegex(ValueError, "inside the project"):
                audit.main()

    def test_existing_snapshot_is_not_overwritten(self):
        output = self.root / "evidence"
        output.mkdir()
        snapshot = output / "source_manifest.json"
        snapshot.write_text("original-synthetic-snapshot", encoding="utf-8")
        args = ["audit_sources.py", "--data-root", str(self.root), "--output-dir", str(output)]
        with patch.object(sys, "argv", args):
            with self.assertRaises(FileExistsError):
                audit.main()
        self.assertEqual(snapshot.read_text(encoding="utf-8"), "original-synthetic-snapshot")

    def test_source_change_is_reported_and_not_repaired(self):
        source = self.root / "source.txt"
        source.write_bytes(b"changed synthetic bytes")
        manifest = self.root / "manifest.json"
        manifest.write_text(json.dumps({"sources": [{"root_alias": "data", "relative_path": "source.txt", "exists": True, "sha256": hashlib.sha256(b"original").hexdigest()}]}), encoding="utf-8")
        result = audit.verify_manifest({"data": self.root}, manifest)
        self.assertEqual(result["status"], "CONFLICT")
        self.assertEqual(result["changed"], ["source.txt"])
        self.assertEqual(source.read_bytes(), b"changed synthetic bytes")

    def test_manifest_source_traversal_is_rejected(self):
        manifest = self.root / "manifest.json"
        manifest.write_text(json.dumps({"sources": [{"root_alias": "data", "relative_path": "../outside.txt", "exists": False}]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "escapes"):
            audit.verify_manifest({"data": self.root}, manifest)


if __name__ == "__main__":
    unittest.main()
