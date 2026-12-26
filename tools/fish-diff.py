#!/usr/bin/env python3
"""fish-diff.py - differential conformance runner for brash; fish is the judge.

Every snippet in `fixtures/conformance/<group>.txt` runs twice in one fresh
temporary directory with an empty HOME: once through the oracle (`fish
--no-config -c`) and once through the subject (`--subject fish` for the harness
self-proof, `--subject brash` for brash). Snippets are separated by a line
containing only `%%`.

A match means:

  * stdout is byte-for-byte identical,
  * the exit code is identical,
  * stderr is both empty or both non-empty (message wording is free to differ).

Usage:
  python3 tools/fish-diff.py [--group G]... [--subject fish|brash]
                            [--brash PATH] [--list] [--verbose] [--self-test]

  --group G       run one group (repeatable); default is every group
  --subject S     `fish` compares fish with fish; `brash` compares with brash
  --brash PATH    brash binary for `--subject brash` (default: ./brash)
  --list          print group names and snippet counts, then exit
  --verbose       also print every passing snippet's first line
  --self-test     harness unit tests; no fixture files are touched

Exit codes: 0 all snippets match, 1 a difference or missing subject, 2 bad
arguments. The final line is `<group>: P/T match` for one group, or
`all: P/T match` when several groups ran.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_DIR = ROOT / "fixtures" / "conformance"
GROUPS = ("flow", "pipe", "core", "text", "helpers")
SEPARATOR = "%%"
TIMEOUT_S = 15.0
TMP_ROOT = Path("/tmp/opencode")
MAX_REPORT_CHARS = 300


@dataclass
class Observation:
    """One shell run: exit code, captured streams, and runner-level notes."""

    code: int | None
    stdout: bytes
    stderr: bytes
    timed_out: bool = False
    error: str = ""


@dataclass
class Case:
    """One fixture snippet plus both observations."""

    group: str
    index: int
    snippet: str
    oracle: Observation
    subject: Observation
    failures: list[str] = field(default_factory=list)


def split_snippets(text: str) -> list[str]:
    """Split a group file on `%%` lines, trimming blank lines at the edges."""
    chunks: list[list[str]] = [[]]
    for line in text.splitlines():
        if line.strip() == SEPARATOR:
            chunks.append([])
        else:
            chunks[-1].append(line)
    snippets: list[str] = []
    for chunk in chunks:
        while chunk and not chunk[0].strip():
            chunk.pop(0)
        while chunk and not chunk[-1].strip():
            chunk.pop()
        if chunk:
            snippets.append("\n".join(chunk))
    return snippets


def group_names() -> list[str]:
    return [g for g in GROUPS if (FIXTURE_DIR / f"{g}.txt").is_file()]


def load_group(group: str) -> list[str]:
    path = FIXTURE_DIR / f"{group}.txt"
    if not path.is_file():
        raise FileNotFoundError(f"{group}: missing fixture file {path}")
    return split_snippets(path.read_text(encoding="utf-8"))


def snippet_env(home: Path) -> dict[str, str]:
    """An isolated environment: empty HOME and XDG dirs, stable locale."""
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("XDG_") and k not in ("FISH_HISTORY",)
    }
    env.update(
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / "config"),
        XDG_DATA_HOME=str(home / "data"),
        XDG_CACHE_HOME=str(home / "cache"),
        XDG_STATE_HOME=str(home / "state"),
        TERM="dumb",
        NO_COLOR="1",
        LC_ALL="C.UTF-8",
        LANG="C.UTF-8",
    )
    return env


def execute(argv: list[str], snippet: str, work: Path, env: dict[str, str]) -> Observation:
    try:
        proc = subprocess.run(
            argv + ["-c", snippet],
            cwd=str(work),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=TIMEOUT_S,
        )
        return Observation(proc.returncode, proc.stdout, proc.stderr)
    except subprocess.TimeoutExpired:
        return Observation(None, b"", b"", timed_out=True, error=f"timeout after {TIMEOUT_S:g}s")
    except FileNotFoundError:
        return Observation(None, b"", b"", error=f"missing executable: {argv[0]}")
    except OSError as exc:
        return Observation(None, b"", b"", error=f"cannot run {argv[0]}: {exc}")


def one_line(text: str, limit: int = 120) -> str:
    first = text.splitlines()[0] if text else ""
    return first if len(first) <= limit else first[: limit - 3] + "..."


def clip(data: bytes, limit: int = MAX_REPORT_CHARS) -> str:
    text = data.decode("utf-8", "replace")
    return text if len(text) <= limit else text[:limit] + "..."


def compare(group: str, index: int, snippet: str, oracle: Observation, subject: Observation) -> Case:
    case = Case(group, index, snippet, oracle, subject)
    if oracle.error:
        case.failures.append(f"oracle failed: {oracle.error}")
    if subject.error:
        case.failures.append(f"subject failed: {subject.error}")
    if not case.failures:
        if oracle.code != subject.code:
            case.failures.append(f"exit: oracle {oracle.code}, subject {subject.code}")
        if oracle.stdout != subject.stdout:
            case.failures.append(
                "stdout differs\n"
                f"    oracle : {clip(oracle.stdout)!r}\n"
                f"    subject: {clip(subject.stdout)!r}"
            )
        if bool(oracle.stderr) != bool(subject.stderr):
            case.failures.append(
                "stderr emptiness differs\n"
                f"    oracle : {clip(oracle.stderr)!r}\n"
                f"    subject: {clip(subject.stderr)!r}"
            )
    return case


def run_snippet(group: str, index: int, snippet: str, argv: list[str]) -> Case:
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"fishdiff-{group}-{index}-", dir=str(TMP_ROOT)) as tmp:
        root = Path(tmp)
        home = root / "home"
        work = root / "work"
        home.mkdir()
        work.mkdir()
        env = snippet_env(home)
        oracle = execute(["fish", "--no-config"], snippet, work, env)
        subject = execute(argv, snippet, work, env)
    return compare(group, index, snippet, oracle, subject)


def resolve_brash(path_text: str) -> Path:
    path = Path(path_text)
    return path if path.is_absolute() else (ROOT / path).resolve()


def subject_argv(subject: str, brash: Path) -> list[str]:
    if subject == "fish":
        return ["fish", "--no-config"]
    return [str(brash)]


def report(case: Case) -> None:
    print(f"FAIL {case.group}[{case.index}]: {one_line(case.snippet)}")
    for failure in case.failures:
        print(f"  {failure}")


def run(groups: list[str], subject: str, brash: Path, verbose: bool) -> int:
    argv = subject_argv(subject, brash)
    if subject == "brash" and not os.access(brash, os.X_OK):
        print(
            f"subject missing: {brash} (build it with: blood build brash.main -o ./brash)",
            file=sys.stderr,
        )
        return 1
    totals = 0
    matched = 0
    failures = 0
    for group in groups:
        snippets = load_group(group)
        with ThreadPoolExecutor(max_workers=min(8, max(1, len(snippets)))) as pool:
            cases = list(
                pool.map(lambda item: run_snippet(group, item[0], item[1], argv), enumerate(snippets))
            )
        passed = 0
        for case in cases:
            totals += 1
            if case.failures:
                failures += 1
                report(case)
            else:
                passed += 1
                matched += 1
                if verbose:
                    print(f"ok   {case.group}[{case.index}]: {one_line(case.snippet)}")
        print(f"{group}: {passed}/{len(snippets)} match")
    if failures:
        return 1
    if len(groups) == 1:
        return 0
    print(f"all: {matched}/{totals} match")
    return 0 if matched == totals else 1


def self_test() -> int:
    checks: list[tuple[str, bool]] = []

    text = "echo first\n\n%%\necho second \n\n%%\n\n%%   \necho third\n"
    got = split_snippets(text)
    checks.append(("split trims edge blank lines", got == ["echo first", "echo second ", "echo third"]))
    checks.append(("split keeps trailing space", got[1].endswith(" ")))

    same = compare(
        "self", 0, "echo x", Observation(0, b"x\n", b""), Observation(0, b"x\n", b"")
    )
    checks.append(("identical runs match", not same.failures))
    code = compare(
        "self", 1, "false", Observation(0, b"", b""), Observation(1, b"", b"")
    )
    checks.append(("exit-code drift fails", bool(code.failures)))
    out = compare(
        "self", 2, "echo x", Observation(0, b"x\n", b""), Observation(0, b"y\n", b"")
    )
    checks.append(("stdout drift fails", bool(out.failures)))
    err = compare(
        "self", 3, "cmd", Observation(1, b"", b"boom"), Observation(1, b"", b"")
    )
    checks.append(("stderr emptiness fails", bool(err.failures)))
    quiet = compare(
        "self", 4, "cmd", Observation(1, b"", b"one"), Observation(1, b"", b"two")
    )
    checks.append(("stderr wording is free", not quiet.failures))

    observed = run_snippet("self", 0, "echo self-test", ["fish", "--no-config"])
    checks.append(("fish matches fish", not observed.failures))

    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"{'ok  ' if ok else 'FAIL'} {name}")
    print(f"self-test: {'ok' if not failed else 'failed'} ({len(checks) - len(failed)}/{len(checks)})")
    return 0 if not failed else 1


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run brash conformance snippets against fish (the oracle).",
        epilog="Exit 0 all match, 1 a difference, 2 bad arguments.",
    )
    parser.add_argument("--group", action="append", choices=list(GROUPS), help="run one group (repeatable)")
    parser.add_argument("--subject", choices=("fish", "brash"), default="brash", help="shell under test")
    parser.add_argument("--brash", default="./brash", help="brash binary for --subject brash")
    parser.add_argument("--list", action="store_true", help="list groups and snippet counts")
    parser.add_argument("--verbose", action="store_true", help="print passing snippets too")
    parser.add_argument("--self-test", action="store_true", help="run harness unit tests only")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    if args.self_test:
        return self_test()
    available = group_names()
    if args.list:
        for group in GROUPS:
            path = FIXTURE_DIR / f"{group}.txt"
            count = len(split_snippets(path.read_text(encoding="utf-8"))) if path.is_file() else 0
            print(f"{group}: {count} snippets")
        return 0
    groups = args.group or available
    missing = [g for g in groups if g not in available]
    if missing:
        print(f"missing fixture groups: {', '.join(missing)}", file=sys.stderr)
        return 1
    return run(groups, args.subject, resolve_brash(args.brash), args.verbose)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
