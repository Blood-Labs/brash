#!/usr/bin/env python3
"""repair-prototype.py - draft of the brash smart-paste joiner, run over captures.

Normalize a kitty-style copy (drop fences and prompt markers, strip trailing
row padding and the gutter indent), then decide each line break:

  JOIN, one space   next line cannot start a command, or prev is unfinished
                    (open quote/bracket, trailing operator)
  JOIN, no space    the break sits inside a token: prev ends in - / . _ = : @ ,
                    (or - / inside an open quote), and prev is not a bare
                    separator such as "/", "--" or "="
  BREAK             prev is finished and next starts a known command

Commands stay newline-separated for the fish buffer. The whole result must pass
`fish --no-execute -c`; otherwise the raw paste is kept. A trailing ellipsis
means the harness dropped text: warn and keep raw, never guess.

Usage:
  python3 repair-prototype.py FILES...
  python3 repair-prototype.py --stdin      # repaired text only, for a clipboard probe
Exit 0 when every fixture matches expectation(); print PASS/FAIL per file.
"""
import os
import re
import shutil
import subprocess
import sys

# Fish block keywords that may legitimately start a new line. "in" is excluded:
# a break before "in" would split `for x in ...` and fail to parse.
KEYWORDS = set("begin end if else for while switch case function return break "
               "continue and or not".split())
BUILTINS = set("""cd exit true false test source eval exec execute command builtin
                  printf echo set string math count read type pwd times umask jobs
                  fg bg wait kill trap bind abbr history random contains""".split())
# A trailing punctuation that continues the current token rather than ending it.
NOSPACE_END = set("-/.=_:@+,,")
# A lone separator at the end of a line is a separate argument, not a split token.
BARE = {"/", "-", "--", "=", ":", "..", ".", ",", "+", "@"}
PREFIX_MARKERS = ("⏺", "❯", "›", "●", "$")
STANDALONE_MARKERS = {"⏺", "❯", "›", "●", "$", ">"}
FENCE = re.compile(r"^\s*(?:```|~~~)")
TRUNCATED = re.compile(r"…|\.\.\.$")
TRAILING_OP = re.compile(r"(?:&&|\|\||[|>&;(]|\\)$")
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def known_command(word: str) -> bool:
    """True when word can start a command.

    The prototype asks PATH; brash will consult its in-memory command index
    (builtins, PATH cache, abbrs and functions) so repair never spawns or stats.
    """
    word = word.strip("\"'")
    if not word:
        return False
    if word in KEYWORDS or word in BUILTINS:
        return True
    if word.startswith(("./", "~/")) or ASSIGNMENT.fullmatch(word):
        return True
    return shutil.which(word) is not None


def starts_command(line: str) -> bool:
    first = line.split(None, 1)[0] if line.strip() else ""
    return known_command(first)


def lex_state(line: str):
    """Return (open quote char|None, bracket depth, trailing operator)."""
    quote = None
    depth = 0
    i = 0
    while i < len(line):
        c = line[i]
        if c == "\\":
            i += 2
            continue
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c in "({":
            depth += 1
        elif c in ")}":
            depth -= 1
        i += 1
    return quote, depth, bool(TRAILING_OP.search(line.rstrip()))


def decide(prev: str, nxt: str):
    """Return ("join", sep) or ("break", None) for one line boundary."""
    quote, depth, trailing_op = lex_state(prev)
    last = prev.split()[-1] if prev.split() else ""
    if trailing_op:
        return "join", " "
    if depth > 0:
        return "join", " "
    if quote:
        return "join", "" if prev[-1:] in "-/" else " "
    if starts_command(nxt):
        return "break", None
    if nxt.startswith(("/", "./")) and "/" in last and last not in BARE:
        # A hard wrap inside a path: "/tmp/opencode" + "/session-report.json".
        return "join", ""
    if last in BARE:
        return "join", " "
    if prev[-1:] in NOSPACE_END:
        return "join", ""
    return "join", " "


def normalize(text: str):
    """Strip fences, markers, row padding and gutter indents; drop blank rows."""
    lines = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip()
        if not line or FENCE.match(line):
            continue
        if line in STANDALONE_MARKERS:
            continue
        for marker in PREFIX_MARKERS:
            if line.startswith(marker + " "):
                line = line[len(marker) + 1:].strip()
                break
        if line:
            lines.append(line)
    return lines


def truncated(lines) -> bool:
    return any(TRUNCATED.search(line) for line in lines)


def repair(text: str):
    """Return (repaired_text, warnings). Truncated pastes are left unjoined."""
    lines = normalize(text)
    if truncated(lines):
        return "\n".join(lines), ["truncated: harness dropped text; kept raw"]
    out = []
    for line in lines:
        if not out:
            out.append(line)
            continue
        action, sep = decide(out[-1], line)
        if action == "join":
            out[-1] = out[-1] + sep + line
        else:
            out.append(line)
    return "\n".join(out), []


def fish_syntax_ok(text: str) -> bool:
    result = subprocess.run(["fish", "--no-config", "--no-execute", "-c", text],
                            capture_output=True, text=True)
    return result.returncode == 0


def expectation(path: str):
    base = os.path.basename(path)
    cmd = ("scripts/check session.blood 6 && blood test session_tests.blood --filter "
           "'attach from 0 receives output' --fail-fast --verbose --report json "
           "--out /tmp/opencode/session-report.json")
    three = (
        "pwd\n"
        "printf 'WRAP-OK [%s] [%s] [%s]\\n' "
        "'alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron "
        "pi rho sigma tau upsilon phi chi psi omega' "
        "'hyphen-split-token-that-is-deliberately-long-enough-to-wrap-across-two-terminal-rows' "
        "'/tmp/opencode/paste-probe/project/session-report-with-a-very-long-file-name.json'\n"
        "printf 'THREE-OK\\n'"
    )
    return {
        "fx-oc-80.txt": cmd,
        "fx-cx-hard-80.txt": cmd,
        "fx-ls.txt": "ls x.md",
        "fx-two-cmds.txt": "cd /tmp\ngit clone https://example.com/x.git",
        "fx-oc-live.txt": three,
        "fx-cx-live.txt": three,
        "fx-cc-live.txt": three,
    }.get(base, None)


def main():
    if sys.argv[1:] == ["--stdin"]:
        text, warnings = repair(sys.stdin.read())
        for warning in warnings:
            print(f"# {warning}", file=sys.stderr)
        print(text)
        return 0
    bad = 0
    for path in sys.argv[1:]:
        text = open(path, encoding="utf-8").read()
        got, warnings = repair(text)
        want = expectation(path)
        ok = want is None or got == want
        label = "PASS"
        if warnings:
            label = "WARN"
        elif not ok:
            label = "FAIL"
            bad += 1
        print(f"== {os.path.basename(path)}: {label}")
        for line in got.split("\n"):
            print(f"   {line}")
        for warning in warnings:
            print(f"   {warning}")
        if not ok:
            print(f"   want: {want!r}")
            print(f"   got : {got!r}")
        if not warnings:
            check = fish_syntax_ok(got)
            print(f"   fish -n: {'ok' if check else 'FAILED'}")
            if not check:
                bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
