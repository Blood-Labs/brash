#!/usr/bin/env python3
"""paste-gauntlet-selections.py - second, independent scorer for the replay.

Measures the current `tools/repair-prototype.py` review contract against all 35
recorded selections in `brash-paste-replay.zip`'s `selections.json`: for every
recorded `copy`, `analyze(copy)` must keep the exact `raw`, require review when
the paste is ambiguous, and expose the recorded `original` among `candidates`.
It reads the current subject and the current corpus; it hardcodes neither a
pass nor a fail baseline, so a future prototype change is scored live.

This scorer is deliberately separate from `tools/paste-gauntlet.py`: it scores
one question (selection reachability) with a simpler report, and verifies every
SHA256SUMS entry before scoring. The subject is loaded with `runpy.run_path`
and its `known_command` is pinned to the same fixed index the gauntlet uses,
so suggested text and candidate order never depend on the host PATH.

Path independence, precisely: candidate enumeration itself calls `decide()`
for the baseline separator, so the command index can influence the order and
the suggested text. Because a multi-row paste below the candidate cap enumerates
every boundary combination, the reachable set does not vary with PATH on the
recorded corpus; the pin keeps output identical across hosts anyway. Fish is
still required, because `repair()`'s parse check decides warnings and a warned
paste offers only the raw frame. `--self-test` needs neither fish nor the
subject: it checks the corpus checksums and the scorer's own verdict logic.

Safety: no candidate or pasted text is ever executed. The only subprocess is
fish's syntax-only parse inside the subject (`fish --no-config --no-execute`).

Usage:
  python3 tools/paste-gauntlet-selections.py [--plain | --json]
  python3 tools/paste-gauntlet-selections.py --gate
  python3 tools/paste-gauntlet-selections.py --self-test
Exit 0 when a report is produced, the gate passes, or the self-test passes;
1 when the corpus/subject cannot be loaded, the gate fails, or the self-test
fails; 2 on bad flags (including `--plain --json`).
"""
import argparse
import hashlib
import json
import runpy
import shutil
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
ZIP_PATH = ROOT / "brash-paste-replay.zip"
SUBJECT_PATH = ROOT / "tools" / "repair-prototype.py"
ZIP_PREFIX = "brash-review/"
SELECTIONS_NAME = "selections.json"

# The recorded corpus is frozen at 35 selections; this is a corpus-size pin for
# --gate/--self-test, not a pass/fail baseline (the pass count is always live).
EXPECTED_SELECTIONS = 35

# Same fixed command index as tools/paste-gauntlet.py, so the two scorers agree
# on suggested text and never consult the host PATH. Duplicated on purpose so
# this remains an independent scorer rather than an import of the gauntlet.
COMMAND_INDEX = frozenset(
    "git ls w id go npm diff grep sed cat rsync cp /usr/bin/true".split()
)


class CorpusError(Exception):
    """The frozen replay bundle cannot be read or does not match SHA256SUMS."""


class Corpus:
    def __init__(self, path=ZIP_PATH):
        try:
            self.archive = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile) as exc:
            raise CorpusError(f"cannot open {path}: {exc}") from exc
        try:
            listing = self.archive.read(
                ZIP_PREFIX + "SHA256SUMS").decode("utf-8")
        except KeyError as exc:
            raise CorpusError("SHA256SUMS missing from the replay bundle") from exc
        self.sums = {}
        for line in listing.splitlines():
            if not line.strip():
                continue
            digest, _, name = line.partition("  ")
            digest, name = digest.strip(), name.strip()
            if len(digest) != 64 or not name:
                raise CorpusError(f"malformed SHA256SUMS line: {line!r}")
            self.sums[name] = digest

    def read(self, name):
        """Read one bundle file, refusing anything not pinned by SHA256SUMS."""
        if name not in self.sums:
            raise CorpusError(f"{name} is not pinned by the bundle's SHA256SUMS")
        try:
            data = self.archive.read(ZIP_PREFIX + name)
        except KeyError as exc:
            raise CorpusError(f"bundle is missing {name}") from exc
        if hashlib.sha256(data).hexdigest() != self.sums[name]:
            raise CorpusError(f"SHA256 mismatch for {name}; evidence is not frozen")
        return data

    def json(self, name):
        return json.loads(self.read(name).decode("utf-8"))

    def mismatches(self):
        bad = []
        for name, digest in self.sums.items():
            try:
                data = self.archive.read(ZIP_PREFIX + name)
            except KeyError:
                bad.append((name, "missing"))
                continue
            if hashlib.sha256(data).hexdigest() != digest:
                bad.append((name, "sha256"))
        return bad

    def verify_all(self):
        """Verify every pinned entry; any drift makes the evidence unusable."""
        bad = self.mismatches()
        if bad:
            shown = ", ".join(name for name, _ in bad[:4])
            raise CorpusError(f"{len(bad)} SHA256SUMS entries failed: {shown}")
        return len(self.sums)


