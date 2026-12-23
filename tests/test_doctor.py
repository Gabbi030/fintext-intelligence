"""Acceptance tests for honest status reporting and an offline, secret-free CLI."""

import contextlib
import io
import json
import os
import unittest
from unittest.mock import patch

from fintext.__main__ import main
from fintext.doctor import inspect_environment


class DoctorTests(unittest.TestCase):
    def test_missing_dependency_blocks_cli(self):
        output = io.StringIO()
        with patch("fintext.doctor.importlib.util.find_spec", return_value=None):
            with contextlib.redirect_stdout(output):
                result = main(["doctor", "--profile", "data"])
        report = json.loads(output.getvalue())
        self.assertEqual(result, 2)
        self.assertEqual(report["status"], "BLOCKED_DEPENDENCIES")
        self.assertFalse(report["pipeline_validated"])
        self.assertTrue(all(not d["available"] for d in report["dependencies"]))

    def test_bootstrap_does_not_connect_or_expose_environment(self):
        sentinel = "synthetic-test-sentinel-not-a-real-credential"
        output = io.StringIO()
        with patch.dict(os.environ, {"FINTEXT_API_KEY": sentinel}):
            with patch("socket.socket", side_effect=AssertionError("Network forbidden")):
                with contextlib.redirect_stdout(output):
                    result = main(["doctor", "--profile", "bootstrap"])
        self.assertEqual(result, 0)
        self.assertNotIn(sentinel, output.getvalue())
        report = json.loads(output.getvalue())
        self.assertFalse(report["network_called"])
        self.assertFalse(report["pipeline_validated"])

    def test_installed_dependencies_are_not_a_validated_pipeline(self):
        with patch("fintext.doctor.importlib.util.find_spec", return_value=object()):
            with patch("fintext.doctor.importlib.metadata.version", return_value="test-version"):
                report = inspect_environment("llm")
        self.assertEqual(report["status"], "READY_FOR_CHECKS")
        self.assertFalse(report["pipeline_validated"])

    def test_unknown_profile_is_rejected(self):
        with self.assertRaises(ValueError):
            inspect_environment("pretend-live-run")


if __name__ == "__main__":
    unittest.main()
