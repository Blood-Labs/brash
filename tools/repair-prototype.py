#!/usr/bin/env python3
"""repair-prototype.py - draft of the brash smart-paste joiner, run over captures.

Normalize a kitty-style copy (drop fences and prompt markers, strip trailing
row padding and the gutter indent), then decide each line break:

  JOIN, one space   next line cannot start a command, or prev is unfinished
                    (open quote/bracket, trailing operator)
  JOIN, no space    the break sits inside a token: prev ends in - / . _ = : @ ,
                    (or - / inside an open quote), and prev is not a bare
                    separator such as "/", "--" or "="
  JOIN, newline     prev ends in an active (odd) run of backslashes outside
                    quotes: keep the continuation backslash and its LF
  BREAK             prev is finished and next starts a known command, or prev
                    ends in an even run of backslashes (the LF is a real break)

Commands stay newline-separated for the fish buffer. The whole result must pass
`fish --no-execute -c`; otherwise the raw paste is kept. An ellipsis means the
harness dropped text: warn and keep raw, never guess.

Usage:
  python3 repair-prototype.py FILES...
  python3 repair-prototype.py --stdin      # repaired text, else exact raw + reason
Exit 0 when every fixture matches expectation(); print PASS/FAIL per file.
`--stdin` keeps the exact raw input on stdout, prints the reason on stderr and
exits 1 whenever repair warns (truncation or a fish parse refusal).

Review contract: `analyze(raw)` returns the exact `raw`, the suggested `text`
and `warnings` from `repair()`, a `review` flag, and `candidates`: every
reachable boundary variant (space, no space, newline) of the normalized rows,
then the same variants of a gutter-preserving row set (at most GUTTER leading
spaces stripped) so authored indentation stays reachable, all within
CANDIDATE_CAP. `review` is true for a warned paste or any multi-row paste, so
an ambiguous boundary is an explicit choice instead of a silent join; a clean
single-row identity needs no review.
"""
import itertools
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
TRAILING_OP = re.compile(r"(?:&&|\|\||[|>&;(]|\\)$")
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def known_command(word: str) -> bool:
    """True when word can start a command.

    The prototype asks PATH; brash will consult its in-memory command index
    (builtins, PATH cache, abbrs and functions) so repair never spawns or stats.
    """
    if not word:
        return False
    if word[0] in "'\"":
        # A quoted word is data: never strip the quotes and promote it.
        return False
    if word in KEYWORDS or word in BUILTINS:
        return True
    # A fish NAME=value prefix starts a command, including CI=1 and CI=.
    if word.startswith(("./", "~/")) or ASSIGNMENT.match(word):
        return True
    if word.startswith("/"):
        # Absolute paths are data under the repo's absolute-path policy.
        return False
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


def end_backslashes(line: str):
    """Return (quote|None, count of trailing backslashes) for a raw row.

    Backslashes are consumed as escapes outside single quotes, where fish keeps
    most of them literal. An odd run outside quotes escapes the row's newline
    (a continuation); an even run only spells literal backslashes, so the
    newline there is a real break and must not become an escaped space.
    """
    quote = None
    i = 0
    while i < len(line):
        c = line[i]
        if c == "\\" and quote != "'":
            i += 2
            continue
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        i += 1
    return quote, len(line) - len(line.rstrip("\\"))


def decide(prev: str, nxt: str):
    """Return ("join", sep) or ("break", None) for one line boundary."""
    quote, depth, trailing_op = lex_state(prev)
    end_quote, backslashes = end_backslashes(prev)
    if end_quote is None and backslashes:
        if backslashes % 2:
            # An active continuation: keep the backslash and the newline it
            # escapes instead of turning it into an escaped space.
            return "join", "\n"
        return "break", None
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


