# brash — paste joiner falsification (Gemini diagnostic)

Paste this whole message into Gemini (deep research if it is available), attach
the other nine files from the folder below, and answer the numbered asks. Where
you cannot verify something on the web, write "unverified" instead of guessing.

## Question

1. Is the three-outcome line-break joiner (P1–P4 plus a parser gate) safe enough
   to be `brash`'s only paste repair, and what is the shortest real copy from
   OpenCode, Codex or Claude Code that makes it produce a command which parses
   but runs differently from the original?

## Constraints

- Grammar is fish-compatible. Repaired commands stay newline-separated; one
  Enter runs all of them.
- Nothing pasted executes without Enter. The raw paste is undo frame 0. A
  buffer that fails to parse falls back to the raw paste with a visible marker.
  A `…` means the harness dropped text: warn and keep raw, never pad.
- No wrap-width model. One rule covers soft-wrapped, hard-wrapped and indented
  rows.
- In `brash`, repair does no spawn, stat or `PATH` scan; it uses an in-memory
  index of builtins, `PATH` cache, abbreviations and functions. The prototype's
  `shutil.which` stands in for that index.
- Repair never rewrites grammar. Bash-only constructs are refused by the
  executor with a hint.
- Do not recommend replacing the shell, the terminal or the harness. Rules,
  tests and UX only.

## Current setup

Measured 2026-12-25T21:51:00-05:00 (America/Toronto). One machine; indicative,
not portable.

| Field | Value |
|---|---|
| Terminal | kitty 0.49.2 |
| Rival shell and target grammar | fish 3.7.0 |
| Joiner prototype | Python 3.12.3, `tools/repair-prototype.py`, commit `b9e433b` |
| Agent harnesses observed | OpenCode 2.6.7, Codex CLI 0.180.0, Claude Code 2.1.358 |
| Codex setting | `tui.raw_output_mode = true` |
| OpenCode setting | markdown rendered (`session.markdown` unset) |

Prototype over the eight fixtures:

| Measure | Value |
|---|---|
| PASS | 7 |
| WARN (`fx-cc-truncated`) | 1 |
| FAIL | 0 |
| Exit status | 0 |

What a copy contains, from live selections on 2026-12-25 of one reply holding
three commands (`pwd`, one long `printf`, `printf 'THREE-OK\n'`):

| Harness | Copy shape | Repair needed |
|---|---|---|
| OpenCode 2.6.7 | first selected row clean; wrapped rows carry a 5-space indent and trailing row padding; breaks at a space and inside a path at `/` | yes |
| Codex 0.180.0, raw mode | column 0, terminal soft wrap; kitty joins on copy | no, but no syntax colour |
| Codex 0.180.0, formatted | fenced block, hard rows with a 2-space prefix | yes; `fx-cx-hard-80` covers it |
| Claude Code 2.1.358 | 2-space continuation rows, break at a space; tool rows truncate with `…` | yes; truncation warns |

Rules under review:

| # | Rule |
|---|---|
| P1 | Strip CR, trailing row padding and the leading indent on every row; drop fence-only lines, standalone prompt markers and blank rows |
| P2 | Join with one space when `prev` is unfinished (open quote or bracket, trailing operator) or `next` cannot start a command |
| P3 | Join with no space when the break sits inside a token (`prev` ends `- / . _ = : @ ,`, or `-` `/` inside a quote, and is not a bare separator) or `next` continues a path |
| P4 | Break into a new command when `prev` is finished and `next` starts with a builtin, fish keyword, `NAME=value`, `./x`, `~/x` or a `PATH` command |

Known limits and one known defect:

1. False break: a wrapped row starting with a word that is also a command
   (`test`, `printf`, `git`) after a complete row becomes a second command.
2. False join: a second command the index cannot see (a fish function or an
   abbreviation) is merged as an argument.
