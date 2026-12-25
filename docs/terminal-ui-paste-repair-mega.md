# brash — mega prompt: terminal UI, paste repair, integrations

Self-contained. Paste this whole file into a web AI (Gemini, ChatGPT, Claude) or
share the paste URL. No attachments needed; every piece of evidence is inlined.

Snapshot 2026-12-24T23:26-0500, America/Toronto. Sanitized for public pasting: home
paths shortened to `~/`, internal provider/model ids redacted. No keys, tokens,
account ids or raw personal context.

## 1. The decision

1. Which open-source repositories, terminal-UI practices, and paste-repair
   approaches should `brash` adopt or study for a fish-compatible, Blood-written
   shell — ranked, with license, current activity, what exactly to take, and
   integration effort — and which should it refuse?

`brash` is an opinionated interactive shell, written in Blood, aimed at one Linux
workstation. Its promises, in order: agent-TUI pastes work; measurably faster
than fish; every fish quality-of-life feature kept and the fish config imports.
"bash" in the name is aesthetic.

## 2. Constraints

- Implementation language is Blood 0.0.22 (a 2026 systems language, pre-alpha,
  MIT). Runtime is one native binary; no Rust or Node dependencies at runtime; no
  telemetry; works offline.
- Third-party code is vendored as Blood source or spawned. Vendored code must be
  MIT/Apache/BSD; GPL/AGPL projects are reference-only.
- Target platform is Linux x86-64-v3 on kitty 0.49.2. Windows and macOS are out of
  scope for v1.
- Grammar is fish-compatible; every fish quality-of-life feature is kept. "bash"
  in the name is aesthetic.
- Budgets: bare `-c` exit ≤ 0.9 ms; first prompt with a full config ≤ 10 ms;
  keystroke-to-repaint p99 ≤ 2 ms; suggestion lookup p99 ≤ 100 µs over ~40k
  entries; fuzzy history search ≤ 5 ms. A process spawn costs ~0.7–0.8 ms here and
  may not sit on the keystroke path.
- Nothing pasted may execute without Enter; repair must be undoable as one step
  and must lose to the raw paste when the repaired buffer fails to parse.
- Do not recommend replacing the shell with another shell. Integration ideas,
  algorithms, test corpora and practices only.

## 3. Current setup

Measured 2026-12-24T23:26:01-0500 (America/Toronto).

| Field | Value |
|---|---|
| OS / CPU | Linux 6.8.0, x86-64-v3 |
| Terminal | kitty 0.49.2 |
| Rival shell | fish 3.7.0 |
| Implementation language | Blood 0.0.22 (`#22a8a91f`), packages vendored from commit `edaac4917b4f33f7f2b53953348788b79a9b4ba4` |
| Agent harnesses observed | OpenCode 2.6.7, Codex CLI 0.180.0, Claude Code 2.1.358 |
| Bench tools | hyperfine, bbench (Blood), a PTY capture harness (pyte) |

Startup, same machine, warmups, `hyperfine -N`:

| Case | Mean ± σ |
|---|---|
| Blood hello-world binary | 0.55 ms ± 0.06 ms |
| fish `-c exit` (no config) | 2.4 ms ± 0.3 ms |
| fish `-i -c exit` (no config) | 4.7 ms ± 1.3 ms |
| fish `-i` with the real config | 335–458 ms (earlier run, same machine) |
| dash `-c exit` | 0.69 ms ± 0.13 ms |
| fuzzy rank, 44,402 history lines | 1.7–2.0 ms (in-process) |

These are single-machine numbers; treat them as indicative, not portable.

Paste shapes captured headlessly at 80x60 (kitty joins terminal soft wraps on copy):

