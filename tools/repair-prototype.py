#!/usr/bin/env python3
"""repair.py - draft of blux smart-paste rules, run over captured fixtures.

Usage: python3 repair.py FILES...
Exit 0 when every fixture's repaired output matches expectation() (print PASS/FAIL).
"""
import os
import shutil
import subprocess
import sys

BUILTINS = set("""cd exit true false test source eval exec execute command builtin printf echo
                      set string math count read begin if for while switch function return break continue and or not""".split())
MARKERS = ("⏺", "❯", "›", "$", ">")
OPEN_OPS = ("|", "&&", "||", ">", ">>", "<<", "<", "(", "{", ",")
LEAD_TOKEN = ("'", '"', "(", "/", "./", "~", "$", "{")


def known_cmd(word: str) -> bool:
    if not word or word in BUILTINS:
        return True
    if word.startswith(("./", "/", "~/", "$", "(", "{")):
        return True
    return shutil.which(word) is not None


def is_pathish(s: str) -> bool:
    tok = s.rstrip().split(" ")[-1] if s.strip() else ""
    return ("/" in tok) or tok.endswith((".", "..")) or (tok.startswith(".") and len(tok) > 1)


def unbalanced(line: str) -> bool:
    quote = False
    sq = 0
    dq = 0
    depth = 0
    i = 0
    while i < len(line):
        c = line[i]
        if c == "\\":
            i += 2
            continue
        if c == "'" and not quote:
            sq += 1
        elif c == '"' and not quote:
            dq += 1
        elif c in "({":
            depth += 1
        elif c in ")}":
            depth -= 1
        i += 1
    return sq % 2 == 1 or dq % 2 == 1 or depth > 0


def repair(text: str) -> str:
    lines = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.rstrip(" \t")
        if line.lstrip().startswith(("```", "~~~")):
            continue
        stripped = line.lstrip()
        for m in MARKERS:
            if stripped.startswith(m + " "):
                line = stripped[len(m) + 1:]
                break
        lines.append(line)
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    indents = [len(l) - len(l.lstrip()) for l in lines if l.strip()]
    dedent = min(indents) if indents else 0
    if dedent:
        lines = [l[dedent:] if l.strip() else "" for l in lines]

    out = []
    for line in lines:
        if not out:
            out.append(line)
            continue
        prev = out[-1]
        if not line.strip() or not prev.strip():
            out.append(line)
            continue
        nxt = line.lstrip()
        first_word = nxt.split(" ")[0]
        prev_last_token = prev.split(" ")[-1]
        no_space = is_pathish(prev) and nxt.startswith(("/", ".", "~"))
        join = no_space or any([
            nxt.startswith("-"),
            prev.rstrip().endswith(OPEN_OPS),
            prev_last_token.startswith("-") and len(prev_last_token) > 1,
            unbalanced(prev),
            not known_cmd(first_word) and not first_word.startswith(LEAD_TOKEN),
        ])
        if join:
            prev = prev.rstrip()
            if prev.endswith("\\"):
                prev = prev[:-1].rstrip() + " "
            sep = "" if no_space else " "
            out[-1] = prev + sep + nxt
        else:
            out.append(line)
    return "\n".join(out)


def expectation(path: str):
    base = os.path.basename(path)
    cmd = ("scripts/check session.blood 6 && blood test session_tests.blood --filter "
           "'attach from 0 receives output' --fail-fast --verbose --report json "
           "--out /tmp/opencode/session-report.json")
    return {
        "fx-oc-80.txt": cmd,
        "fx-cx-hard-80.txt": cmd,
        "fx-ls.txt": "ls x.md",
        "fx-two-cmds.txt": "cd /tmp\ngit clone https://example.com/x.git",
    }.get(base, None)


def main():
    bad = 0
    for path in sys.argv[1:]:
        text = open(path, encoding="utf-8").read()
        got = repair(text)
        want = expectation(path)
        ok = want is None or got == want
        print(f"== {os.path.basename(path)}: {'PASS' if ok else 'FAIL'}")
        for line in got.split("\n"):
            print(f"   {line}")
        if not ok:
            bad += 1
            print(f"   want: {want!r}")
            print(f"   got : {got!r}")
        if want and want.count("\n") == 0:
            r = subprocess.run(["bash", "-n", "-c", got], capture_output=True, text=True)
            print(f"   bash -n: {'ok' if r.returncode == 0 else r.stderr.strip()[:120]}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
