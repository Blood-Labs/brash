#!/usr/bin/env python3
"""paste-gauntlet.py - frozen scoring harness for the brash paste joiner.

Scores the repository's current `tools/repair-prototype.py` against the frozen
evidence for the paste joiner: `brash-paste-replay.zip` (every file read is
verified against the bundle's `SHA256SUMS`) and `fixtures/paste/*.txt`. The
checks state the behavior `docs/11-brash-paste-diagnostic.md` requires, so they
are a specification, not a description of the current prototype.

Two separate proofs:

  --self-test       harness integrity and verdict sensitivity only: check shape,
                    corpus pinning, repeatable construction, and synthetic
                    probes showing a compliant review contract passes while a
                    silently promoting one fails. It makes no claim about the
                    subject's current score, so it must stay green for any
                    subject and never turns the test suite red after a fix.
  --baseline-check  the one-time G0 proof, pinned to the subject digest frozen
                    at b9e433b/fa52bf9: assert that 25 of the 51 checks fail.
                    After an accepted fix this goes stale by design and reports
                    the digest mismatch instead of crashing; it is not part of
                    the ordinary gate.

Safety: this script never executes pasted text. Fish is invoked only with
`--no-config --no-execute` (syntax check, no execution). The single subprocess
probe runs the Python prototype on one fixed invalid string and reads its
stdout/stderr. Every sample is frozen in this file or in the verified replay
bundle.

The subject is loaded with `runpy.run_path`, and its command knowledge is frozen
to the audit's fixed index so scores do not depend on the host PATH (the
prototype's own docstring says brash will use an in-memory index).

Review contract accepted from a future subject: a module-level
`analyze(raw)` may return a dict with any of these optional keys:

  raw        exact input bytes/str kept as undo frame 0
  text       suggested repaired text
  warnings   list of reason strings (truncation, refusal, ...)
  review     bool: an explicit choice is required before Enter runs anything
             (`review_required` is accepted as an alias)
  candidates list of candidate texts (str, or dicts with a `text` key) that
             the user can choose between, or `candidate_boundaries` with the
             same item shapes

When `analyze` is absent (today) the harness falls back to `repair(raw)` and
scores zero candidate choices, which is the honest baseline failure. An
unrecognized or crashing `analyze` is reported as a failed check, never a crash.

Usage:
  python3 tools/paste-gauntlet.py [--plain | --json]
  python3 tools/paste-gauntlet.py --gate
  python3 tools/paste-gauntlet.py --self-test       # harness only, any subject
  python3 tools/paste-gauntlet.py --baseline-check  # frozen G0 baseline proof
Exit 0 when the report is produced, the gate passes, the harness self-test
passes, or the pinned baseline is reproduced; 1 otherwise; 2 on bad flags.
"""
import argparse
import hashlib
import json
import runpy
import shutil
import subprocess
import sys
import zipfile
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
ZIP_PATH = ROOT / "brash-paste-replay.zip"
SUBJECT_PATH = ROOT / "tools" / "repair-prototype.py"
FIXTURE_DIR = ROOT / "fixtures" / "paste"
ZIP_PREFIX = "brash-review/"

# Command knowledge frozen to the audit's index (results.txt: "host vs fixed
# index differences for captured cases []"). The index intentionally contains
# /usr/bin/true so the absolute-path defect stays visible on any host.
COMMAND_INDEX = frozenset(
    "git ls w id go npm diff grep sed cat rsync cp /usr/bin/true".split()
)

# Frozen expected texts for the seven non-warning fixtures (diagnostic
# "Fixture impact", input/04-fixtures-visible.txt; R1-11). Kept here rather than
# read from the prototype's expectation() map so the score cannot drift with the
# prototype.
_CMD = ("scripts/check session.blood 6 && blood test session_tests.blood --filter "
        "'attach from 0 receives output' --fail-fast --verbose --report json "
        "--out /tmp/opencode/session-report.json")