def load_subject(path=SUBJECT_PATH):
    """Load the prototype and pin its command knowledge to the frozen index."""
    module = runpy.run_path(str(path))
    known = module.get("known_command")
    if callable(known):
        known.__globals__["shutil"] = SimpleNamespace(
            which=lambda word: word if word in COMMAND_INDEX else None
        )
    return module


def short(text, width=64):
    text = repr(text)
    return text if len(text) <= width else text[: width - 1] + "…"


def candidate_texts(value):
    """Candidate strings from strings or contract-shaped dicts with `text`."""
    if not isinstance(value, (list, tuple)):
        return []
    out = []
    for item in value:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict) and isinstance(item.get("text"), str):
            out.append(item["text"])
    return out


def copy_rows(copy):
    """Count non-blank rows of the paste as recorded (no subject normalization).

    The accepted contract says a multi-row paste requires review. Counting the
    recorded bytes keeps the expectation independent of the subject under test;
    the recorded corpus has no single-row clean selection today, but a future
    one is scored on raw + reachability without demanding a spurious review.
    """
    rows = copy.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return sum(1 for row in rows if row.strip())


def score_selection(copy, original, result):
    """Pure verdict for one selection: exact raw, review when due, original.

    A warned result is always expected to force review (the contract offers only
    the raw frame then), so the expectation combines the recorded row count with
    the result's own declared warnings and never borrows the subject's normalize.
    """
    warnings = result.get("warnings") if isinstance(result, dict) else None
    multi_row = copy_rows(copy) > 1
    expect_review = multi_row or bool(warnings)
    reasons = []

    raw_ok = isinstance(result, dict) and result.get("raw") == copy
    if not raw_ok:
        reasons.append("raw changed")

    review = result.get("review") if isinstance(result, dict) else False
    review_ok = (review is True) if expect_review else True
    if not review_ok:
        reasons.append("review not required")

    candidates = candidate_texts(result.get("candidates")) \
        if isinstance(result, dict) else []
    original_ok = original in candidates
    if not original_ok:
        reasons.append("missing candidate: " + short(original, 56))

    passed = raw_ok and review_ok and original_ok
    if passed:
        required = "review required" if expect_review else "review not required"
        detail = (f"raw retained; {required}; original reachable "
                  f"({len(candidates)} candidates)")
    else:
        detail = "; ".join(reasons)
    return {
        "passed": passed,
        "raw_exact": raw_ok,
        "review_ok": review_ok,
        "original_reachable": original_ok,
        "review": review is True,
        "review_required": expect_review,
        "candidates": len(candidates),
        "reasons": reasons,
        "detail": detail,
    }


def call_analyze(fn, copy):
    """Call analyze(copy); a missing/crashing API is a scored failure, not a crash."""
    if not callable(fn):
        return None, "analyze() is absent from the subject"
    try:
        out = fn(copy)
    except Exception as exc:  # a broken future API must not stop the report
        return None, f"analyze() raised {type(exc).__name__}: {exc}"
    if not isinstance(out, dict):
        return None, f"analyze() returned {type(out).__name__}, expected dict"
    return out, None


def score(corpus, subject):
    selections = corpus.json(SELECTIONS_NAME)
    if not isinstance(selections, dict):
        raise CorpusError(f"{SELECTIONS_NAME} is not a JSON object")
    fn = subject.get("analyze")
    items = []
    for key, item in selections.items():
        if not isinstance(item, dict):
            items.append(_malformed(key, "selection is not an object"))
            continue
        copy, original = item.get("copy"), item.get("original")
        if not isinstance(copy, str) or not isinstance(original, str):
            items.append(_malformed(key, "copy/original are not strings"))
            continue
        result, error = call_analyze(fn, copy)
        record = {"key": key, "rows": copy_rows(copy),
                  "cols": item.get("cols"), "source": item.get("source")}
        if error:
            record.update(score_selection(copy, original, None))
            record["reasons"] = [error] + record["reasons"]
            record["detail"] = error
        else:
            record.update(score_selection(copy, original, result))
        items.append(record)
    return items, summarize(items)


