from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from forge_runtime.engine.eval_grade import gaia_match, grade


class GaiaScoringTests(unittest.TestCase):
    def test_numbers_lists_and_text_follow_distinct_rules(self):
        self.assertTrue(gaia_match("$1,000.0", "1000"))
        self.assertTrue(gaia_match("Blue ; 2.00", "blue,2"))
        self.assertFalse(gaia_match("2,blue", "blue,2"))
        self.assertTrue(gaia_match("New-York", "new york"))
        self.assertFalse(gaia_match("wrong", "1000"))


class FrozenGradingTests(unittest.IsolatedAsyncioTestCase):
    async def test_hle_judging_is_explicit_and_cached_without_agent_reruns(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "HLE"
            data.mkdir()
            source = data / "all.json"
            source.write_text(json.dumps([{"id": "one", "question": "What?", "answer": "BLUE", "problem_type": "text"}]))
            run = root / "run"
            run.mkdir()
            (run / "config.json").write_text(json.dumps({"cases_sha256": {str(source): hashlib.sha256(source.read_bytes()).hexdigest()},
                "case_ids": ["one"], "conditions": ["fold_on"]}))
            (run / "results.jsonl").write_text(json.dumps({"task_id": "one", "condition": "fold_on", "status": "completed",
                "output": "FINAL_ANSWER: Blue", "prediction": "Blue"}) + "\n")
            judged = {"correct": True, "tokens": {"input": 5, "output": 5}, "reasoning": "equivalent", "extracted_final_answer": "Blue"}
            with patch("forge_runtime.engine.eval_grade.load_env_file"), patch("forge_runtime.engine.eval_grade.resolve_api_config", return_value=("http://example.invalid/v1", "fake", True)), patch("forge_runtime.engine.eval_grade.semantic_judge", new_callable=AsyncMock, return_value=judged) as judge:
                pending = await grade(run, judge_model="judge")
                self.assertFalse(pending["complete"])
                judge.assert_not_awaited()
                complete = await grade(run, run_judge=True, judge_model="judge")
                self.assertTrue(complete["complete"])
                await grade(run, run_judge=True, judge_model="judge")
                self.assertEqual(judge.await_count, 1)
