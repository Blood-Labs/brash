# brash — terminal UI, paste repair, and projects to adopt (Gemini diagnostic)

Paste this whole message into Gemini (deep research if it is available), attach
the nine files from the folder below, and answer the numbered asks. Where you
cannot verify something on the web, write "unverified" instead of guessing.

## Question

1. Which open-source repositories, terminal-UI practices, and paste-repair
   approaches should `brash` adopt or study for a fish-compatible, Blood-written
   shell — ranked, with license, current activity, what exactly to take, and
   integration effort — and which should it refuse?

## Constraints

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

## Current setup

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

## Files to attach for context

Folder:
[/tmp/web-handoff-brash-ui-01kIND](file:///tmp/web-handoff-brash-ui-01kIND)

1. `01-brash-plan-brief.md` — sanitized brief: promises, constraints, full fish
   quality-of-life inventory, architecture decisions, draft paste rules, open
   questions. Read this first.
2. `02-measurements.txt` — fresh versions and hyperfine timings from the target
   machine.
3. `03-capture-opencode-80x60.txt` — emulated rows from the OpenCode TUI; `¬` marks
   a terminal soft wrap, `·` shows a space; the long command block is the artifact.
4. `04-copy-opencode-fixture.txt` — exact text a kitty-style copy yields from that
   block.
5. `05-capture-codex-80x60.txt` — emulated rows from the Codex TUI; fenced block,
   soft-wrapped rows.
6. `06-copy-codex-hard-fixture.txt` — the same block forced to hard rows, as a
   phone client would paste it.
7. `07-repair-prototype.py` — the current draft rule implementation used on the
   fixtures.
8. `08-repair-fixtures-result.txt` — prototype output; four fixtures pass.
9. `09-other-paste-cases.txt` — two extra cases with visible whitespace: `ls`
   followed by an indented `x.md`, and a two-command control.

## What to calculate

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

## Ask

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

## Falsifier

Which single fact, number, or project would have to be wrong for your
recommendation to change — for example, a 2026 shell that already repairs agent
pastes natively, or a terminal protocol that already preserves TUI soft-wrap
semantics on copy?

Reuse boundary: this snapshot is 2026-12-24. If the decision holds, append later
evidence to this file. If the decision changes, for example paste repair moves to
the terminal layer, write a new diagnostic file instead.
