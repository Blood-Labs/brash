# Brash M0 architecture

M0 is a measured scaffold, not a shell. It proves the pinned Blood toolchain
builds a probe, that the probe has a deliberately tiny argument surface, and
that a PTY harness can measure fish startup and interactive latency reproducibly.

## Layout

| Path | Purpose |
|---|---|
| `workspace.blood` | Toolchain `0.0.22`; members `.` (the `brash` package), `core`, `bench/ptybench`, and the ten vendored packages. |
| `package.blood` | Root package `brash`: entry `brash.main`, caps `.Fs .Env .Stdio .Tty .Process .Clock .Scheduler`, and the declared (unused) job-control FFI symbols `kill`, `tcgetpgrp`, `tcsetpgrp`. |
| `core/` | Package `core`: pure paste-repair analysis with no capabilities. Namespace `core` (`CANDIDATE_CAP` 256); see the `core` package section below. |
| `app/main.blood` | Argument dispatch and the M0 entry. `namespace app` holds the pure dispatch/execute path; a thin `namespace brash` `main` forwards to it because the manifest entry is `brash.main`. |
| `app/main_tests.blood` | Tty-free dispatch tests. |
| `bench/ptybench/` | Package `ptybench` (entry `ptybench.main`) using `pkg/pty` for the interactive benchmark. |
| `pkg/` | Vendored Blood packages from the pin (see below). |
| `std/rt/term_exit/` | Vendored runtime sources required by `pkg/terminal/exit_ir_audit_tests.blood`; not a workspace member and not linked into either binary. |
| `scripts/vendor-blood-pkgs` | Re-vendors from one commit object, verifies every byte, refuses to overwrite a differing tree. |
| `scripts/gate` | Runs every M0 check, including both paste gauntlets, and regenerates `bench/baselines/`. |
| `tools/repair-prototype.py` | Python draft of the smart-paste joiner and the `analyze(raw)` review contract. |
| `tools/paste-gauntlet.py` | Frozen 51-check scorer for the joiner over `brash-paste-replay.zip` and `fixtures/paste/`. |
| `tools/paste-gauntlet-selections.py` | Live 35-selection reachability scorer for `analyze(copy)`; independent of the 51-check gauntlet and verified against the bundle's SHA256SUMS. |
| `tools/paste-gauntlet-selections-tests.py` | 19 tty-free tests for the selection scorer's report, verdict, and corpus handling. |
| `fixtures/paste/` | Paste fixtures: seven expected texts and one truncation WARN kept byte-exact. |
| `build/`, `/brash` | Local outputs, ignored by Git. |
| `bench/baselines/` | Retained startup JSON and interactive JSONL from the last passing gate. |

`workspace.blood` lists `.` because the root package must be a member for its
entry to build; `members` is otherwise exactly the vendored set, `core`, and
`bench/ptybench`.

## Vendored packages

All come from commit `edaac4917b4f33f7f2b53953348788b79a9b4ba4` in
`/tmp/opencode/blood`; `pkg/.version` records that full hash. The vendor script
extracts only these paths, preserves nested layout and file modes, compares a
fresh temporary extraction with the destination by path, mode and SHA-256, and
installs only when both `pkg/` and `std/rt/term_exit/` are absent.

| Package | Intended use |
|---|---|
| `pkg/ansi` | SGR/escape scanning for the renderer and syntax highlighting. |
| `pkg/fuzzy` | Suggestion and history ranking, later Ctrl-R pager filtering. |
| `pkg/trie` | Abbreviation and history-prefix indexes. |
| `pkg/toml` | Parsing the TOML configuration surface. |
| `pkg/config` | Layered config loading, dotenv sources, snapshots. |
| `pkg/ui/tokens` | Theme tokens, text measurement and rich-text spans. |
| `pkg/ui/doc` | Document model contracts for rendered text. |
| `pkg/terminal` | Input decoding (CSI, kitty, bracketed paste), screen/grid state, diff encoding, capability detection, sanitization. |
| `pkg/pty` | PTY spawn, timed reads, writes and child reaping; used by `bench/ptybench`. |
| `pkg/tui` | Layout, widgets and pager for completion and history lists. |
| `std/rt/term_exit` | Signal-safe terminal-restore runtime sources; vendored byte-faithfully so the audited terminal test sees the real pinned tree instead of a missing path. |

No vendored package is modified. License and notice copies (`pkg/LICENSE`,
`pkg/THIRD-PARTY-NOTICES.md`) travel with the packages.

## Probe surface

`app/main.blood` accepts exactly two argument vectors:

- `-c exit` — exit 0 with no output.
- `--version` — one line in fish's `<lowercase name>, version <version token>`
  shape (`brash, version m0`), exit 0 with empty stderr.

