"""Tests for tools/consensus_runner.py and calibration/evaluate.py.

Fixture runs only: nothing here calls a model. Run from the repository root:
    python3 -m unittest tests/calibration/test_consensus_runner.py
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools import consensus_runner as cr  # noqa: E402

_spec = importlib.util.spec_from_file_location("evaluate", ROOT / "calibration" / "evaluate.py")
evaluate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evaluate)


def F(entry, verdict="flag"):
    return {"entry_id": entry, "verdict": verdict, "span": ""}


class ConsensusTests(unittest.TestCase):
    def test_keeps_only_recurring_flags(self):
        runs = [[F("non-sequitur")], [F("non-sequitur"), F("straw-man")], [F("non-sequitur")], [], [F("straw-man")]]
        kept = cr.consensus(runs, 3, "flag")
        self.assertEqual([k["entry_id"] for k in kept], ["non-sequitur"])
        self.assertEqual(kept[0]["count"], 3)
        kept2 = cr.consensus(runs, 2, "flag")
        self.assertEqual(sorted(k["entry_id"] for k in kept2), ["non-sequitur", "straw-man"])

    def test_possible_issue_not_counted_as_flag(self):
        runs = [[F("bulverism", "possible_issue")]] * 5
        self.assertEqual(cr.consensus(runs, 1, "flag"), [])
        self.assertEqual(len(cr.consensus(runs, 5, "any")), 1)

    def test_one_run_counts_once_per_entry(self):
        runs = [[F("post-hoc"), F("post-hoc")], [], []]
        self.assertEqual(cr.consensus(runs, 2, "flag"), [])

    def test_screen_levels(self):
        flags3 = cr.consensus([[F("a")], [F("a")], [F("a")], [], []], 1, "flag")
        self.assertEqual(cr.screen(flags3, flags3, 3, 2), "block")
        flags2 = cr.consensus([[F("a")], [F("a")], [], [], []], 1, "flag")
        self.assertEqual(cr.screen(flags2, flags2, 3, 2), "quarantine")
        flags1 = cr.consensus([[F("a")], [], [], [], []], 1, "flag")
        self.assertEqual(cr.screen(flags1, flags1, 3, 2), "pass")
        poss = cr.consensus([[F("b", "possible_issue")]] * 3 + [[], []], 1, "any")
        self.assertEqual(cr.screen([], poss, 3, 2), "quarantine")


class PromptTests(unittest.TestCase):
    def test_prompt_has_no_verdicts_or_labels(self):
        contract = (ROOT / "idea_detection" / "EXTRACTOR_PROMPT.md").read_text(encoding="utf-8")
        p = cr.build_prompt(contract, "G001", "Some passage.")
        self.assertIn("passage_id: G001", p)
        self.assertIn("Some passage.", p)
        for word in ("gold", "previous run", "consensus"):
            self.assertNotIn(word, p.lower().replace(contract.lower(), ""))

    def test_parse_fenced_json(self):
        fence = chr(96) * 3
        self.assertEqual(cr.parse_json_object(fence + "json\n{\"a\": 1}\n" + fence), {"a": 1})


class EndToEndFixtureTests(unittest.TestCase):
    def test_fixture_replay_and_failed_run_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            passages = tmp / "p.jsonl"
            passages.write_text(json.dumps({"id": "X1", "passage": "Text."}) + "\n")
            fixture = {"X1": {str(i): {"findings": [F("non-sequitur")] if i <= 3 else []} for i in range(1, 5)}}
            fixture["X1"]["5"] = {"findings": "bad"}  # malformed -> recorded failure
            fx = tmp / "fx.json"
            fx.write_text(json.dumps(fixture))
            rc = cr.main([str(passages), "--fixture", str(fx), "--out", str(tmp / "out"), "-n", "5", "-k", "3"])
            self.assertEqual(rc, 0)
            row = json.loads((tmp / "out" / "consensus.jsonl").read_text().splitlines()[0])
            self.assertEqual(row["kept_flags"][0]["entry_id"], "non-sequitur")
            self.assertEqual(row["runs_ok"], 4)
            summary = json.loads((tmp / "out" / "summary.json").read_text())
            self.assertEqual(summary["source"], "fixture")
            self.assertEqual(summary["failed_runs"], 1)
            hashes = {e["prompt_sha256"] for e in row["log"]}
            self.assertEqual(len(hashes), 1)

    def test_ir_fixture_goes_through_checker(self):
        ir = json.loads((ROOT / "idea_detection" / "fixtures" / "method_ex1_ad_hominem.json").read_text())
        from idea_detection.check import load_catalog, load_patterns
        found, kind = cr.run_findings(ir, ir.get("source_text", ""), load_catalog(), load_patterns())
        self.assertEqual(kind, "idea_ir_checked")
        self.assertIn("ad-hominem", {f["entry_id"] for f in found if f["verdict"] == "flag"})


class EvaluateTests(unittest.TestCase):
    def test_rates(self):
        gold = [{"id": "A", "verdict": "fallacy", "category": "fallacy", "entry_ids": ["x"]},
                {"id": "B", "verdict": "clean", "category": "lookalike", "entry_ids": []}]
        cons = [{"id": "A", "n": 3, "per_run": [[F("x")], [F("x")], []]},
                {"id": "B", "n": 3, "per_run": [[F("y")], [], []]}]
        res = evaluate.evaluate(gold, cons, "t")["flag"]
        self.assertEqual(res["single_runs"][0]["fp"], 1)
        self.assertEqual(res["consensus"]["entry_k2_of_3"]["fp"], 0)
        self.assertEqual(res["consensus"]["entry_k2_of_3"]["tp"], 1)
        self.assertEqual(res["recurrence"]["flags_total"], 3)
        self.assertEqual(res["recurrence"]["recur_same_entry_in_another_run"], 2)


if __name__ == "__main__":
    unittest.main()
