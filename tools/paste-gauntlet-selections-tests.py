#!/usr/bin/env python3
"""Self-tests for tools/paste-gauntlet-selections.py (standard library only).

Run: python3 tools/paste-gauntlet-selections-tests.py
The CLI tests assert the report contract and that the score is computed live;
they never assert the current pass count, so a future prototype fix cannot turn
these tests red. The only subprocess is the scorer itself (whose subject runs
fish with `--no-execute` only); no pasted text is executed here.
"""
import importlib.util
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
SCORER = TOOLS / "paste-gauntlet-selections.py"


def load_module():
    spec = importlib.util.spec_from_file_location("paste_gauntlet_selections",
                                                  SCORER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(*args):
    return subprocess.run(
        [sys.executable, str(SCORER), *args],
        capture_output=True, text=True, timeout=60, cwd=str(TOOLS.parent),
    )


class SelectorCliTests(unittest.TestCase):
    def test_help_exits_zero(self):
        result = run("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("paste-gauntlet-selections.py", result.stdout)
        self.assertIn("--self-test", result.stdout)
        self.assertIn("--gate", result.stdout)

    def test_unknown_flag_exits_two(self):
        result = run("--definitely-not-a-flag")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("unrecognized arguments", result.stderr)

    def test_plain_and_json_are_exclusive(self):
        result = run("--plain", "--json")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("not allowed with argument", result.stderr)

    def test_plain_reports_live_reachability(self):
        result = run("--plain")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"reachable \d+/\d+")
        self.assertIn("missing:", result.stdout)
        for label in ("raw changes:", "review failures:"):
            self.assertIn(label, result.stdout)

    def test_plain_lists_every_failed_key(self):
        report = json.loads(run("--json").stdout)
        plain = run("--plain").stdout
        for item in report["selections"]:
            if not item["passed"]:
                self.assertIn("FAIL", plain)
                self.assertIn(item["key"], plain)

    def test_json_report_shape(self):
        # Shape and consistency only: the pass count belongs to the subject.
        result = run("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(sorted(report),
                         ["environment", "selections", "summary"])
        summary = report["summary"]
        for field in ("total", "reachable", "missing", "raw_changes",
                      "review_failures", "candidate_misses"):
            self.assertIn(field, summary)
        self.assertEqual(summary["total"], len(report["selections"]))
        self.assertEqual(summary["reachable"],
                         sum(1 for item in report["selections"]
                             if item["passed"]))
        for item in report["selections"]:
            self.assertIn("key", item)
            self.assertIsInstance(item["passed"], bool)
            self.assertTrue(item["detail"])

    def test_gate_matches_json_summary(self):
        # Green for any subject: only the contract (all reachable -> 0) matters.
        report = json.loads(run("--json").stdout)
        result = run("--gate")
        summary = report["summary"]
        expected = 0 if (summary["total"] == 35
                         and summary["reachable"] == summary["total"]) else 1
        self.assertEqual(result.returncode, expected, result.stdout[-1200:])

    def test_self_test_exits_zero_without_a_subject_claim(self):
        result = run("--self-test")
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr)
        self.assertIn("corpus checksums", result.stdout)
        self.assertIn("no claim about the subject's score", result.stdout)
        self.assertNotIn("reachable ", result.stdout)

    def test_render_uses_the_supplied_summary_not_a_baseline(self):
        # A synthetic report must be rendered from its own counts, proving the
        # plain summary is not a hardcoded 31/35.
        module = load_module()
        data = {
            "summary": {
                "total": 2, "reachable": 1, "missing": ["second"],
                "raw_changes": [], "review_failures": [],
                "candidate_misses": ["second"], "review_not_required": 0,
            },
            "selections": [
                {"key": "first", "rows": 2, "cols": 80, "passed": True,
                 "detail": "raw retained; review required; original reachable"},
                {"key": "second", "rows": 2, "cols": 80, "passed": False,
                 "detail": "missing candidate: 'a b'"},
            ],
            "environment": {"subject": "subject", "subject_sha256": "0" * 64,
                            "corpus": "corpus", "sha256sums_entries": 1,
                            "fish": "/usr/bin/fish"},
        }
        text = module.render_plain(data)
        self.assertIn("reachable 1/2", text)
        self.assertIn("missing: second", text)


class VerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_module()

    def test_compliant_multi_row_passes(self):
        copy, original = "a b\n  c", "a b c"
        got = self.m.score_selection(copy, original, {
            "raw": copy, "review": True,
            "candidates": ["a b c", "a b\nc"]})
        self.assertTrue(got["passed"])
        self.assertEqual(got["reasons"], [])

    def test_missing_candidate_fails_with_reason(self):
        copy = "a b\n  c"
        got = self.m.score_selection(copy, "a b c", {
            "raw": copy, "review": True, "candidates": []})
        self.assertFalse(got["passed"])
        self.assertIn("missing candidate", "; ".join(got["reasons"]))

    def test_review_false_fails_with_reason(self):
        copy = "a b\n  c"
        got = self.m.score_selection(copy, "a b c", {
            "raw": copy, "review": False, "candidates": ["a b c"]})
        self.assertFalse(got["passed"])
        self.assertIn("review not required", got["reasons"])

    def test_raw_mismatch_fails_with_reason(self):
        copy = "a b\n  c"
        got = self.m.score_selection(copy, "a b c", {
            "raw": copy.replace("  ", " "), "review": True,
            "candidates": ["a b c"]})
        self.assertFalse(got["passed"])
        self.assertIn("raw changed", got["reasons"])

    def test_clean_single_row_does_not_need_review(self):
        got = self.m.score_selection("echo ok", "echo ok", {
            "raw": "echo ok", "review": False, "candidates": ["echo ok"]})
        self.assertTrue(got["passed"])
        self.assertFalse(got["review_required"])

    def test_warned_single_row_still_needs_review(self):
        got = self.m.score_selection("echo ok", "echo ok", {
            "raw": "echo ok", "warnings": ["truncated"], "review": False,
            "candidates": ["echo ok"]})
        self.assertFalse(got["passed"])
        self.assertIn("review not required", got["reasons"])

    def test_call_analyze_reports_crash_and_return_shape(self):
        def boom(_copy):
            raise RuntimeError("nope")

        result, error = self.m.call_analyze(boom, "x")
        self.assertIsNone(result)
        self.assertIn("RuntimeError", error)
        result, error = self.m.call_analyze(lambda _copy: "not a dict", "x")
        self.assertIsNone(result)
        self.assertIn("expected dict", error)
        result, error = self.m.call_analyze(None, "x")
        self.assertIsNone(result)
        self.assertIn("absent", error)

    def test_copy_rows_ignores_blank_rows(self):
        self.assertEqual(self.m.copy_rows("a\n  \nb"), 2)
        self.assertEqual(self.m.copy_rows("a\r\n b\r\n"), 2)


class CorpusTests(unittest.TestCase):
    def test_bundle_sha256sums_match(self):
        module = load_module()
        corpus = module.Corpus()
        self.assertEqual(corpus.mismatches(), [])
        self.assertGreater(corpus.verify_all(), 0)

    def test_unpinned_bundle_file_is_refused(self):
        module = load_module()
        with self.assertRaises(module.CorpusError):
            module.Corpus().read("not-in-sha256sums.txt")


if __name__ == "__main__":
    unittest.main(verbosity=2)