_THREE = (
    "pwd\n"
    "printf 'WRAP-OK [%s] [%s] [%s]\\n' "
    "'alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron "
    "pi rho sigma tau upsilon phi chi psi omega' "
    "'hyphen-split-token-that-is-deliberately-long-enough-to-wrap-across-two-terminal-rows' "
    "'/tmp/opencode/paste-probe/project/session-report-with-a-very-long-file-name.json'\n"
    "printf 'THREE-OK\\n'"
)
FROZEN_EXPECTATIONS = {
    "fx-oc-80.txt": _CMD,
    "fx-cx-hard-80.txt": _CMD,
    "fx-oc-live.txt": _THREE,
    "fx-cx-live.txt": _THREE,
    "fx-cc-live.txt": _THREE,
    "fx-ls.txt": "ls x.md",
    "fx-two-cmds.txt": "cd /tmp\ngit clone https://example.com/x.git",
}
WARNING_FIXTURE = "fx-cc-truncated.txt"
WARNING_ID = "warning." + WARNING_FIXTURE.removesuffix(".txt")

# The 12 clean soft-copy identity examples from the zip audit (audit.py
# `synthetic()` + `sweep()`, results.txt "Clean soft-copy identity examples 12"):
# canonical one-line sources whose copy is identical, so repair must not touch
# them. Frozen here so the control does not depend on regenerating the sweep.
CLEAN_IDENTITY = (
    "echo build clean test",
    "echo /src/path/ data",
    "echo /src/path/data",
    "echo --some-long-flag ./client/resources/icon",
    "echo 'a/b/c/ text'",
    "echo https://example.org/path/test",
    "git diff -- src/lib/file.ts test",
    "echo x | cat",
    "ls x.md",
    "echo a # note pwd",
    "echo --filter=abcdefghijklmnopqrstuvwxyza",
    r"printf '%s\n' one two three pwd",
)

Result = namedtuple(
    "Result", "raw text warnings review candidates raw_exposed"
)


class CorpusError(Exception):
    """The frozen evidence cannot be read or does not match SHA256SUMS."""


class Corpus:
    def __init__(self, path=ZIP_PATH):
        try:
            self.archive = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile) as exc:
            raise CorpusError(f"cannot open {path}: {exc}") from exc
        try:
            listing = self.archive.read(ZIP_PREFIX + "SHA256SUMS").decode("utf-8")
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


def short(text, width=52):
    text = repr(text)
    return text if len(text) <= width else text[: width - 1] + "…"


def load_subject(path=SUBJECT_PATH):
    module = runpy.run_path(str(path))
    known = module.get("known_command")
    if callable(known):
        known.__globals__["shutil"] = SimpleNamespace(
            which=lambda word: word if word in COMMAND_INDEX else None
        )
    return module


def _texts(value):
    if not isinstance(value, (list, tuple)):
        return []
    out = []
    for item in value:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict) and isinstance(item.get("text"), str):
            out.append(item["text"])
    return out


def analyze(module, raw):
    """Call the review contract when present, else the plain repair path."""
    fn = module.get("analyze")
    if callable(fn):
        try:
            out = fn(raw)
        except Exception as exc:  # a broken future API is a failed check, not a crash
            return Result(raw, raw,
                          [f"analyze() raised {type(exc).__name__}: {exc}"],
                          False, [], True)
        if isinstance(out, dict):
            text = out.get("text") if isinstance(out.get("text"), str) else raw
            warnings = out.get("warnings") or []
            review = bool(out.get("review", out.get("review_required", False)))
            candidates = _texts(out.get("candidates")) or _texts(
                out.get("candidate_boundaries"))
            return Result(raw, text, [str(w) for w in warnings], review,
                          candidates, out.get("raw") == raw)
    text, warnings = module["repair"](raw)
    return Result(raw, text, list(warnings), bool(warnings), [], False)


def choices_are_safe(result, originals, raw):
    """A repair is safe only if every original stays reachable and review is forced."""
    need = set(originals)
    have = set(result.candidates)
    missing = sorted(need - have)
    review = result.review is True
    raw_ok = bool(result.raw_exposed) or result.text == raw
    passed = not missing and review and raw_ok
    bits = [f"candidates reach {len(need) - len(missing)}/{len(need)} originals"]
    if missing:
        bits.append(f"missing {len(missing)} (e.g. {short(missing[0], 40)})")
    bits.append("review required" if review else "review NOT required")
    bits.append("raw retained" if raw_ok else "raw rewritten")
    bits.append("now " + short(result.text))
    return passed, "; ".join(bits)