3. Indentation is stripped on every row, so a heredoc or multi-line quote loses it.
4. Defect: a trailing `\` joins with a space, turning `echo a \` + `b` into one
   escaped-space argument. Reproduced, not fixed, not in a fixture.
5. In-quote `/` always joins with no space.
6. The prototype does not scrub Unicode spaces, zero-width or bidi characters.

## Files to attach for context

Folder:
[/tmp/opencode/web-handoff-paste-joiner-7NpKwM](file:///tmp/opencode/web-handoff-paste-joiner-7NpKwM)

The folder holds 10 files: `01-paste-joiner-prompt.md` (this prompt) plus the
nine files below.

1. `02-joiner-brief.md` — sanitized brief: rules in full, what counts as a
   command start, fixture expectations, measured facts, known limits. Read first.
   Source: written for this handoff.
2. `03-repair-prototype.py` — the joiner. `decide()` holds P2–P4 in check order;
   `normalize()` holds P1. Source: `~/coding/brash/tools/repair-prototype.py`.
3. `04-fixtures-visible.txt` — all eight fixtures with visible whitespace
   (repr per row). Source: generated from `~/coding/brash/fixtures/paste/`.
4. `05-joiner-results.txt` — the joiner output and exit status over those
   fixtures. Source: `python3 tools/repair-prototype.py fixtures/paste/*.txt`.
5. `06-capture-opencode-80x60.txt` — emulated OpenCode rows for the same reply;
   `·` is a space, `¬` a terminal soft wrap. Source: headless PTY capture.
6. `07-copy-opencode-80x60.txt` — what a kitty-style copy of that reply holds.
   Source: same capture.
7. `08-capture-codex-80x60.txt` — emulated Codex raw-mode rows; soft wraps marked.
   Source: headless PTY capture; account quota percentages redacted.
8. `09-copy-codex-80x60.txt` — the same Codex reply as copied; soft wraps joined.
   Source: same capture; percentages redacted.
9. `10-web-review-triage.md` — holes the previous external review confirmed on
   the older rule chain. Source: `~/coding/brash/docs/web-review-triage-paste-back.md`.

## What to calculate

- For each of P1–P4, the realistic copies it misclassifies, written as: pasted
  rows → joiner output → original command → the rule at fault.
- A realism rank per falsifier, based on what coding agents actually emit: long
  paths, long flags, pipes, quoted commit messages, `--` separators, URLs, `sed`
  scripts, heredocs, `&&` chains, multi-line `begin`/`if` blocks.
- For the top three falsifiers, the smallest rule change that fixes each, and
  which of the eight fixtures it would regress, if any.
- A verdict on safety: repair plus a visible marker plus one-step undo, or a
  confirm step before Enter for any paste that contains a command break.
- A property-test design: a generator for harness-shaped copies (gutter, wrap
  width, row padding, hyphen and path breaks) such that
  `repair(copy(cmd)) == cmd`.

## Ask

1. Attack P1–P4 one at a time. For each, give the shortest realistic copy as a
   harness would produce it, what the joiner outputs, the original command, and
   the failing rule.
2. Rank the falsifiers by how often agents emit such lines. Say which ones are
   theoretical.
3. For the top three, propose the smallest rule change that fixes them without
   breaking the eight fixtures. Name any fixture that regresses.
4. Decide whether "repair, mark, undo, never run without Enter" is enough, or
   whether a confirm step is required before Enter when the repair inserted a
   command break.
5. Check prior art on the web with URLs and the date read: terminal copy of
   soft-wrapped rows, bracketed-paste handling in fish, zsh and readline, and any
   shell or tool that rejoins hard-wrapped command text. Mark anything you
   cannot confirm as unverified.

Cite every claim. Distinguish documentation from issue-thread anecdotes. Verify
licenses, release dates and project status on the web, with the date you read
them. Mark gaps "unverified" instead of filling them from memory.

## Falsifier

Which single real harness copy would prove P4 unsafe as written — for example a
wrapped continuation row that starts with a word which is also a command
(`test`, `printf`, `git`) after a complete row, which P4 would split into a
second command that runs on Enter?

Reuse boundary: this snapshot is 2026-12-25T21:51-05:00 and the joiner matches
commit `b9e433b`. If the decision holds, append later evidence to this file. If
the decision changes, for example repair gains a confirm step or moves to the
clipboard layer, write a new diagnostic file instead.
