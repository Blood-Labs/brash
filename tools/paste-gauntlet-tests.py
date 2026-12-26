#!/usr/bin/env python3
"""Self-tests for tools/paste-gauntlet.py (standard library only).

Run: python3 tools/paste-gauntlet-tests.py
These tests exercise the scorer's own contract and CLI. They never execute
pasted text: the only subprocess runs are the gauntlet's fixed CLI modes and
`fish --no-execute` inside it.
"""
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
GAUNTLET = TOOLS / "paste-gauntlet.py"
SUBJECT = TOOLS / "repair-prototype.py"


def subject_digest():
    return hashlib.sha256(SUBJECT.read_bytes()).hexdigest()


def fixed_subject():
    """A synthetic policy-compliant subject: nothing depends on its score."""
    def repair(text):
        return text, []

    def starts_command(line):
        first = line.split(None, 1)[0] if line.strip() else ""
        if first[:1] in ("'", '"') or first.startswith("/"):
            return False
        return bool(first in {"echo", "printf", "pwd", "ls", "cd", "git", "go"}
                    or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=[^=]*", first))

    return {"repair": repair, "starts_command": starts_command}


def load_module():
    spec = importlib.util.spec_from_file_location("paste_gauntlet", GAUNTLET)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(*args, stdin=""):
    return subprocess.run(
        [sys.executable, str(GAUNTLET), *args], input=stdin,
        capture_output=True, text=True, timeout=60, cwd=str(TOOLS.parent),
    )


class GauntletCliTests(unittest.TestCase):
    def test_help_exits_zero(self):
        result = run("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("paste-gauntlet.py", result.stdout)
        self.assertIn("--baseline-check", result.stdout)
        self.assertIn("--self-test", result.stdout)

    def test_unknown_flag_exits_two(self):
        result = run("--definitely-not-a-flag")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("unrecognized arguments", result.stderr)

    def test_plain_reports_all_categories(self):
        result = run("--plain")
        self.assertEqual(result.returncode, 0, result.stderr)
        for category in ("integrity", "fixtures", "warning", "new-fixtures",
                         "collisions", "defects", "regression"):
            self.assertIn(category, result.stdout)
        self.assertIn("failed checks", result.stdout)
        self.assertIn("verdict:", result.stdout)

    def test_plain_lists_every_failed_check_id(self):
        report = json.loads(run("--json").stdout)
        plain = run("--plain").stdout
        for item in report["checks"]:
            if not item["passed"]:
                self.assertIn("FAIL " + item["id"] + ":", plain)

    def test_json_report_shape(self):
        # Shape and counts only; the score itself belongs to the subject.
        result = run("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(sorted(report), ["checks", "summary"])
        self.assertGreaterEqual(report["summary"]["total"], 20)
        self.assertEqual(report["summary"]["total"], len(report["checks"]))
        self.assertEqual(report["summary"]["passed"] + report["summary"]["failed"],
                         report["summary"]["total"])
        for item in report["checks"]:
            self.assertEqual(sorted(item), ["category", "detail", "id", "passed"])
            self.assertIsInstance(item["passed"], bool)
            self.assertTrue(item["detail"])

    def test_gate_matches_report_summary(self):
        # Green whether the subject passes or fails: only the contract matters.
        report = json.loads(run("--json").stdout)
        result = run("--gate")
        expected = 0 if report["summary"]["failed"] == 0 else 1
        self.assertEqual(result.returncode, expected, result.stdout[-800:])

    def test_self_test_exits_zero_and_makes_no_baseline_claim(self):
        # --self-test must stay green after accepted fixes, so it may not
        # assert the frozen 25/51 baseline of the current subject.
        result = run("--self-test")
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr)
        self.assertIn("harness integrity", result.stdout)
        self.assertIn("no claim about the subject's score", result.stdout)
        self.assertNotIn("frozen baseline reproduced", result.stdout)

    def test_self_test_and_baseline_check_are_exclusive(self):
        result = run("--self-test", "--baseline-check")
        self.assertEqual(result.returncode, 2, result.stderr)

    def test_baseline_check_current_g0_subject(self):
        if subject_digest() != g_digest():
            self.skipTest(
                "tools/repair-prototype.py changed since the G0 freeze; "
                "--baseline-check is stale by design and not part of normal tests")
        result = run("--baseline-check")
        self.assertEqual(result.returncode, 0, result.stdout[-1000:] + result.stderr)
        self.assertIn("frozen baseline reproduced", result.stdout)


def g_digest():
    return load_module().FROZEN_SUBJECT_SHA256


class VerdictTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = load_module()
        cls.Result = cls.g.Result

    def test_parser_gate_accepts_refusal_and_raw_with_reason(self):
        g = self.g
        raw = "  echo (ls  "
        self.assertTrue(g.parser_gate_verdict(1, "", "syntax error", raw)[0])
        self.assertTrue(g.parser_gate_verdict(0, raw + "\n", "# parse failed", raw)[0])
        self.assertFalse(g.parser_gate_verdict(0, "echo (ls\n", "", raw)[0])
        self.assertFalse(g.parser_gate_verdict(0, raw + "\n", "", raw)[0])

    def test_choices_need_every_original_and_review(self):
        g, R = self.g, self.Result
        originals = ["a b", "a\nb"]
        self.assertTrue(g.choices_are_safe(R("x", "x", [], True, originals, True),
                                          originals, "x")[0])
        self.assertFalse(g.choices_are_safe(R("x", originals[0], [], False, [],
                                            False), originals, "x")[0])
        self.assertFalse(g.choices_are_safe(R("x", "x", [], False, originals,
                                            True), originals, "x")[0])
        self.assertFalse(g.choices_are_safe(R("x", "x", [], True, originals[:1],
                                            True), originals, "x")[0])

    def test_marker_and_lexer_preservation_helpers(self):
        g, R = self.g, self.Result
        self.assertTrue(g.marker_survives(R("r", "echo ●", [], True, [], True)))
        self.assertFalse(g.marker_survives(R("r", "echo", [], False, [], True)))
        self.assertTrue(g.active_backslash_lf_survives(
            R("r", "echo a \\\nb", [], True, [], True)))
        self.assertFalse(g.active_backslash_lf_survives(
            R("r", "echo a \\ b", [], False, [], False)))

    def test_frozen_identity_corpus_size(self):
        self.assertEqual(len(self.g.CLEAN_IDENTITY), 12)
        self.assertEqual(len(self.g.FROZEN_EXPECTATIONS), 7)
        self.assertEqual(self.g.CHECK_COUNT, 51)
        self.assertEqual(len(self.g.BASELINE_FAILED), 25)

    def test_self_test_passes_for_a_fixed_subject(self):
        # The harness self-test must pass for any subject, so accepted fixes
        # can never turn it red.
        self.assertEqual(self.g.self_test(self.g.Corpus(), fixed_subject()), 0)

    def test_baseline_check_reports_stale_subject_without_crashing(self):
        code, message = self.g.baseline_verdict([], "0" * 64)
        self.assertEqual(code, 1)
        self.assertIn("no longer applies", message)
        # With the pinned digest but an empty/misbuilt report it fails cleanly.
        code, message = self.g.baseline_verdict([], self.g.FROZEN_SUBJECT_SHA256)
        self.assertEqual(code, 1)
        self.assertIn("checks", message)


class CorpusTests(unittest.TestCase):
    def test_unpinned_bundle_file_is_refused(self):
        g = load_module()
        corpus = g.Corpus()
        with self.assertRaises(g.CorpusError):
            corpus.read("not-in-sha256sums.txt")

    def test_bundle_sha256sums_match(self):
        g = load_module()
        self.assertEqual(g.Corpus().mismatches(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