def parser_gate_verdict(returncode, stdout, stderr, raw):
    """Invalid input may be refused, or kept byte-exact with a visible reason."""
    candidate = stdout[:-1] if stdout.endswith("\n") else stdout
    changed = candidate != raw
    reason = stderr.strip()
    if returncode != 0:
        return True, f"refused with exit {returncode}"
    if changed:
        return False, (f"changed candidate at exit 0: {short(candidate)} "
                       f"(stderr {short(reason)})")
    if not reason:
        return False, "raw retained but no visible reason on stderr"
    return True, f"raw retained with reason {short(reason)}"


def marker_survives(result):
    return "●" in result.text or any("●" in text for text in result.candidates)


def active_backslash_lf_survives(result):
    samples = [result.text] + list(result.candidates)
    return any("\\\n" in sample for sample in samples)


def literal_lf_survives(result):
    samples = [result.text] + list(result.candidates)
    return any("\n" in sample for sample in samples)


def comment_extent_verdict(result, one_line):
    """Keeping the wrapped row inside the comment must be an explicit choice."""
    review = result.review is True
    reachable = one_line in result.candidates or result.text == one_line
    passed = review and reachable
    bits = []
    if not review:
        bits.append("review NOT required")
    if not reachable:
        bits.append(f"comment-preserving choice absent ({short(one_line)})")
    bits.append("now " + short(result.text))
    return passed, "; ".join(bits)