Everything else (`-c false`, `-c 'echo pwned'`, `--bogus`, no arguments, bare
`-c`, extra arguments) exits nonzero with zero bytes on stdout and stderr. The
text after `-c` is classified, never executed; there is no startup config, no
`source`, and no shell delegation. Dispatch is a pure `fn dispatch(args: Vec<str>) -> Mode`
covered by eight argument-shape tests; the executable path only writes the
version line.

The job-control FFI symbols are declared in `package.blood` but no code calls
them in M0.

## PTY benchmark design

`bench/ptybench` measures two fish modes per invocation:

- `fish-bare`: `fish --no-config`.
- `fish-config`: `fish` with the real user configuration loaded.

Each run spawns fish in an 80x24 PTY (`WinSize.new(24, 80)`) in `/tmp` with a
fresh isolated environment: `XDG_DATA_HOME`, `XDG_STATE_HOME`, and `TMPDIR` point
under `/tmp/opencode/ptybench-<salt>/`. History and state writes therefore never
touch the real fish data; the user's data is never deleted. The real prompt is
preserved by copying the configured `fish_prompt` function with `functions -c`,
replacing it with a wrapper that calls the copy (or prints `> ` when absent), then
appending a counter-marked sentinel. The sentinel is unique per run and changes
on the next prompt (`..._1__`, `..._2__`), so the next complete sentinel is
unambiguous.

Timing uses the monotonic clock (`std.perf.now_ns()`):

- `first_byte_ns`: spawn to first output byte.
- `prompt_ns`: spawn to first complete sentinel, including startup noise.
- `repaint_ns`: sending the first character of `true` to the first non-echo
  output; pure echo of the sent byte is skipped.
- `enter_ns`: Enter after `true` to the next complete sentinel.

Every event has a 5-second deadline, enforced by repeated timed reads with the
remaining budget. Missing sentinel, early EOF, timeout and missing repaint are
failures; every path reaps the child with `Pty.kill_and_close`. Prompt contents
are never printed or logged. Each sample is one stdout JSON object with integer
nanoseconds; progress goes to stderr. Deadline, chunk-splitting, echo and CLI
logic are covered by seven tty-free tests.

## Paste repair contract

`tools/repair-prototype.py` is the draft joiner intended for the M1 paste
handler. It normalizes a kitty-style copy (fences, prompt markers, trailing row
padding and gutter indent), then chooses a boundary at each line break: one
space, no space, or a real newline. `analyze(raw)` is the review contract a shell
will consume:

- `raw` — the exact input, kept as undo frame 0.
- `text` — the suggested repaired buffer.
- `warnings` — reason strings such as truncation or a parser refusal.
- `review` — true when an explicit choice is required before Enter may run
  anything. A warned paste or any multi-row paste requires review; a clean
  single-row identity does not.
- `candidates` — every reachable boundary variant (space, no space, newline).
  A warned paste offers only `raw`; enumeration stops at 256 strings. Two row
  sets feed it: the fully trimmed baseline rows (`normalize_rows(raw, 0)`), then
  a gutter-preserving set (`normalize_rows(raw, GUTTER)` with `GUTTER` = 2) whose
  variants are appended after the baseline candidates, deduplicated and bounded
  by the room left in the cap. A terminal copy pads continuation rows with a
  two-space gutter, so stripping only that gutter keeps the author's own
  indentation and relative row indentation reachable. All 35 recorded selection
  originals are reachable in both the Python prototype and the Blood `core`
  package.

Truncation is checked on the untouched paste before normalization: an ellipsis
means the harness dropped text, so the raw bytes win. The suggested `text` must
then pass the parser gate (`fish --no-config --no-execute -c`); a parse failure
keeps the exact raw bytes plus a visible reason instead of guessing. Candidate
variants are not individually parse-checked yet, so a shell must reparse the
chosen candidate before arming Enter. `--stdin` prints the retained raw text on
stdout, the reason on stderr, and exits 1. `analyze()` and the gauntlet never
execute pasted text; fish runs only with `--no-execute`, and no shell UI or Enter
path exists yet.

## `core` package

`core/` ports the reviewed Python contract to Blood (`912403f`). Package
`core` is pure: `caps: []`, no FFI, no filesystem, environment, process or
`PATH` access, and namespace `core`. Callers supply the in-memory command
index, so recognition never reads the shell's real command table. Public API:

- `truncated(raw)` — harness-truncation check on the untouched paste.
- `normalize(raw)` — row splitting and copy cleanup (fully trimmed baseline).
- `normalize_rows(raw, gutter)` — the same cleanup with a capped leading-space
  gutter; `GUTTER` = 2 keeps indentation beyond the terminal's padding.
- `decide(prev, next, index)` — one boundary, given the caller's command index.
- `repair(raw, index)` — the suggested text plus warnings.
- `analyze(raw, index)` — the review contract: exact `raw`, `text`,
  `warnings`, `review`, and `candidates` (every reachable boundary variant,
  fully trimmed baseline first, then gutter-preserving variants, capped at
  `CANDIDATE_CAP` = 256 strings).

