from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forge_runtime.engine.benchmark_reports import benchmark_library
from forge_runtime.engine.config import load_env_file


class BenchmarkLibraryTests(unittest.TestCase):
    def test_only_counts_and_whitelisted_run_fields_are_exposed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data/benchmarks/GAIA"
            data.mkdir(parents=True)
            (data / "all.json").write_text(json.dumps([{"answer": "not-for-browser"}]))
            run = root / ".forge/folding-eval/run-1"
            run.mkdir(parents=True)
            (run / "summary.json").write_text(json.dumps({"cases": 1, "overall": {"fold_on": {"attempted": 0, "total": 1}}, "api_key": "not-for-browser"}))
            result = benchmark_library(root)
            self.assertEqual(result["total_tasks"], 1)
            self.assertEqual(result["runs"][0]["id"], "run-1")
            self.assertNotIn("not-for-browser", json.dumps(result))
            self.assertIsNone(result["runs"][0]["grading"])

    def test_unconfigured_project_does_not_inherit_parent_repository_key(self):
        with tempfile.TemporaryDirectory() as temporary:
            parent = Path(temporary)
            (parent / ".env").write_text("APIKEY=parent-secret\n")
            project = parent / "forge"
            (project / ".git").mkdir(parents=True)
            with patch.dict("os.environ", {}, clear=True), patch("forge_runtime.engine.config.Path.cwd", return_value=project):
                load_env_file()
                import os
                self.assertNotIn("APIKEY", os.environ)


if __name__ == "__main__":
    unittest.main()