def _malformed(key, why):
    return {"key": key, "rows": 0, "cols": None, "source": None,
            "passed": False, "raw_exact": False, "review_ok": False,
            "original_reachable": False, "review": False,
            "review_required": True, "candidates": 0,
            "reasons": [why], "detail": why}


def summarize(items):
    def keys(predicate):
        return [item["key"] for item in items if predicate(item)]

    return {
        "total": len(items),
        "reachable": sum(1 for item in items if item["passed"]),
        "missing": keys(lambda item: not item["passed"]),
        "raw_changes": keys(lambda item: not item["raw_exact"]),
        "review_failures": keys(lambda item: not item["review_ok"]),
        "candidate_misses": keys(lambda item: not item["original_reachable"]),
        "review_not_required": sum(
            1 for item in items if not item["review_required"]),
    }


def report(corpus, subject):
    entries = corpus.verify_all()
    digest = hashlib.sha256(SUBJECT_PATH.read_bytes()).hexdigest()
    items, summary = score(corpus, subject)
    return {
        "summary": summary,
        "selections": items,
        "environment": {
            "subject": str(SUBJECT_PATH.relative_to(ROOT)),
            "subject_sha256": digest,
            "corpus": ZIP_PATH.name,
            "sha256sums_entries": entries,
            "fish": shutil.which("fish"),
        },
    }


def render_plain(data):
    summary = data["summary"]
    env = data["environment"]
    lines = [
        "brash paste selection reachability - live score",
        f"subject: {env['subject']} sha256 {env['subject_sha256'][:12]}",
        f"corpus: {env['corpus']} ({env['sha256sums_entries']} "
        "SHA256SUMS entries verified)",
        f"fish: {env['fish'] or 'not found (repair() will warn on every paste)'}",
        "",
        f"{'key':<18}{'rows':>5}{'cols':>6}  {'result':<7} detail",
    ]
    for item in data["selections"]:
        cols = item["cols"] if item["cols"] is not None else "?"
        result = "PASS" if item["passed"] else "FAIL"
        lines.append(f"{item['key']:<18}{item['rows']:>5}{cols:>6}  "
                     f"{result:<7} {item['detail']}")
    lines.append("")
    lines.append(f"reachable {summary['reachable']}/{summary['total']}")
    for label, field in (
        ("missing", "missing"),
        ("raw changes", "raw_changes"),
        ("review failures", "review_failures"),
        ("missing candidates", "candidate_misses"),
    ):
        names = summary[field]
        lines.append(f"{label}: " + (", ".join(names) if names else "none"))
    if summary["review_not_required"]:
        lines.append(f"review not required (clean single rows): "
                     f"{summary['review_not_required']}")
    return "\n".join(lines)


# ---------------------------------------------------------------- self-test