def normalize_rows(text: str, gutter: int = 0):
    """Strip fences, markers, row padding and gutter indents; drop blank rows.

    A standalone marker row is a prompt prefix only when it appears before any
    text. After text it may be data copied from the source row (for example
    `echo ●`), so it is kept and the boundary rules decide its place.

    `gutter` caps how many leading spaces a row may lose. With 0 (the baseline
    `normalize`) every row is fully stripped. With GUTTER only the terminal
    padding is removed, so an author's extra indentation survives and relative
    indentation between rows is preserved.

    >>> normalize_rows("echo 'a", GUTTER)
    ["echo 'a"]
    >>> normalize_rows("    b'", GUTTER)
    ["  b'"]
    >>> normalize_rows("  end", GUTTER)
    ['end']
    >>> normalize_rows("  echo ok") == ["echo ok"]
    True
    """
    lines = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if gutter:
            line = raw.rstrip()
            keep = len(line) - len(line.lstrip(" ")) - gutter
            indent = " " * max(0, keep)
            line = line.lstrip(" ")
        else:
            line = raw.strip()
            indent = ""
        if not line or FENCE.match(line):
            continue
        if line in STANDALONE_MARKERS:
            lines.append(indent + line)
            continue
        for marker in PREFIX_MARKERS:
            if line.startswith(marker + " "):
                line = line[len(marker) + 1:].strip()
                break
        if line:
            lines.append(indent + line)
    start = 0
    while start < len(lines) and lines[start].strip() in STANDALONE_MARKERS:
        start += 1
    if start and start < len(lines):
        lines = lines[start:]
    return lines


def normalize(text: str):
    """Baseline rows: every row fully stripped (see `normalize_rows`)."""
    return normalize_rows(text)


def truncated(text) -> bool:
    """True when the raw paste shows that the harness dropped text.

    Checked on the untouched paste, before any normalization: the Unicode
    ellipsis means text was lost wherever it appears, and a row ending in ASCII
    `...` is the older trailing-ellipsis heuristic. A list of rows is accepted so
    callers that already split the paste keep working.
    """
    if not isinstance(text, str):
        text = "\n".join(text)
    if "…" in text:
        return True
    return any(row.endswith("...") for row in text.split("\n"))


def repair(text: str):
    """Return (repaired_text, warnings). Truncated pastes are left unjoined.

    Truncation is checked on the raw input before normalization, so a warning
    never hands back a stripped or joined buffer. The fully repaired candidate
    is then parse-checked with fish; when that fails the raw paste is kept.

    The whole input this function receives is the candidate that gets checked,
    so a caller holding surrounding buffer text must pass it in the same string.
    """
    if truncated(text):
        return text, ["truncated: harness dropped text; kept raw"]
    lines = normalize(text)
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
    candidate = "\n".join(out)
    ok, detail = fish_syntax_check(candidate)
    if not ok:
        return text, [f"parse: repaired candidate rejected ({detail}); kept raw"]
    return candidate, []


