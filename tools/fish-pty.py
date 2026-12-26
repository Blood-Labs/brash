#!/usr/bin/env python3
"""fish-pty.py - screen differential for interactive shells at 80x24.

Each case in `fixtures/pty/*.json` is replayed in both shells on a real pseudo-
terminal. A case is a JSON object:

    {"name": str, "setup": str, "keys": str, "mask": [str]}

`setup` is typed and entered before the case's `keys`; `keys` is sent exactly as
written, so JSON escapes such as `\\r`, `\\t` and `\\u001b` carry control keys.
`mask` holds regular expressions removed from both screens before comparison,
for text that may legitimately differ (for example a shell name).

The comparison covers every screen row and the cursor position. The terminal is
always 80 columns and 24 rows; both shells get the same empty HOME, working
directory, environment and input bytes.

Usage:
  python3 tools/fish-pty.py [--case C]... [--subject fish|brash] [--brash PATH]
                           [--list] [--verbose] [--self-test]

  --case C        run one case (repeatable); default is every fixture
  --subject S     `fish` compares fish with fish; `brash` compares with brash
  --brash PATH    brash binary for `--subject brash` (default: ./brash)
  --list          print case names, then exit
  --verbose       print each passing case
  --self-test     harness unit tests; no fixture files are touched

Exit codes: 0 all cases match, 1 a difference or missing subject, 2 bad
arguments. The final line is `pty: P/T match`.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import select
import signal
import struct
import sys
import tempfile
import termios
import time
from dataclasses import dataclass, field
from pathlib import Path

import pyte

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_DIR = ROOT / "fixtures" / "pty"
COLS = 80
ROWS = 24
IDLE_S = 0.4
MAX_S = 8.0
TMP_ROOT = Path("/tmp/opencode")
MAX_ROWS_REPORTED = 4


@dataclass
class Snapshot:
    rows: list[str]
    cursor: tuple[int, int]
    closed: bool


@dataclass
class Case:
    name: str
    setup: str
    keys: str
    mask: list[str]
    oracle: Snapshot | None = None
    subject: Snapshot | None = None
    failures: list[str] = field(default_factory=list)


def load_case(path: Path) -> Case:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: case must be a JSON object")
    mask = data.get("mask", [])
    if isinstance(mask, str):
        mask = [mask]
    if not isinstance(mask, list) or not all(isinstance(m, str) for m in mask):
        raise ValueError(f"{path.name}: mask must be a list of regular expressions")
    for pattern in mask:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"{path.name}: bad mask {pattern!r}: {exc}") from exc
    return Case(
        name=str(data.get("name") or path.stem),
        setup=str(data.get("setup", "")),
        keys=str(data.get("keys", "")),
        mask=mask,
    )


def case_paths() -> list[Path]:
    return sorted(FIXTURE_DIR.glob("*.json"))


def env_for(home: Path) -> dict[str, str]:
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
        TERM="xterm-256color",
        NO_COLOR="1",
        LC_ALL="C.UTF-8",
        LANG="C.UTF-8",
    )
    return env


def spawn(argv: list[str], cwd: Path, env: dict[str, str]) -> tuple[int, int]:
    master, slave = os.openpty()
    fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
    pid = os.fork()
    if pid == 0:  # child
        try:
            os.setsid()
            fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
            os.dup2(slave, 0)
            os.dup2(slave, 1)
            os.dup2(slave, 2)
            if slave > 2:
                os.close(slave)
            os.close(master)
            os.chdir(cwd)
            os.execvpe(argv[0], argv, env)
        except BaseException:
            os._exit(127)
    os.close(slave)
    return pid, master


def drain(master: int, stream: pyte.Stream, idle_s: float = IDLE_S, max_s: float = MAX_S) -> bool:
    """Read until output is idle or the deadline passes; False once the child closes."""
    deadline = time.monotonic() + max_s
    last = time.monotonic()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return True
        ready, _, _ = select.select([master], [], [], min(0.05, remaining))
        if ready:
            try:
                chunk = os.read(master, 65536)
            except OSError:
                return False
            if not chunk:
                return False
            stream.feed(chunk.decode("utf-8", "replace"))
            last = time.monotonic()
        elif time.monotonic() - last >= idle_s:
            return True


def send_text(master: int, text: str) -> None:
    for start in range(0, len(text), 16):
        try:
            os.write(master, text[start : start + 16].encode("utf-8"))
        except OSError:
            return
        time.sleep(0.01)


def mask_rows(rows: list[str], mask: list[str]) -> list[str]:
    masked = rows
    for pattern in mask:
        masked = [re.sub(pattern, "<mask>", line) for line in masked]
    return masked


def observe(argv: list[str], cwd: Path, home: Path, case: Case) -> Snapshot:
    screen = pyte.Screen(COLS, ROWS)
    stream = pyte.Stream(screen)
    pid, master = spawn(argv, cwd, env_for(home))
    closed = False
    try:
        if not drain(master, stream):
            closed = True
        elif case.setup:
            send_text(master, case.setup + "\r")
            if not drain(master, stream):
                closed = True
        if not closed and case.keys:
            send_text(master, case.keys)
            if not drain(master, stream):
                closed = True
        rows = mask_rows([line.rstrip() for line in screen.display], case.mask)
        return Snapshot(rows, (screen.cursor.x, screen.cursor.y), closed)
    finally:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            os.close(master)
        except OSError:
            pass
        try:
            os.waitpid(pid, 0)
        except ChildProcessError:
            pass


def compare(case: Case) -> Case:
    if case.oracle is None or case.subject is None:
        case.failures.append("case was not observed")
        return case
    if case.oracle.closed != case.subject.closed:
        case.failures.append(
            f"early close: oracle {case.oracle.closed}, subject {case.subject.closed}"
        )
    if case.oracle.cursor != case.subject.cursor:
        case.failures.append(f"cursor: oracle {case.oracle.cursor}, subject {case.subject.cursor}")
    shown = 0
    for row, (oracle, subject) in enumerate(zip(case.oracle.rows, case.subject.rows)):
        if oracle == subject:
            continue
        shown += 1
        if shown > MAX_ROWS_REPORTED:
            continue
        case.failures.append(
            f"row {row}: oracle {oracle!r}\n           subject {subject!r}"
        )
    if shown > MAX_ROWS_REPORTED:
        case.failures.append(f"... {shown - MAX_ROWS_REPORTED} more differing row(s)")
    return case


def run_case(path: Path, argv: list[str]) -> Case:
    case = load_case(path)
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"fishpty-{case.name}-", dir=str(TMP_ROOT)) as tmp:
        root = Path(tmp)
        home = root / "home"
        cwd = root / "work"
        home.mkdir()
        cwd.mkdir()
        case.oracle = observe(["fish", "--no-config"], cwd, home, case)
        case.subject = observe(argv, cwd, home, case)
    return compare(case)


def subject_argv(subject: str, brash: Path) -> list[str]:
    if subject == "fish":
        return ["fish", "--no-config"]
    return [str(brash)]


def report(case: Case) -> None:
    print(f"FAIL {case.name}")
    for failure in case.failures:
        print(f"  {failure}")


def run(cases: list[Path], subject: str, brash: Path, verbose: bool) -> int:
    argv = subject_argv(subject, brash)
    if subject == "brash" and not os.access(brash, os.X_OK):
        print(
            f"subject missing: {brash} (build it with: blood build brash.main -o ./brash)",
            file=sys.stderr,
        )
        return 1
    # Cases run one at a time: the harness forks a PTY child, and forking from a
    # worker thread is unsafe.
    observed = [run_case(path, argv) for path in cases]
    passed = 0
    for case in observed:
        if case.failures:
            report(case)
        else:
            passed += 1
            if verbose:
                print(f"ok   {case.name}")
    print(f"pty: {passed}/{len(observed)} match")
    return 0 if passed == len(observed) else 1


def self_test() -> int:
    checks: list[tuple[str, bool]] = []

    masked = mask_rows(["prefix fish suffix", "plain"], ["fish", "brash"])
    checks.append(("mask replaces matches", masked == ["prefix <mask> suffix", "plain"]))
    checks.append(("mask keeps untouched rows", masked[1] == "plain"))

    good = compare(
        Case(
            "same",
            "",
            "",
            [],
            Snapshot(["a", "b"], (5, 1), False),
            Snapshot(["a", "b"], (5, 1), False),
        )
    )
    checks.append(("identical screens match", not good.failures))
    cursor = compare(
        Case(
            "cursor",
            "",
            "",
            [],
            Snapshot(["a"], (1, 0), False),
            Snapshot(["a"], (2, 0), False),
        )
    )
    checks.append(("cursor drift fails", bool(cursor.failures)))
    row = compare(
        Case(
            "row",
            "",
            "",
            [],
            Snapshot(["a"], (0, 0), False),
            Snapshot(["b"], (0, 0), False),
        )
    )
    checks.append(("screen drift fails", bool(row.failures)))
    closed = compare(
        Case(
            "closed",
            "",
            "",
            [],
            Snapshot([], (0, 0), False),
            Snapshot([], (0, 0), True),
        )
    )
    checks.append(("early close fails", bool(closed.failures)))

    observed = run_case(fixture("self-test", "echo pty-self-test\r"), ["fish", "--no-config"])
    checks.append(("fish matches fish on a pty", not observed.failures))

    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"{'ok  ' if ok else 'FAIL'} {name}")
    print(f"self-test: {'ok' if not failed else 'failed'} ({len(checks) - len(failed)}/{len(checks)})")
    return 0 if not failed else 1


def fixture(name: str, keys: str) -> Path:
    """Write a throwaway case file for the self-test."""
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    path = TMP_ROOT / f"fishpty-selftest-{os.getpid()}.json"
    path.write_text(json.dumps({"name": name, "setup": "", "keys": keys, "mask": []}), encoding="utf-8")
    return path


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Replay pty cases in fish and the subject and diff screens.",
        epilog="Exit 0 all match, 1 a difference, 2 bad arguments.",
    )
    parser.add_argument("--case", action="append", help="run one case name (repeatable)")
    parser.add_argument("--subject", choices=("fish", "brash"), default="brash", help="shell under test")
    parser.add_argument("--brash", default="./brash", help="brash binary for --subject brash")
    parser.add_argument("--list", action="store_true", help="list case names")
    parser.add_argument("--verbose", action="store_true", help="print passing cases too")
    parser.add_argument("--self-test", action="store_true", help="run harness unit tests only")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    if args.self_test:
        return self_test()
    paths = case_paths()
    if args.list:
        for path in paths:
            print(load_case(path).name)
        return 0
    if not paths:
        print(f"no pty cases in {FIXTURE_DIR}", file=sys.stderr)
        return 1
    if args.case:
        known = {load_case(path).name for path in paths}
        unknown = [name for name in args.case if name not in known]
        if unknown:
            print(f"unknown case(s): {', '.join(unknown)}", file=sys.stderr)
            return 2
        paths = [path for path in paths if load_case(path).name in args.case]
    return run(paths, args.subject, resolve_brash(args.brash), args.verbose)


def resolve_brash(path_text: str) -> Path:
    path = Path(path_text)
    return path if path.is_absolute() else (ROOT / path).resolve()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