| Harness | What a copy contains |
|---|---|
| OpenCode 2.6.7 | hard rows drawn by the TUI, 5-space code gutter, no fences; captured block rows 77 / 78 / 38 columns wide; breaks at spaces |
| Codex 0.180.0 | fenced block at column 0 including ```` ```bash ````; the long command was terminal-soft-wrapped (kitty rejoins; a phone client that re-renders keeps hard rows, including one mid-path break) |
| Claude Code 2.1.358 | not captured (5-hour limit hit); upstream issue reports describe hard newlines, 2-space indents, bullet glyphs |
| Phone client (screen re-rendered) | hard rows with a 2-space gutter, breaks mid-command at the viewport width |

Draft repair rules now in the plan: strip CR, trailing spaces, gutter tabs, NBSP,
zero-width characters, curly quotes; drop fences, box bars, bullets, prompt
markers; dedent the common indent; join option values, open operators and open
quotes; join with no space between path pieces; join when the next line's first
word is not a command; keep the break when a real command starts. Validate with
the shell parser, then undo wins over repair on doubt.

Already verified in Blood: raw mode and restore; signal watcher; posix_spawn with
process groups; `exec_replace`; epoll poll; grapheme width; terminal input decoder
(Kitty keyboard protocol, CSI/SS3, mouse, bracketed paste); damaged-row diff
encoder inside DEC 2026; PTY package; fuzzy matcher with fzf-style query syntax;
radix trie; LSM key/value; SQLite reader; TOML. Missing: `kill` and `tcsetpgrp`
wrappers, a line editor, a history index, any paste sanitizer.

## 4. Startup evidence (raw)

```
measured_at: 2026-12-24T23:26:01-0500 tz: America/Toronto
os: Linux 6.8.0-155-generic
terminal: kitty kitty 0.49.2 created by Kovid Goyal
shells: fish fish, version 3.7.0, bash GNU bash, version 5.2.21(1)-release (x86_64-pc-linux-gnu), dash 
blood: blood 0.0.22 (#22a8a91f, store vintage #97d9c993)
harnesses: opencode opencode v2.6.7, codex codex-cli 0.180.0, claude 2.1.358 (Claude Code)

--- hyperfine (N runs, same machine)
Benchmark 1: /tmp/opencode/blux-probe/probe
  Time (mean ± σ):     552.6 µs ±  57.7 µs    [User: 281.9 µs, System: 196.4 µs]
Benchmark 2: fish --no-config -c exit
  Time (mean ± σ):       2.4 ms ±   0.3 ms    [User: 0.8 ms, System: 1.5 ms]
Benchmark 3: fish -i --no-config -c exit
  Time (mean ± σ):       4.7 ms ±   1.3 ms    [User: 2.4 ms, System: 2.2 ms]
Benchmark 4: dash -c exit
  Time (mean ± σ):     690.8 µs ± 125.6 µs    [User: 294.3 µs, System: 310.6 µs]
```

## 5. Paste evidence, captured headlessly

The capture harness spawns each TUI on an 80x60 PTY, answers terminal capability
queries, types one prompt asking for a code block with a long command, emulates the
screen, and writes the raw bytes, the emulated rows and the kitty-style copy text.

Legend for the screen dumps: the two-digit prefix is the row number; `·` is a space; a row ending in `¬` was soft-wrapped by the terminal (kitty joins such rows when copying); a row without it is a hard line.

### 5.1 OpenCode 2.6.7, emulated rows

````
size 80x60  tag reply
00 |···Blood·session·test·filter·····+
01 |
02 |··┃
03 |··┃··Output·only·one·bash·code·block,·no·other·text.·Block·content·is
04 |··┃··exactly:·scripts/check·session.blood·6·&&·blood·test·session_tests.
05 |··┃··blood·--filter·'attach·from·0·receives·output'·--fail-fast·--verbose·--
06 |··┃··report·json·--out·/tmp/opencode/session-report.json
07 |··┃
08 |
09 |·····+·1·thought
10 |
11 |·····scripts/check·session.blood·6·&&·blood·test·session_tests.blood·--filter
12 |·····'attach·from·0·receives·output'·--fail-fast·--verbose·--report·json·--out
13 |·····/tmp/opencode/session-report.json
14 |
15 |·····Build···DeepSeek·V4.1·Flash·Eco·(Go-Plus)···6.4s···99.4·tok/s
16 |
17 |
18 |
19 |
20 |
21 |
22 |
23 |
24 |
25 |
26 |
27 |
28 |
29 |
30 |
31 |
32 |
33 |
34 |
35 |
36 |
37 |
38 |
39 |
40 |
41 |
42 |
43 |
44 |
45 |
46 |
47 |
48 |
49 |
50 |
51 |
52 |··┃
53 |··┃
54 |··┃
55 |··┃··Build···DeepSeek·V4.1·Flash·Eco·(Go-Plus)·OpenDesign·Go-Plus···low
56 |
57 |····<model-id redacted>·(low)·│·/tmp/opencode/paste-probe/project
58 |····│·in·20,687·out·254·│·ctx·20.9k·│·left·98%·│·of·1M
59 |
````

### 5.2 OpenCode 2.6.7, exact copy text (5-space gutter, hard rows)

Show spaces as `·`, line ends as `⏎`:

```
·····scripts/check·session.blood·6·&&·blood·test·session_tests.blood·--filter⏎
·····'attach·from·0·receives·output'·--fail-fast·--verbose·--report·json·--out⏎
·····/tmp/opencode/session-report.json⏎
```

### 5.3 Codex 0.180.0, emulated rows

````
size 80x60  tag reply
00 |OpenAI·Codex·(v0.180.0)
01 |model:·GPT-6.3·Astra·high
02 |directory:·/tmp/opencode/paste-probe/project
03 |permissions:·YOLO·mode
04 |
05¬|Reply·with·exactly·one·fenced·bash·code·block·and·nothing·else.·Do·not·run·any·t
06¬|ools.·The·block·holds·this·one·command:·scripts/check·session.blood·6·&&·blood·t
07¬|est·session_tests.blood·--filter·'attach·from·0·receives·output'·--fail-fast·--v
08 |erbose·--report·json·--out·/tmp/opencode/session-report.json
09 |
10 |•·Hook·failed
11 |··└·plugin·contents·changed;·hook·approval·required
12 |
13 |•·Hook·failed
14 |··└·plugin·contents·changed;·hook·approval·required
15 |
16 |```bash
17¬|scripts/check·session.blood·6·&&·blood·test·session_tests.blood·--filter·'attach
18¬|·from·0·receives·output'·--fail-fast·--verbose·--report·json·--out·/tmp/opencode
19 |/session-report.json
20 |```
21 |
22 |Worked·for·4s·•·23:08
23 |
24 |
25 |›·Ask·Codex·to·do·anything
26 |
27 |··GPT-6.3·Astra·high···5h·18%·left···/tmp/opencode/paste-probe/project···weekly…
28 |··←·for·agents···?·for·shortcuts·······················⚠·1·warning···f2·to·view
29 |
30 |
31 |
32 |
33 |
34 |
35 |
36 |
37 |
38 |
39 |
40 |
41 |
42 |
43 |
44 |
45 |
46 |
47 |
48 |
49 |
50 |
51 |
52 |
53 |
54 |
55 |
56 |
57 |
58 |
59 |
````

### 5.4 Codex 0.180.0, the same block forced to hard rows (as a phone client keeps it)

````
```bash⏎
scripts/check·session.blood·6·&&·blood·test·session_tests.blood·--filter·'attach⏎
·from·0·receives·output'·--fail-fast·--verbose·--report·json·--out·/tmp/opencode⏎
/session-report.json⏎
```⏎
````

### 5.5 Two small cases, exact bytes

```
# A: ls, then an indented x.md
ls⏎
···x.md⏎
```

```
# B: two real commands, one per line (must NOT be joined)
cd·/tmp⏎
git·clone·https://example.com/x.git⏎
```

## 6. Draft paste-repair prototype and results

Rules: R1 strip CR, trailing spaces, gutter tabs, NBSP, zero-width characters,
curly quotes. R2 drop code fences, box bars, bullets, prompt markers. R3 dedent the
common indent, keep relative indent. R4 join a line that is the value of a trailing
option. R5 join when the previous line ends in an operator or an open quote.
R6 join with no space when both sides are path pieces. R7 join when the next line's
first word is not a command. R8 keep the break when the next line starts a real
command. Then validate with the shell parser; undo wins over repair on doubt.

```python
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
```

Result over the four fixtures:

```
== fx-oc-80.txt: PASS
   scripts/check session.blood 6 && blood test session_tests.blood --filter 'attach from 0 receives output' --fail-fast --verbose --report json --out /tmp/opencode/session-report.json
   bash -n: ok
== fx-cx-hard-80.txt: PASS
   scripts/check session.blood 6 && blood test session_tests.blood --filter 'attach from 0 receives output' --fail-fast --verbose --report json --out /tmp/opencode/session-report.json
   bash -n: ok
== fx-ls.txt: PASS
   ls x.md
   bash -n: ok
== fx-two-cmds.txt: PASS
   cd /tmp
   git clone https://example.com/x.git
```

## 7. Sanitized project brief

`brash` is an opinionated interactive shell. Working name; not public yet. Written
in Blood, a 2026 systems language (pre-alpha, self-hosting, MIT), compiled to a
single native binary. Target: a Linux x86-64-v3 workstation, kitty terminal.
Single developer; no team.

### Promises, in priority order

1. Copy a command out of an agent TUI (OpenCode, Codex, Claude Code, or a phone
   client that re-renders the screen), paste it at the prompt, press Enter, and it
   runs. Whitespace junk is repaired; fish-shaped commands run verbatim.
2. Measurably faster than fish 3.7 on the same machine, with published gates.
3. Every fish quality-of-life feature is kept, and the fish config imports.

"bash" in the name is aesthetic. The grammar is fish-compatible.

### Constraints

- Implementation language is Blood 0.0.22 (pinned). Third-party code is vendored
  into the repo as Blood source; binaries from other languages must not sit on the
  keystroke path. Recommendations should be algorithms, data structures, test
  corpora, and practices, plus notes on porting them to a non-Rust, non-Zig
  language with epoll/poll, raw-mode termios, and posix_spawn.
- Vendored code must be MIT/Apache/BSD. GPL/AGPL projects are reference-only.
- No telemetry, no network at startup, works offline.
- Startup budgets: bare `-c` exit ≤ 0.9 ms; first prompt with a full config ≤ 10 ms;
  keystroke-to-repaint p99 ≤ 2 ms; suggestion lookup p99 ≤ 100 µs over ~40k history
  entries; fuzzy history search ≤ 5 ms. A process spawn costs ~0.7–0.8 ms on this
  machine, so nothing may spawn per keystroke.
- History remains an append-only text file plus an in-memory index.
- Nothing pasted may execute without an explicit Enter.

### Fish quality-of-life inventory to keep (all of it)

Autosuggestions from history, completion and valid paths in muted text; accept all
with Right/Ctrl-F/End, one word with Alt-Right, remove a suggestion with
Shift-Delete; live syntax highlighting including invalid-command red and
valid-path underline; tab completion that inserts the longest common prefix then
opens a pager with descriptions, fuzzy filter and search; abbreviations that
expand on Space, including command-scoped and function abbreviations; searchable
history: prefix search on Up, token search on Alt-Up, pager on Ctrl-R, ignore-space
and custom history filters; vi and emacs editing modes with custom bindings;
directory history (prevd/nextd, cdh); kill ring and clipboard integration;
multiline editing; transient prompt; private mode; programmable prompt and right
prompt; functions autoloaded from files; `commandline` builtins for custom widgets.

### Architecture decisions already made

- Own line editor and diff renderer on top of a terminal package that already
  decodes Kitty keyboard protocol, CSI/SS3, mouse and bracketed paste, and encodes
  damaged-row diff frames inside DEC 2026 synchronized output.
- Smart paste runs only on bracketed paste at the prompt, is validated by the
  shell parser, is undoable as one step, and draws each inserted space as a dim
  middle dot until the line runs.
- History suggestions: newest prefix match first, with a "match previous command"
  tiebreak; smart case; path fallback.
- Completion: built-in generators first; a bridge to a multi-shell completion
  binary later.
- Config: declarative statements plus an explicit boot block, compiled into a
  cache keyed by content hash.
- Prompt: left badge, right badge, async git status, transient redraw.

### Draft paste-repair rules

R1 strip CR, trailing spaces, gutter tabs, NBSP, zero-width chars, curly quotes.
R2 drop code fences, box bars, bullets and prompt markers.
R3 dedent the common indent, keep relative indent.
R4 join a line that is the value of a trailing option.
R5 join when the previous line ends in an operator or an open quote.
R6 join with no space when both sides are path pieces.
R7 join when the next line's first word is not a command (builtin, PATH, abbr,
function).
R8 keep the break when the next line starts a real command.

Then: validate with the shell's own parser; repair loses to the raw paste when the
repaired text does not parse; one undo restores the raw paste.

### Observed paste shapes (headless PTY capture, 80x60, kitty joining on copy)

- OpenCode 2.6.7: message body and code blocks are hard rows drawn by the TUI.
  Code block gutter is 5 spaces; captured rows were 77, 78 and 38 columns wide;
  break points fell at spaces.
- Codex 0.180.0: a fenced code block at column 0 with fences included; the long
  command line was soft-wrapped by the terminal, so kitty rejoined it on copy,
  including a mid-path break. A phone client that re-renders the screen turns
  those into hard rows.
- Claude Code 2.1.358: not captured (5-hour limit hit). Upstream reports
  (anthropics/claude-code#48037, #26016, #37855; vercel/ink#883) say its renderer
  emits hard newlines at wrap points and includes 2-space indents and bullet
  glyphs.
- Codex issue 16431 (closed "by design") documents the 2-space left column and
  broken copy/paste of long commands.

### Blood capabilities and gaps (verified locally)

Have: Tty raw mode and restore; a signal watcher; posix_spawn with process groups;
exec_replace; epoll-based poll; grapheme width; terminal input decoder (Kitty
protocol, mouse, bracketed paste); damaged-row diff encoder with DEC 2026; a PTY
package; fuzzy matcher with fzf-style query syntax; radix trie; LSM key/value store;
SQLite reader; TOML parser.

Missing: kill and tcsetpgrp wrappers (planned three-symbol FFI), a line editor, a
shell, a history index, any paste sanitizer.

### What we already tried

- Python prototype of R1–R8 over four captured fixtures, including a mid-path
  break, a fence-wrapped block and a control case of two real commands. All four
  pass; `bash -n` used only as a stand-in for the real parser.
- Python headless capture harness: PTY + terminal emulator answering capability
  queries, typing a prompt, dumping rows with soft-wrap flags and reconstructing
  the kitty-style copy.

### Open questions for the reviewer

1. Which existing projects and practices should this shell adopt or study?
2. Is shell-side paste repair the right layer, or is there a better 2026 answer?
3. Which terminal-UI practices are current best practice, and which are traps?
4. What should it explicitly refuse?

## 8. Plan summary in one screen

```
- D1 grammar: fish-compatible. Every fish QoL feature kept. "bash" in the name is aesthetic.
- D2 implementation: Blood 0.0.22 pinned; packages vendored from a fixed commit; MIT-compatible vendoring only.
- D3 third-party apps run in-process on the keystroke path; CLIs only for offline jobs and benchmarks.
- D4 speed is proven by gates, not adjectives (table below).
- D5 history is an append-only text file plus an in-memory index.
- D6 smart paste is on by default, marker-visible, undoable, parser-validated.
- D7 own line editor and diff renderer in Blood; no Rust line-editor dependency.
- D8 completion: built-in generators first; a multi-shell completion bridge later.
- D9 config is declarative with an explicit boot block, compiled to a hash-keyed cache.
- D10 prompt: badge, segments, async git, transient redraw.
- D11 bash-only snippets are refused with a hint, never guessed.

Gates (same machine, rival fish 3.7, Welch p < 0.05): bare `-c exit` 3x faster; first
prompt with a full config 10x faster; keystroke to repaint p99 <= 2 ms; Enter to
next prompt <= fish; fuzzy history search <= 5 ms; suggestion lookup p99 <= 100 us
over ~40k entries.

Milestones: M0 scaffold, vendor, PTY bench harness, baselines. M1 prompt, ghost
suggestion, paste repair, simple execution (all gates pass here). M2 highlight,
abbreviations, Tab pager, fuzzy Ctrl-R, multiline. M3 fish grammar executor and
job control. M4 scripting, config cache, fish import. M5 completion breadth, lc
parity, daily driver.

Top risks: Blood is pre-alpha with no back-compat (pins are the defense); fish
grammar and job control are deep; completion breadth lags fish; the speed claim
is diluted by child-process time and must be measured as shell overhead.
```

## 9. What to calculate

- A ranked adoption list: candidate, URL, license (verified), last release or
  commit date (verified, cite the date you read it), maintenance signals, what
  exactly to take (algorithm, data structure, test corpus, UX rule, copy), how to
  integrate (vendor in-process, spawn on demand, study-only), effort S/M/L in
  days, risk, and a one-line justification.
- A paste-repair comparison across layers (shell-native, clipboard daemon, TUI-side
  copy, terminal protocol, agent-side `/copy`) with the expected false-positive
  profile of each, a recommended layer, and if shell-native, an improved rule set
  with counterexamples.
- A terminal-UI practice checklist mapped to the latency budgets above, split into
  must-do, nice-to-have, and trap.

## 10. Ask

1. Rank up to 20 repositories/practices to adopt or study for this shell. Cover
   at least: line-editor UX references (fish, reedline, rustyline, zsh ZLE,
   PSReadLine, Clink, Warp); paste handling (smartclip, termcopy,
   pi-copy-soft-wrap, lpm, bracketed-paste implementations); terminal-side wrap
   and prompt protocols (kitty keyboard protocol, DEC 2026, OSC 133/1337, the
   soft-wrap-prefix discussion in kitty and any wrap-marker proposals in
   ghostty/alacritty/contour); completion engines (carapace-bin, inshellisense,
   fig/Amazon Q); history and frecency (atuin, mcfly, hishtory, zoxide); fuzzy
   matching (fzf, nucleo, skim); highlighting (tree-sitter, bat); prompt engines
   (starship, powerlevel10k); test corpora (zsh-bench, fish tests, shell-integration
   suites, vttest/esctest, pyte fixtures).
2. For paste repair, critique the draft rules (files 3–8): give counterexamples,
   a scoring/threshold model like smartclip's detect-fix-validate, the exact
   space-versus-no-space join algorithm, quote and heredoc preservation, mid-token
   splits, multi-line script safety, and property-test designs. Add test cases we
   are missing: wide characters and emoji, tabs, NBSP, backslash plus spaces,
   box-drawing gutters, line numbers, bullets, `$` prompts, CRLF, and fence
   variants.
3. List current terminal-UI best practices for 2026 with latency budgets,
   repaint/diff strategies, synchronized-output usage, protocol probing and
   fallbacks, unicode width, resize handling, cursor shapes, transient prompts,
   pager UX (fuzzy filter, preview, descriptions), contrast/accessibility, and
   paste safety. Say which are traps.
4. What should this shell refuse outright (features or practices that hurt safety,
   latency, licensing, or trust)?
5. For each chosen technique, give a language-agnostic implementation sketch and
   pitfalls a non-Rust systems language would hit (termios state machine, diff
   renderer, ring buffer, trie, matcher, PTY job control).
6. Which public benchmarks and corpora should be reused verbatim, with commands
   and expected numbers, so the speed claim is checkable by a stranger?
7. Verify the current 2026 state on the web: does any shell or terminal already
   implement shell-side paste auto-repair or soft-wrap-preserving copy? What
   changed recently in kitty, ghostty, wezterm, alacritty or tmux about wrapped-line
   copy and prompt marks? Cite URLs with the date read.
8. Name licensing or integration traps for a pre-alpha compiler that vendors
   third-party source (ABI churn, test fixtures, attribution).

Cite every claim. Distinguish documentation from issue-thread anecdotes. Verify
licenses, release dates, and any prices or limits on the web, with the date you
read them. Mark gaps "unverified" instead of filling them from memory.

## 11. Falsifier

Which single fact, number, or project would have to be wrong for your
recommendation to change — for example, a 2026 shell that already repairs agent
pastes natively, or a terminal protocol that already preserves TUI soft-wrap
semantics on copy?

Reuse boundary: this snapshot is 2026-12-24. If the decision holds, append later
evidence to this file. If the decision changes, for example paste repair moves to
the terminal layer, write a new diagnostic file instead.

Cite every claim. Distinguish documentation from issue-thread anecdotes. Verify
licenses, release dates, prices and limits on the web with the date you read them,
and mark gaps "unverified" instead of filling them from memory. Do not rewrite the
shell as another shell; give algorithms, corpora, UX rules and practices.

Reuse boundary: snapshot 2026-12-24. Append later evidence to this file while the
decision holds; write a new file if the decision changes, for example if paste
repair moves to the terminal layer.