def fish_syntax_check(text: str):
    """Parse-check text with fish, never executing it. Returns (ok, detail)."""
    try:
        result = subprocess.run(
            ["fish", "--no-config", "--no-execute", "-c", text],
            capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"fish could not run: {exc}"
    if result.returncode == 0:
        return True, "fish -n ok"
    detail = " ".join(result.stderr.split()) or f"empty stderr, exit {result.returncode}"
    return False, f"fish -n exit {result.returncode}: {detail}"


def fish_syntax_ok(text: str) -> bool:
    return fish_syntax_check(text)[0]


# Every separator a normalized line boundary can reach: argument space, hard
# token join, and the literal newline that keeps the rows as separate lines.
SEPARATORS = (" ", "", "\n")
CANDIDATE_CAP = 256
# A terminal copy pads continuation rows with a two-space gutter. A second
# candidate row set strips at most GUTTER leading spaces: the whole gutter
# depends on the pane, but the author's indentation beyond it is real.
GUTTER = 2


def boundary_seps(rows):
    """Baseline separator per boundary: the decide() join, or "\n" for a break."""
    seps = []
    for prev, nxt in zip(rows, rows[1:]):
        action, sep = decide(prev, nxt)
        seps.append(sep if action == "join" else "\n")
    return tuple(seps)


def boundary_combos(rows, limit):
    """Bounded boundary choices for one row set, baseline first.

    Up to `limit` combinations this enumerates every space/no-space/newline
    choice, baseline first. A wider paste stays within `limit`: the baseline,
    then single-boundary alternatives in row order, then the three uniform
    joins if room, so the returned list never grows past `limit`.
    """
    base = boundary_seps(rows)
    n = len(rows) - 1
    if 3 ** n <= limit:
        return sorted(itertools.product(SEPARATORS, repeat=n),
                      key=lambda combo: combo != base)
    combos = [base]
    for index in range(n):
        if len(combos) + len(SEPARATORS) > limit:
            break
        for sep in SEPARATORS:
            combo = list(base)
            combo[index] = sep
            combos.append(tuple(combo))
    for sep in SEPARATORS:
        if len(combos) < limit:
            combos.append((sep,) * n)
    return combos


def candidate_texts(rows, limit=CANDIDATE_CAP):
    """All reachable boundary variants of the normalized rows, deterministically.

    `limit` bounds this row set's own contribution so a caller can reserve the
    remaining room for another row set. No candidate is parse-checked, only the
    baseline suggestion.
    """
    if not rows or limit < 1:
        return []
    if len(rows) == 1:
        return [rows[0]]
    out = []
    seen = set()
    for combo in boundary_combos(rows, limit):
        text = rows[0]
        for sep, row in zip(combo, rows[1:]):
            text = text + sep + row
        if text not in seen:
            seen.add(text)
            out.append(text)
    return out


def gutter_candidates(rows, gutter_rows):
    r"""Join the fully trimmed candidates with the gutter-preserving ones.

    The fully trimmed rows stay the baseline `text` and the first candidates.
    Rows whose authored indentation survives `GUTTER` add their own boundary
    variants afterwards, deduplicated and bounded by the room left in
    CANDIDATE_CAP, so a copy padded by the terminal gutter can still reach the
    original source. Baseline candidates always come first, so every choice
    already offered stays reachable.

    >>> "echo  b" in gutter_candidates(["echo", "b"], ["echo", "  b"])
    True
    >>> "echo  b" in candidate_texts(["echo", "b"])
    False
    >>> rows = [f"row{i}" for i in range(60)]
    >>> len(gutter_candidates(rows, ["  " + row for row in rows])) <= CANDIDATE_CAP
    True
    """
    out = candidate_texts(rows)
    if not gutter_rows or gutter_rows == rows or len(out) >= CANDIDATE_CAP:
        return out
    seen = set(out)
    room = CANDIDATE_CAP - len(out)
    for text in candidate_texts(gutter_rows, room):
        if text in seen:
            continue
        seen.add(text)
        out.append(text)
    return out


def analyze(raw: str):
    """Review contract: exact raw, suggested text, warnings, review, candidates.

    `text` and `warnings` stay the `repair()` baseline. A warned paste (truncated
    or parse-refused) offers only the raw frame, never a misleading repair. A
    multi-row paste needs review because its boundaries could change meaning; a
    clean single-row identity does not. Candidates are the fully trimmed rows'
    boundary variants first, then the gutter-preserving variants, so authored
    indentation past the terminal gutter stays reachable within the cap.
    """
    text, warnings = repair(raw)
    if warnings:
        return {"raw": raw, "text": text, "warnings": list(warnings),
                "review": True, "candidates": [raw]}
    rows = normalize(raw)
    return {"raw": raw, "text": text, "warnings": [],
            "review": len(rows) > 1,
            "candidates": gutter_candidates(rows,
                                            normalize_rows(raw, GUTTER))}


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
        raw = sys.stdin.read()
        text, warnings = repair(raw)
        if warnings:
            # Refusal contract: the exact retained input on stdout, the reason
            # on stderr, and a nonzero exit so no caller treats it as repaired.
            sys.stdout.write(text)
            sys.stdout.flush()
            for warning in warnings:
                print(f"# {warning}", file=sys.stderr)
            return 1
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