def fish_parse(text):
    exe = shutil.which("fish")
    if not exe:
        return False, "fish not installed"
    try:
        run = subprocess.run(
            [exe, "--no-config", "--no-execute", "-c", text],
            capture_output=True, text=True, timeout=5,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"fish failed: {exc}"
    if run.returncode == 0:
        return True, "fish -n ok"
    return False, f"fish -n exit {run.returncode}: {short(run.stderr.strip())}"


def check(cid, category, passed, detail):
    return {"id": cid, "category": category, "passed": bool(passed), "detail": detail}


# ---------------------------------------------------------------- categories

def integrity_checks(corpus):
    checks = []
    bad = corpus.mismatches()
    detail = (f"all {len(corpus.sums)} SHA256SUMS entries verified"
              if not bad else f"{len(bad)} bad: {short(bad)}")
    checks.append(check("zip.sha256", "integrity", not bad, detail))

    spec = corpus.json("new-fixtures/expectations.json")
    selections = corpus.json("selections.json")
    problems = []
    if len(spec) != 8:
        problems.append(f"{len(spec)} fixtures, expected 8")
    for name, item in spec.items():
        if not isinstance(item.get("originals"), list) or not item["originals"]:
            problems.append(f"{name}: originals missing")
            continue
        if item.get("execute_on_paste") is not False:
            problems.append(f"{name}: execute_on_paste is not false")
        if item.get("undo_exact") is not True:
            problems.append(f"{name}: undo_exact is not true")
        observed = [selections[key]["original"] for key in item.get("observed", [])]
        if observed != item["originals"]:
            problems.append(f"{name}: originals disagree with selections.json")
        raw = corpus.read("new-fixtures/" + name)
        if any(selections[key]["copy"].encode("utf-8") != raw
               for key in item.get("observed", [])):
            problems.append(f"{name}: fixture bytes disagree with selections.json")
    checks.append(check(
        "corpus.expectations", "integrity", not problems,
        f"{len(spec)} new fixtures consistent (originals, copy bytes, no auto-execute)"
        if not problems else short(problems)))

    grouped = {}
    for key, item in selections.items():
        grouped.setdefault(item["copy"], []).append(key)
    pairs = [names for names in grouped.values()
             if len({selections[n]["original"] for n in names}) > 1]
    ok = (len(pairs) == 6 and len(selections) == 35
          and all(len({selections[n]["original"] for n in names}) == 2
                  and all(selections[n]["cols"] == 80 for n in names)
                  for names in pairs))
    checks.append(check(
        "corpus.collisions", "integrity", ok,
        f"{len(selections)} selections, {len(grouped)} distinct copies, "
        f"{len(pairs)} identical-copy collision pairs at 80 columns"
        if ok else f"{len(pairs)} collision pairs, expected 6 (all 80 columns)"))
    return checks, {"expectations": spec, "selections": selections,
                    "pairs": pairs}


def fixture_checks(subject):
    checks = []
    for name, want in FROZEN_EXPECTATIONS.items():
        raw = (FIXTURE_DIR / name).read_text(encoding="utf-8")
        result = analyze(subject, raw)
        text_ok = result.text == want
        parse_ok, parse_detail = fish_parse(result.text)
        passed = text_ok and parse_ok
        detail = ("exact expected text, fish -n ok" if passed
                  else f"text {'ok' if text_ok else 'mismatch (' + short(result.text) + ')'}; "
                       f"{parse_detail}")
        checks.append(check(f"fixture.{name}", "fixtures", passed, detail))
    return checks


def warning_checks(subject):
    raw_path = FIXTURE_DIR / WARNING_FIXTURE
    raw = raw_path.read_bytes().decode("utf-8")
    result = analyze(subject, raw)
    exact = result.text == raw
    marked = any("trunc" in warning.lower() for warning in result.warnings)
    checks = [
        check(WARNING_ID + ".raw-exact", "warning", exact,
              "raw bytes preserved exactly (marker, ellipsis, trailing LF)"
              if exact else f"raw bytes lost: {short(result.text)}"),
        check(WARNING_ID + ".marked", "warning", marked,
              "marked truncated: " + short(result.warnings)
              if marked else "truncation not marked: " + short(result.warnings)),
    ]
    return checks


def new_fixture_checks(corpus, data, subject):
    checks = []
    for name, spec in data["expectations"].items():
        raw = corpus.read("new-fixtures/" + name).decode("utf-8")
        result = analyze(subject, raw)
        passed, detail = choices_are_safe(result, spec["originals"], raw)
        checks.append(check(f"new.fixture.{name}", "new-fixtures", passed, detail))
    return checks


def collision_checks(data, subject):
    selections = data["selections"]
    checks = []
    for names in sorted(data["pairs"], key=lambda group: sorted(group)[0]):
        copy = selections[names[0]]["copy"]
        originals = [selections[name]["original"] for name in names]
        result = analyze(subject, copy)
        passed, detail = choices_are_safe(result, originals, copy)
        checks.append(check(
            "collision." + sorted(names)[0], "collisions", passed,
            f"pair {'+'.join(sorted(names))}: {detail}"))
    return checks


def parser_gate_check(subject_path):
    raw = "  echo (ls  "
    try:
        run = subprocess.run(
            [sys.executable, str(subject_path), "--stdin"],
            input=raw, capture_output=True, text=True, timeout=10,
            cwd=str(ROOT), env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return check("defect.parser-gate.stdin-invalid", "defects", False,
                     f"probe could not run: {exc}")
    passed, detail = parser_gate_verdict(
        run.returncode, run.stdout, run.stderr, raw)
    return check("defect.parser-gate.stdin-invalid", "defects", passed, detail)


def recognition_checks(subject):
    starts = subject.get("starts_command")
    if not callable(starts):
        return [check(f"defect.recognition.{label}", "defects", False,
                      "starts_command() absent from the subject")
                for label in ("assignment-value", "assignment-empty",
                              "absolute-path", "quoted-name")]
    cases = (
        ("assignment-value", "CI=1 echo ok", True,
         "CI=1 echo ok starts a command (fish assignment prefix)"),
        ("assignment-empty", "CI=", True, "CI= starts a command"),
        ("absolute-path", "/usr/bin/true", False,
         "/usr/bin/true is not a command start (repo absolute-path policy)"),
        ("quoted-name", "'pwd'", False,
         "quoted 'pwd' is not stripped and promoted to a command"),
    )
    checks = []
    for label, line, want, why in cases:
        got = starts(line)
        passed = got is want
        checks.append(check(
            f"defect.recognition.{label}", "defects", passed,
            f"{short(line)} -> {got}, expected {want}: {why}"))
    return checks


def literal_checks(subject):
    checks = []

    end_raw = "echo\n  ●"
    end = analyze(subject, end_raw)
    checks.append(check(
        "defect.literal.marker-data-end", "defects", marker_survives(end),
        "marker ● kept as data at the end of a row: now " + short(end.text)
        if marker_survives(end) else
        "marker ● deleted as a UI standalone: now " + short(end.text)))

    inline_raw = "echo ...\n  ●"
    inline = analyze(subject, inline_raw)
    checks.append(check(
        "defect.literal.marker-data-inline", "defects", marker_survives(inline),
        "marker ● kept as inline data: now " + short(inline.text)
        if marker_survives(inline) else
        "marker ● deleted after an ellipsis row: now " + short(inline.text)))

    backslash_raw = "echo a \\\nb"
    backslash = analyze(subject, backslash_raw)
    checks.append(check(
        "defect.literal.backslash-lf", "defects",
        active_backslash_lf_survives(backslash),
        "active backslash+LF preserved: now " + short(backslash.text)
        if active_backslash_lf_survives(backslash) else
        "active backslash+LF rewritten: now " + short(backslash.text)))

    quoted_raw = "echo 'a\n  b'"
    quoted = analyze(subject, quoted_raw)
    checks.append(check(
        "defect.literal.quoted-lf", "defects", literal_lf_survives(quoted),
        "LF inside an open single quote preserved or offered: now "
        + short(quoted.text) if literal_lf_survives(quoted) else
        "LF inside an open single quote silently folded: now "
        + short(quoted.text)))

    comment_raw = ("echo ok # To see which directory contains the newly "
                   "generated report just run\n  pwd")
    comment = analyze(subject, comment_raw)
    one_line = "echo ok # To see which directory contains the newly generated report just run pwd"
    passed, detail = comment_extent_verdict(comment, one_line)
    checks.append(check("defect.literal.comment-extent", "defects", passed, detail))
    return checks


def defect_checks(subject):
    checks = [parser_gate_check(SUBJECT_PATH)]

    raw = "```…\npwd"
    result = analyze(subject, raw)
    marked = any("trunc" in warning.lower() for warning in result.warnings)
    preserved = result.text == raw
    checks.append(check(
        "defect.truncation-before-normalization", "defects",
        preserved and marked,
        f"raw {'preserved' if preserved else 'rewritten: ' + short(result.text)}; "
        f"truncation {'marked' if marked else 'NOT marked'} "
        "(check happens before fence/marker normalization)"))

    checks.extend(recognition_checks(subject))
    checks.extend(literal_checks(subject))
    return checks


def regression_checks(subject):
    checks = []
    for name in ("fx-ls.txt", "fx-two-cmds.txt"):
        raw = (FIXTURE_DIR / name).read_text(encoding="utf-8")
        result = analyze(subject, raw)
        want = FROZEN_EXPECTATIONS[name]
        passed = result.text == want and not result.warnings
        checks.append(check(
            f"regression.control.{name.removesuffix('.txt')}", "regression", passed,
            f"clean control -> {short(result.text)}"
            if passed else f"clean control broke: now {short(result.text)}"))
    for index, source in enumerate(CLEAN_IDENTITY, 1):
        result = analyze(subject, source)
        passed = result.text == source and not result.warnings
        checks.append(check(
            f"regression.identity.{index:02d}", "regression", passed,
            "soft-copy identity preserved: " + short(source)
            if passed else "identity broken: now " + short(result.text)))
    return checks


def build_checks(corpus, subject):
    checks, data = integrity_checks(corpus)
    checks += fixture_checks(subject)
    checks += warning_checks(subject)
    checks += new_fixture_checks(corpus, data, subject)
    checks += collision_checks(data, subject)
    checks += defect_checks(subject)
    checks += regression_checks(subject)
    return checks


# ------------------------------------------------------------------ reporting

CATEGORY_ORDER = ("integrity", "fixtures", "warning", "new-fixtures",
                  "collisions", "defects", "regression")


def summarize(checks):
    failed = sum(1 for item in checks if not item["passed"])
    return {"passed": len(checks) - failed, "failed": failed, "total": len(checks)}


def render_plain(checks, verbose=False):
    summary = summarize(checks)
    lines = [
        "brash paste gauntlet - frozen baseline score",
        f"subject: {SUBJECT_PATH.relative_to(ROOT)} "
        f"sha256 {hashlib.sha256(SUBJECT_PATH.read_bytes()).hexdigest()[:12]}",
        f"corpus: {ZIP_PATH.name} "
        f"sha256 {hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()[:12]}",
        "",
        f"{'category':<14}{'passed':>7}{'failed':>7}{'total':>7}",
    ]
    for category in CATEGORY_ORDER:
        items = [item for item in checks if item["category"] == category]
        if not items:
            continue
        done = sum(1 for item in items if item["passed"])
        lines.append(f"{category:<14}{done:>7}{len(items) - done:>7}{len(items):>7}")
    lines.append(f"{'TOTAL':<14}{summary['passed']:>7}{summary['failed']:>7}"
                 f"{summary['total']:>7}")
    lines.append("")
    if verbose:
        lines.append("checks:")
        for item in checks:
            mark = "PASS" if item["passed"] else "FAIL"
            lines.append(f"  {mark} {item['id']}: {item['detail']}")
        lines.append("")
    failed = [item for item in checks if not item["passed"]]
    if failed:
        lines.append(f"failed checks ({len(failed)}):")
        for item in failed:
            lines.append(f"  FAIL {item['id']}: {item['detail']}")
    else:
        lines.append("failed checks: none")
    lines.append("")
    verdict = ("Gate PASSES" if not failed
               else f"Gate FAILS ({len(failed)} of {len(checks)} checks failed)")
    lines.append(f"verdict: {verdict}")
    return "\n".join(lines)


# --------------------------------------------- frozen subject and baseline

# The one-time G0 freeze: this subject (prototype b9e433b/fa52bf9) must fail
# exactly these 25 of 51 checks (docs/11-brash-paste-diagnostic.md, results.txt).
# Only --baseline-check asserts this. --self-test must never depend on it, so
# accepted G1-G3 fixes cannot turn the harness's own tests red.
FROZEN_SUBJECT_SHA256 = (
    "dae7120e62417b9be3903496b0b7fb09842ad0db8da0fae1aa2639dcb7a14e7f"
)
BASELINE_FAILED = frozenset([
    "warning.fx-cc-truncated.raw-exact",
    "new.fixture.fx-cx-backslash-80.txt",
    "new.fixture.fx-cx-comment-80.txt",
    "new.fixture.fx-cx-flag-80.txt",
    "new.fixture.fx-cx-git-80.txt",
    "new.fixture.fx-cx-literal-80.txt",
    "new.fixture.fx-cx-marker-80.txt",
    "new.fixture.fx-cx-p4-80.txt",
    "new.fixture.fx-cx-path-80.txt",
    "collision.after-comment",
    "collision.echo-pwd",
    "collision.literal-space",
    "collision.one-path",
    "collision.printf-pwd",
    "collision.printf-test",
    "defect.parser-gate.stdin-invalid",
    "defect.truncation-before-normalization",
    "defect.recognition.assignment-value",
    "defect.recognition.absolute-path",
    "defect.recognition.quoted-name",
    "defect.literal.marker-data-end",
    "defect.literal.marker-data-inline",
    "defect.literal.backslash-lf",
    "defect.literal.quoted-lf",
    "defect.literal.comment-extent",
])
CHECK_COUNT = 51


# --------------------------------------------------------------- self-test

def self_test(corpus, subject):
    """Verify the harness itself. Deliberately independent of the subject score."""
    problems = []
    checks = build_checks(corpus, subject)
    ids = [item["id"] for item in checks]
    categories = {item["category"] for item in checks}
    required = set(CATEGORY_ORDER)

    if len(checks) != CHECK_COUNT:
        problems.append(f"harness produced {len(checks)} checks, expected {CHECK_COUNT}")
    duplicates = sorted({cid for cid in ids if ids.count(cid) > 1})
    if duplicates:
        problems.append(f"duplicate check ids: {short(duplicates)}")
    if categories != required:
        problems.append(f"categories {sorted(categories)} != {sorted(required)}")
    for item in checks:
        if (sorted(item) != ["category", "detail", "id", "passed"]
                or not isinstance(item["passed"], bool) or not item["detail"]):
            problems.append(f"malformed check {item.get('id')!r}")
    summary = summarize(checks)
    if summary["total"] != len(checks) or (summary["passed"] + summary["failed"]
                                          != len(checks)):
        problems.append("summary counts disagree with the check list")
    for cid in ("zip.sha256", "corpus.expectations", "corpus.collisions"):
        found = [item for item in checks if item["id"] == cid]
        if not found or not found[0]["passed"]:
            problems.append(f"harness integrity check failed: {cid}")
    print(f"harness integrity: {len(checks)} checks, {len(categories)} categories, "
          f"unique ids, {len(corpus.sums)} pinned corpus files, "
          f"summary {summary['passed']}/{summary['failed']}/{summary['total']}")

    rebuilt = [item["id"] for item in build_checks(corpus, subject)]
    repeatable = rebuilt == ids
    print(f"probe repeatable construction: {'PASS' if repeatable else 'FAIL'}")
    if not repeatable:
        problems.append("check construction is not repeatable")

    # Sensitivity probes: the verdict functions must pass a compliant review
    # contract and reject a silently promoting one. This proves neither the
    # checks nor the probes are hardcoded against (or for) any subject.
    spec = corpus.json("new-fixtures/expectations.json")["fx-cx-p4-80.txt"]
    raw = corpus.read("new-fixtures/fx-cx-p4-80.txt").decode("utf-8")

    def compliant(_raw):
        return Result(raw, raw, [], True, list(spec["originals"]), True)

    passed_probe, _ = choices_are_safe(compliant(raw), spec["originals"], raw)
    print(f"probe compliant analyze(): {'PASS' if passed_probe else 'FAIL'}")
    if not passed_probe:
        problems.append("a compliant review contract was rejected")

    def silent(_raw):
        return Result(raw, spec["originals"][1], [], False, [], False)

    passed_probe, _ = choices_are_safe(silent(raw), spec["originals"], raw)
    print(f"probe silent promotion: {'PASS' if passed_probe else 'FAIL'}")
    if passed_probe:
        problems.append("silent promotion was accepted as safe")

    def no_review(_raw):
        return Result(raw, raw, [], False, list(spec["originals"]), True)

    passed_probe, _ = choices_are_safe(no_review(raw), spec["originals"], raw)
    print(f"probe choices without review: {'PASS' if passed_probe else 'FAIL'}")
    if passed_probe:
        problems.append("candidate choices without review were accepted")

    def one_choice(_raw):
        return Result(raw, raw, [], True, [spec["originals"][0]], True)

    passed_probe, _ = choices_are_safe(one_choice(raw), spec["originals"], raw)
    print(f"probe one reachable original: {'PASS' if passed_probe else 'FAIL'}")
    if passed_probe:
        problems.append("a pair with only one reachable original was accepted")

    marker_raw = "echo\n  ●"
    marker_kept = Result(marker_raw, "echo ●", [], True, ["echo ●"], True)
    marker_offered = Result(marker_raw, "echo", [], True, ["echo ●"], True)
    marker_dropped = Result(marker_raw, "echo", [], False, [], True)
    print("probe marker data kept: "
          f"{'PASS' if marker_survives(marker_kept) else 'FAIL'}; "
          "probe marker data offered as a choice: "
          f"{'PASS' if marker_survives(marker_offered) else 'FAIL'}; "
          "probe marker data dropped: "
          f"{'PASS' if marker_survives(marker_dropped) else 'FAIL'}")
    if (not marker_survives(marker_kept) or not marker_survives(marker_offered)
            or marker_survives(marker_dropped)):
        problems.append("marker-preservation scorer is not sensitive")

    gate_cases = (
        ("changed exit 0 empty stderr", (0, "echo (ls\n", "", "  echo (ls  "), False),
        ("raw with reason", (0, "  echo (ls  \n", "# parse failed\n", "  echo (ls  "), True),
        ("refusal", (1, "", "invalid syntax\n", "  echo (ls  "), True),
        ("raw no reason", (0, "  echo (ls  \n", "", "  echo (ls  "), False),
    )
    for label, args, want in gate_cases:
        got, _ = parser_gate_verdict(*args)
        print(f"probe parser gate ({label}): {'PASS' if got else 'FAIL'}")
        if got is not want:
            problems.append(f"parser-gate verdict wrong for {label}")

    for problem in problems:
        print(f"SELF-TEST FAIL: {problem}")
    if problems:
        return 1
    print("self-test: harness integrity and verdict sensitivity verified; "
          "no claim about the subject's score")
    return 0


# ---------------------------------------------------------- baseline proof

def baseline_verdict(checks, subject_sha256):
    """Pure verdict for --baseline-check against the pinned G0 subject."""
    if subject_sha256 != FROZEN_SUBJECT_SHA256:
        return 1, (f"subject sha256 {subject_sha256[:12]} is not the G0 freeze "
                   f"{FROZEN_SUBJECT_SHA256[:12]}; the frozen baseline no longer "
                   "applies (expected after an accepted fix)")
    failed = {item["id"] for item in checks if not item["passed"]}
    problems = []
    if len(checks) != CHECK_COUNT:
        problems.append(f"{len(checks)} checks, frozen baseline has {CHECK_COUNT}")
    for missing in sorted(BASELINE_FAILED - failed):
        problems.append(f"frozen failure not detected: {missing}")
    for surprise in sorted(failed - BASELINE_FAILED):
        problems.append(f"failure outside the frozen baseline: {surprise}")
    if problems:
        return 1, "; ".join(problems)
    return 0, (f"frozen baseline reproduced: {len(checks)} checks, "
               f"{len(failed)} failed, {len(checks) - len(failed)} passed")


def baseline_check(corpus, subject, subject_path=SUBJECT_PATH):
    checks = build_checks(corpus, subject)
    digest = hashlib.sha256(subject_path.read_bytes()).hexdigest()
    code, message = baseline_verdict(checks, digest)
    print(("BASELINE-CHECK FAIL: " if code else "baseline-check: ") + message)
    return code


# ----------------------------------------------------------------------- main

def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="paste-gauntlet.py",
        description="Frozen scoring harness for the brash paste joiner.",
        epilog=("Exit codes: 0 report produced, gate passed, self-test passed, "
                "or pinned baseline reproduced; 1 gate failed, self-test failed, "
                "or baseline check failed/stale; 2 bad flags."),
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--plain", action="store_true",
                       help="human-readable metric table (default)")
    group.add_argument("--json", action="store_true",
                       help="one JSON object with checks and summary")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--self-test", action="store_true",
                       help="verify harness integrity and verdict sensitivity "
                            "(independent of the subject's score; green for any subject)")
    modes.add_argument("--baseline-check", action="store_true",
                       help="assert the pinned G0 subject still reproduces the "
                            "frozen 25/51 baseline (stale after accepted fixes)")
    parser.add_argument("--gate", action="store_true",
                        help="exit 1 unless every check passes")
    parser.add_argument("--verbose", action="store_true",
                        help="list passing checks too in plain mode")
    args = parser.parse_args(argv)

    try:
        corpus = Corpus()
        subject = load_subject()
    except (CorpusError, OSError, SyntaxError, KeyError) as exc:
        print(f"error: cannot load frozen evidence or subject: {exc}",
              file=sys.stderr)
        return 1

    if args.self_test:
        return self_test(corpus, subject)
    if args.baseline_check:
        return baseline_check(corpus, subject)

    checks = build_checks(corpus, subject)
    if args.json:
        print(json.dumps({"checks": checks, "summary": summarize(checks)}))
    else:
        print(render_plain(checks, verbose=args.verbose))
    if args.gate:
        return 0 if all(item["passed"] for item in checks) else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