The parser gate, shell UI, Enter path and executor wiring are deliberately not
here: `core` cannot run fish or anything else, and the parser check still lives
in the Python prototype and M1 shell. `brash` therefore remains a probe that
only answers `-c exit` and `--version`; nothing in the executable consumes
`core` yet.

## Exact commands

```sh
export PATH="$HOME/.blood/bin:$PATH"
# The workspace pins Blood 0.0.22. If the local `blood` default is newer (this
# host moved to 0.0.23 during the night run), set BLOOD_TOOLCHAIN=0.0.22.
export BLOOD_TOOLCHAIN=0.0.22

scripts/vendor-blood-pkgs --check
blood check
blood test
blood build brash.main -o ./brash
./brash -c exit

mkdir -p build
blood build ptybench.main -o build/ptybench

python3 tools/repair-prototype.py \
  fixtures/paste/fx-oc-80.txt fixtures/paste/fx-cx-hard-80.txt \
  fixtures/paste/fx-ls.txt fixtures/paste/fx-two-cmds.txt \
  fixtures/paste/fx-oc-live.txt fixtures/paste/fx-cx-live.txt \
  fixtures/paste/fx-cc-live.txt
test -s fixtures/paste/fx-cc-truncated.txt

python3 tools/paste-gauntlet.py --self-test
python3 tools/paste-gauntlet.py --gate
python3 tools/paste-gauntlet.py --baseline-check   # historical G0 proof only
python3 tools/paste-gauntlet-tests.py

python3 tools/paste-gauntlet-selections.py --self-test
python3 tools/paste-gauntlet-selections.py --gate
python3 tools/paste-gauntlet-selections-tests.py

bbench -w 3 -r 30 --no-verify --json bench/baselines/startup.json \
  -n fish-bare 'fish --no-config -c exit' \
  -n fish-config 'fish -c exit' \
  -n brash './brash -c exit' \
  -n dash 'dash -c exit'
build/ptybench --runs 30 > bench/baselines/interactive.jsonl

scripts/gate --plain
```

`--no-verify` applies only to stdout-hash parity: the configured fish prints
pywal OSC sequences to stdout, so cross-group stdout equality is not a meaningful
timing gate. Exit codes are still checked per group, and the probe itself repeats
`./brash -c exit` through the gate.

`--gate` exits 0 only when all 51 gauntlet checks pass. `--self-test` verifies
only harness integrity and verdict sensitivity, so it stays green for any
subject. `--baseline-check` is the historical G0 proof: it reproduces the frozen
26/51 score of prototype `b9e433b`/`fa52bf9` and reports a stale subject digest
after an accepted fix. It is not part of `scripts/gate`.

`paste-gauntlet-selections.py --gate` exits 0 only when all 35 recorded
selections keep their exact `raw`, demand review when due, and expose the
recorded `original` among the candidates. Its `--self-test` verifies the bundle
checksums and the scorer's own verdict logic without loading the subject; the
pass count is always live, never a stored baseline. The two scorers are
independent on purpose: the 51-check gauntlet scores boundary behavior, while the
selection scorer scores reachability over the replay corpus.

After the `core` port and G10 Blood parity, `blood test` runs 1036 tests (29 of
them in `core/repair_tests.blood`), and `blood check` covers the new member. The
Blood core now mirrors the prototype's `normalize_rows(raw, gutter)`, `GUTTER` =
2 gutter-preserving row set and 256-candidate cap, so all 35 selection originals
are reachable there too. The joiner's 51-check evidence still comes from the
Python prototype: `tools/paste-gauntlet.py --gate` scores
`tools/repair-prototype.py`, not `core/repair.blood`, and no Blood gate exists
yet; the 35-selection scorer likewise scores the Python subject.

When `bbench` is not on `PATH`, the gate builds `bbench.main` from the same pinned
object in an isolated checkout under `/tmp/opencode/brash-gate-bbench-<pin>`:
it archives `apps/bbench`, `pkg/binfmt` and `std`, writes a temporary
`workspace.blood` (toolchain `0.0.22`, members `std`, `apps/bbench`,
`pkg/binfmt`), builds once, and reuses the binary. `/tmp/opencode/blood` is only
read through `git archive`.

## Gate stages

`scripts/gate` stops at the first failure and exits 1; usage errors exit 2.
Progress and captured command output go to stderr, verdict lines to stdout.
Stages: vendor bytes, probe repeat (`blood check`, `blood test`, build, run),
PTY build, paste (gauntlet `--self-test` and `--gate`, selection scorer
`--self-test` and `--gate`, then seven PASS lines, two distinct control
commands, non-empty truncated fixture), startup benchmark, interactive
benchmark, and baseline validation plus install. Validation runs
before any copy, so a failed run leaves the prior `bench/baselines/` files
untouched. `--plain` is ASCII-only; `--details` echoes each stage's captured
output.