def self_test(corpus):
    """Verify corpus integrity and the scorer's own sensitivity. No subject score."""
    problems = []
    try:
        entries = corpus.verify_all()
    except CorpusError as exc:
        print(f"SELF-TEST FAIL: checksum verification: {exc}")
        return 1
    print(f"corpus checksums: {entries} pinned entries verified, 0 mismatches")

    try:
        selections = corpus.json(SELECTIONS_NAME)
    except CorpusError as exc:
        print(f"SELF-TEST FAIL: cannot read {SELECTIONS_NAME}: {exc}")
        return 1
    if len(selections) != EXPECTED_SELECTIONS:
        problems.append(f"{len(selections)} selections, expected "
                        f"{EXPECTED_SELECTIONS}")
    for key, item in selections.items():
        if not isinstance(item, dict):
            problems.append(f"{key}: selection is not an object")
            continue
        for field in ("copy", "original"):
            if not isinstance(item.get(field), str) or not item[field]:
                problems.append(f"{key}: {field} missing or empty")
        if not isinstance(item.get("cols"), int):
            problems.append(f"{key}: cols missing or not an integer")
    print(f"corpus selections: {len(selections)} entries, "
          f"copy/original/cols shape {'PASS' if not problems else 'FAIL'}")

    multi = "a b\n  c"
    single = "a b"
    probes = [
        ("compliant multi-row", multi, "a b c",
         {"raw": multi, "review": True, "candidates": ["a b c", "a b\nc"]},
         True),
        ("missing candidate", multi, "a b c",
         {"raw": multi, "review": True, "candidates": []}, False),
        ("review false", multi, "a b c",
         {"raw": multi, "review": False, "candidates": ["a b c"]}, False),
        ("raw mismatch", multi, "a b c",
         {"raw": multi.replace("  ", " "), "review": True,
          "candidates": ["a b c"]}, False),
        ("warned result needs review", single, "a b",
         {"raw": single, "warnings": ["truncated"], "review": False,
          "candidates": [single]}, False),
        ("clean single row", single, single,
         {"raw": single, "review": False, "candidates": [single]}, True),
        ("clean single row reviewed", single, single,
         {"raw": single, "review": True, "candidates": [single]}, True),
    ]
    for label, copy, original, result, want in probes:
        got = score_selection(copy, original, result)["passed"]
        mark = "PASS" if got is want else "FAIL"
        print(f"probe {label}: {mark}")
        if got is not want:
            problems.append(f"probe {label} returned {got}, expected {want}")

    first = score_selection(multi, "a b c",
                            {"raw": multi, "review": True,
                             "candidates": ["a b c"]})
    second = score_selection(multi, "a b c",
                             {"raw": multi, "review": True,
                              "candidates": ["a b c"]})
    print(f"probe repeatable score: {'PASS' if first == second else 'FAIL'}")
    if first != second:
        problems.append("scoring the same result twice disagreed")

    fake_fn = lambda copy: {"raw": copy, "review": True, "candidates": [copy]}
    items, summary = score(corpus, {"analyze": fake_fn})
    counts_ok = (summary["total"] == len(items)
                 and summary["reachable"]
                 == sum(1 for item in items if item["passed"])
                 and len(summary["missing"]) == summary["total"]
                 - summary["reachable"])
    print(f"probe summary counts: {'PASS' if counts_ok else 'FAIL'}")
    if not counts_ok:
        problems.append("summary counts disagree with the selection list")

    try:
        corpus.read("not-pinned.txt")
    except CorpusError:
        print("probe unpinned read refused: PASS")
    else:
        print("probe unpinned read refused: FAIL")
        problems.append("Corpus.read accepted an unpinned file")

    for problem in problems:
        print(f"SELF-TEST FAIL: {problem}")
    if problems:
        return 1
    print("self-test: corpus integrity and scorer sensitivity verified; "
          "no claim about the subject's score")
    return 0


# ----------------------------------------------------------------------- main

def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="paste-gauntlet-selections.py",
        description=("Live reachability score for the 35 recorded paste "
                     "selections against the current repair prototype."),
        epilog=("Exit codes: 0 report produced, gate passed, or self-test "
                "passed; 1 corpus/subject load error, gate failed, or "
                "self-test failed; 2 bad flags."),
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--plain", action="store_true",
                       help="human-readable table (default)")
    group.add_argument("--json", action="store_true",
                       help="one JSON object with summary and selections")
    parser.add_argument("--gate", action="store_true",
                        help="exit 1 unless all recorded originals are reachable")
    parser.add_argument("--self-test", action="store_true",
                        help=("verify corpus checksums and scorer sensitivity "
                              "(independent of the subject's score; needs no fish)"))
    args = parser.parse_args(argv)

    try:
        corpus = Corpus()
    except CorpusError as exc:
        print(f"error: cannot open the frozen evidence: {exc}", file=sys.stderr)
        return 1

    if args.self_test:
        return self_test(corpus)

    try:
        data = report(corpus, load_subject())
    except (CorpusError, OSError, SyntaxError, KeyError) as exc:
        print(f"error: cannot load evidence or subject: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(data))
    else:
        print(render_plain(data))

    if args.gate:
        summary = data["summary"]
        passed = (summary["total"] == EXPECTED_SELECTIONS
                  and summary["reachable"] == summary["total"])
        if passed:
            print(f"gate: PASSES ({summary['reachable']}/{summary['total']} "
                  "originals reachable)")
            return 0
        print(f"gate: FAILS ({summary['total'] - summary['reachable']} of "
              f"{summary['total']} originals unreachable)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
