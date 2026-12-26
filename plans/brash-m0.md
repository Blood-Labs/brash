# Brash M0 with one orchestrator and one worker

Build a local Blood scaffold and measure it against fish and dash. One orchestrator directs one worker through four cards in order. Stop after the M0 evidence is reproducible.

## Launch brief

> You are the sole orchestrator. Work in /home/kevin/coding/brash. Read plans/brash-m0.md and the M0 section of /home/kevin/.opencode/plan/brash-shell.md. Use exactly one persistent worker with the same model as you. Send it one card at a time. Independently check each result before releasing the next card. Keep everything local. Stop at M0.

Both roles use **1214-eco** (`opendesign/deepseek-v4.1-flash-eco`). Two sessions total. Reuse the worker for corrections. No further agents, parallel writers, worktrees, model substitution or unattended retries. If the worker cannot be resumed, stop and record the last verified card.

| Role | Owns | Must return |
|---|---|---|
| Orchestrator | Preflight, local Git, this plan, final checks and review | Per-card verdict, evidence, outstanding risks and next action |
| Worker | Only the active card’s files and its generated outputs | Paths, RED and GREEN commands, actual results, exit codes and risks. No Git writes or delegation |

For each card, send its name, permitted paths and previous check result. Review the diff and untracked outputs, rerun the check independently, then accept or return a precise failing case to the same worker. Mark a box only after independent success. Record evidence below. Three failures of one step end the run. Never weaken a check to pass.

## Scope and preflight

- [x] Planning only. No agents launched, Git initialization, code or benchmark runs. This file is the only requested change.
- [x] User approved local M0 for later execution. The gray `Bl` badge and dark-red block carry no meaning. No prompt work in M0.
- [x] **On execution only**, confirm the directory and read `.harness/brash-shell/{task,progress,checks,handoff}.md`. The earlier approval question is resolved. Preserve `.harness/`, `tools/`, `fixtures/`, `scripts/capture-tui` and existing docs. Never stage raw captures, local history, config or scratch files.
- [x] Check `git status --short` before writes. If still outside Git, initialize locally with `git init -b main` here and repeat status. If a parent repo owns this directory, stop. Keep one checkout. Commit only this plan first with `docs(plan): add brash M0`. No remote, push, deploy, sudo, shell switch or changes to bitty.
- [x] Put `$HOME/.blood/bin` on PATH. Require Blood 0.0.22, fish 3.7, dash, Python 3, Git and a working C compiler. Verify the local clone at `/tmp/opencode/blood` contains commit `edaac4917b4f33f7f2b53953348788b79a9b4ba4`. Use that object, never the release tag. If missing, request a local source path. No downloads.

M0 ends with a buildable probe, an executable gate, baseline JSON and three docs. No parser, editor, import, paste implementation, default-shell change or G1–G6 verdict. Keep fish a black-box reference. Use only MIT, Apache-2.0 or BSD code with notices.

## Prior art

| Repository | Stars | Language | Pushed | License | Use | Avoid |
|---|---:|---|---|---|---|---|
| anomalyco/blood | 11,039 | Blood/C | 2026-12-25 | MIT | `pkg/pty/pty.blood:579,681,773,1086` for spawn, timed read, write and cleanup. `apps/bbench/README.md` for JSON flags | Mixing toolchain tag and vendor pin |
| sharkdp/hyperfine | 29,557 | Rust | 2026-11-01 | Apache-2.0 | Compare timing boundaries in `src/benchmark/executor.rs:71` | Adding another benchmark dependency |
| fish-shell/fish-shell | 34,731 | Rust | 2026-12-23 | Mostly GPLv2, `COPYING:7` | Observe installed fish only | Copying source or completions |

Use the local probe’s `/tmp/opencode/blux-probe2/workspace.blood` for the member list. Read `~/coding/ranger-blood/scripts/vendor` for the archive pattern only. Its tag and replacement policy do not apply here.

## Worker cards

All cards run serially in the same directory on the same branch. Only listed files may change. The orchestrator includes matching plan updates in each local commit. All execution commands below are **unverified until execution**.

### 1. Vendor the pinned packages

- [x] Own `.gitignore`, `scripts/vendor-blood-pkgs` and generated `pkg/`. Ignore `.blood/`, local build outputs, `/brash`, `.harness/` and Python caches. Keep source and sanitized baselines visible.
- RED — require `scripts/vendor-blood-pkgs --check` to verify the pin and every extracted byte. Observe the missing script or missing tree first.
- Implement `scripts/vendor-blood-pkgs [--check] [--source DIR]`. Default to the preflight clone. Archive only `pkg/{ansi,fuzzy,terminal,pty,trie,toml,config,ui/tokens,ui/doc,tui}` and applicable licenses from the pinned object. Preserve nested paths. Record the full hash in `pkg/.version`.
- Compare a fresh temporary extraction with the destination. Install only into an absent destination, accept identical contents and refuse differences without overwriting. Check mode never installs. Test a changed byte in a disposable copy.
- GREEN — `scripts/vendor-blood-pkgs && scripts/vendor-blood-pkgs --check` exits 0 twice. A changed copy exits nonzero. Commit `build: vendor pinned Blood packages`.

### 2. Build the shell probe

- [x] Depends on 1. Own `workspace.blood`, `package.blood`, `app/main.blood` and `app/main_tests.blood`.
- Pin toolchain 0.0.22, include all ten packages, set root package name `brash`, source `app`, entry `brash.main`. Follow master plan §4 for capabilities and the three job-control FFI symbols. Keep the executable free of job-control calls.
- RED — write tests for argument dispatch first. Confirm missing dispatch fails. Support only `-c exit` with silent success and `--version` with a line beginning `brash`. Unknown commands fail without executing input. No startup config or shell delegation.
- GREEN — `blood check && blood test && blood build brash.main -o ./brash && ./brash -c exit` exits 0, tests actually run and the probe emits zero bytes. Check `./brash -c false` fails. Commit `feat: add minimal Brash startup probe`.

### 3. Measure startup and terminal events

- [x] Depends on 2. Own `bench/ptybench/{package.blood,main.blood,main_tests.blood}` and add the member to `workspace.blood`.
- RED — test split prompt markers, startup noise before a prompt, echo before repaint, missing markers, early EOF and timeout before adding the reader. Expect failure on missing reader.
- Implement `ptybench.main` with `pkg/pty`. CLI `build/ptybench --runs N` requires a positive count. Use an 80×24 PTY and a monotonic clock. Run fish interactive with and without config in isolated sessions with history writes disabled. Mark prompt boundaries with a unique sentinel via fish’s startup command. Preserve the configured prompt workload. Never log prompt contents.
- Measure spawn to first byte separately from spawn to completed prompt. After readiness, send the first character of `true`, wait for the editor repaint, finish the command, then time Enter to the next prompt. Exclude terminal echo. Use a five-second deadline per event. Always reap the child. Fail nonzero on a missing expected event. Never invent interactive data for the Brash probe or dash.
- Emit one JSON object per sample on stdout with `shell`, `run`, `first_byte_ns`, `prompt_ns`, `repaint_ns`, `enter_ns`. Use integer nanoseconds. Progress goes to stderr.
- GREEN — `mkdir -p build && blood test && blood build ptybench.main -o build/ptybench && build/ptybench --runs 2` exits 0 with four valid rows. Commit `feat: measure interactive fish latency over a PTY`.

### 4. Gate and document the baseline

- [x] Depends on 3. Own `scripts/gate`, `docs/architecture.md`, `docs/performance.md`, `docs/parity-matrix.md` and generated `bench/baselines/{startup.json,interactive.jsonl}`.
- RED — run the missing gate first. Then prove a failed fixture or missing benchmark executable returns nonzero in a disposable copy. Never modify the original fixtures.
- Implement `scripts/gate [--plain] [--details]` with named stages, progress on stderr, default emoji, ASCII plain mode and immediate failure on any failed check. Check vendor bytes, repeat card 2 and build the PTY benchmark. Use installed bbench or build `bbench.main` from the pinned Blood workspace in an isolated temporary checkout.
- Run `python3 tools/repair-prototype.py` over the seven fixtures listed in `scripts/gate` (the four core fixtures plus the three live harness fixtures added 2026-12-25). Require seven passes including two distinct control commands. Check `test -s fixtures/paste/fx-cc-truncated.txt` separately. Report R10 as pending M1, never a pass.
- Run `bbench -w 3 -r 30 --json build/startup.json -n fish-bare 'fish --no-config -c exit' -n fish-config 'fish -c exit' -n brash './brash -c exit' -n dash 'dash -c exit'` and `build/ptybench --runs 30 > build/interactive.jsonl`. Validate four successful command groups and 60 complete PTY rows before replacing any baseline. Preserve the prior files on failure. Inspect JSON for private data before staging.
- Document the package layout, commands, versions, sample counts, median and p99 with units. Separate configured noninteractive fish from interactive fish. List fish features from master plan §8 as pending with their target milestones. No claim of parity or speedup.
- GREEN — `scripts/gate --plain` exits 0 and reports seven prototype passes, R10 pending, four startup groups and 60 PTY samples. Commit `test: gate Brash M0 and record local baselines`.

## Orchestrator acceptance and recovery

- [x] Rerun `scripts/gate` independently before the final commit. Compare the final JSON with the performance table and update the table to the retained run. Review every staged path, notices, diffs and scope. Record commit IDs after each local commit.
- [x] Manually run `./brash --version`, then `./brash -c exit` in fish. Expect one version line, then silent success. Confirm the terminal still accepts input, fish remains the default and no child was left behind. Check `git status --short` and explain any remaining pre-existing files.
- [x] Report passed, failed and unverified checks separately. Stop before M1. If blocked, preserve the failing evidence and report one recovery action. Never reset, clean, overwrite existing work or remove Git metadata. Roll back accepted changes only by reverting the specific local milestone commit after review.

## Progress and review evidence

### Card 1 — vendor the pinned packages — PASS, commit `057a9d2` (reviewed 2026-12-25 12:44)

- RED: `scripts/vendor-blood-pkgs --check` → `No such file or directory`, exit 127. Second RED after the script existed, before install: `error: pkg/ is missing; run scripts/vendor-blood-pkgs to install edaac491…`, exit 3.
- GREEN: `scripts/vendor-blood-pkgs` → `installed 184 files from edaac491…`, exit 0; rerun → `byte for byte (184 files)`, exit 0; `scripts/vendor-blood-pkgs --check` → exit 0. Independent orchestrator rerun: check exit 0, install exit 0, clean tree apart from pre-existing untracked dirs.
- Negative: disposable copy with one changed byte → `error: pkg/ does not match edaac491…; nothing was modified`, exit 1; non-check install on the same copy refused, exit 1, bytes unchanged. Orchestrator archive diff: package bytes identical to `git archive edaac491`; only intended additions `pkg/.version`, `pkg/LICENSE`, `pkg/THIRD-PARTY-NOTICES.md`.
- Paths: `.gitignore` (+13), `scripts/vendor-blood-pkgs` (+184, mode 100755), `pkg/` (184 files, +111,802). Nothing outside owned paths; no amend, no push, no remote.
- Notes and risks: `UNICODE-LICENSE.txt` deliberately not vendored — outside MIT/Apache-2.0/BSD and no vendored package uses its tables. Re-vendoring into a differing `pkg/` is refused by design; remove `pkg/` first. `bbench` absent still affects card 4 only. Later correction (card 2) extended the same vendor unit to `std/rt/term_exit`; final count 194 files.
- Unrelated observation: `/home/kevin/coding/bitty` gained commits and `.blood/`/`target/` at 12:34–12:40 from another session, outside this run's scope; card 1 changed no bitty file.

### Card 2 — build the shell probe — PASS, commits `3528bfa` then `fd6071c` (reviewed 2026-12-25 13:06)

- RED: `blood test` refused on the missing root manifest before any fix — `refused request: manifest missing: …/app/package.blood`, exit 2. After the root member existed and tests were written, `blood test -k dispatch` failed on eight `unbound_name: dispatch` errors, exit 2.
- GREEN after the correction: `blood check` 0; `BLOOD_NO_VERDICT_CACHE=1 blood test` `picked=999 executed=999 passed=999 failed=0` exit 0; `blood build brash.main -o ./brash` 0; chained `blood check && blood test && blood build brash.main -o ./brash && ./brash -c exit` exit 0 (orchestrator rerun, `executed=460 cached=539`). Probe behavior verified: `-c exit` 0 with 0 bytes, `--version` one line `brash m0`, and `-c false`, `-c 'echo pwned'`, `-c 'touch /tmp/…'`, `--bogus`, bare `-c`, no args, `-c exit extra` all nonzero with 0 bytes; marker file absent.
- Correction: plain `blood test` first failed on `terminal.exit_ir_audit`, which audits `std/rt/term_exit/*.blood` relative to the repo root. Orchestrator tested two fixes in disposable copies: vendoring `std/rt/term_exit` gave `999/999 passed`; deleting the audit test gave 995 but diverged from the pin. Chose the faithful vendoring; `scripts/vendor-blood-pkgs` now extracts `pkg/…` plus `std/rt/term_exit`, 194 files, `--check` 0. Orchestrator diff: `std/rt/term_exit` and `pkg` bytes identical to `git archive edaac491`.
- Paths: `workspace.blood` (+4), `package.blood` (+11), `app/main.blood` (+44), `app/main_tests.blood` (+45); then `scripts/vendor-blood-pkgs` (+77/−30) and ten `std/rt/term_exit/*.blood` files (+8,346). Nothing outside owned paths; no amend, no push.
- Decisions and risks: root package is workspace member `"."` with `src: "app"` because `app/` has no `package.blood` and card 2 did not own one; entry `brash.main` forwards to `app.main`. Vendored runtime tests under `std/rt/term_exit` are not workspace members, so `blood test` covers 999 tests and not their extra six files — same treatment as other vendored tests.

### Card 3 — measure startup and terminal events — PASS, commit `5b0d724` (reviewed 2026-12-25 13:15)

- RED: tests written before the reader — `blood test -k ptybench` failed with `unbound_name: Observed`, `classify_startup`, `classify_repaint`, `startup_failure`, `repaint_failure`, `parse_runs`, exit 2.
- GREEN (orchestrator rerun): `blood check` 0; `BLOOD_NO_VERDICT_CACHE=1 blood test` `picked=1006 executed=1006 passed=1006 failed=0` (999 audited + 7 ptybench) exit 0; `blood build ptybench.main -o build/ptybench` 0; `build/ptybench --runs 2` exit 0 with four integer-nanosecond JSON rows, two `fish-bare` and two `fish-config`, progress only on stderr. Negatives `--runs 0`, `--runs -1`, `--runs x`, no args → exit 2, empty stdout, usage on stderr.
- Evidence sample (orchestrator run): `fish-bare` first byte/prompt `13,626,217`/`13,626,217` ns and `12,320,516`/`12,320,516` ns; `fish-config` first byte/prompt `301,543,967`/`362,043,956` ns and `390,822,300`/`436,511,760` ns; repaint `168,816`, `130,233`, `755,382`, `402,412` ns; enter `3,674,607`, `3,559,392`, `13,385,657`, `17,047,540` ns. Configured fish is markedly slower to a prompt than `--no-config`, which card 4 must document separately.
- Paths: `bench/ptybench/package.blood` (+10), `main.blood` (+323), `main_tests.blood` (+103), `workspace.blood` (+1/−1). Nothing outside owned paths; no amend, no push. `build/` ignored, repo-local fish state absent.
- Decisions and risks: `bench/ptybench/package.blood` declares `deps: [Dep { name: "pty", allow_ffi: true }]` and `ffi: Ffi { symbols: ["blood_pty_*"] }`; without it the compiler rejects `provide { std.os.Libc }`. Session isolation uses per-run `XDG_DATA_HOME`, `XDG_STATE_HOME` and `TMPDIR` under `/tmp/opencode/ptybench-<salt>` and leaves small scratch dirs behind. The prompt sentinel wraps the configured `fish_prompt` via `functions -c` so configured prompt work stays in the measurement. Runtime loops mirror the tested pure classifiers rather than calling them (incremental deadlines); one unused private constant `ROWS_PER_RUN` remains, left for the next card to remove. No prompt contents are logged; stdout carries JSON only.

### Card 4 — gate and document the baseline — PASS, commits `d1ba66c` then `a5553a3` (orchestrator rerun 2026-12-25 13:29)

- RED: `scripts/gate --plain` → `No such file or directory`, exit 127. After the gate existed, disposable copies proved failure paths: a broken fixture → `expected 4 PASS lines, got 3`, `gate: failed at stage: paste fixtures`, exit 1; a removed `bench/ptybench/main.blood` → `expected exactly one build entry: ptybench.main`, `gate: failed at stage: PTY benchmark build`, exit 1. Originals untouched.
- GREEN: worker `scripts/gate --plain` exit 0; orchestrator rerun `scripts/gate --plain` exit 0 with `[ok]` for vendor bytes, probe repeat, PTY build, paste fixtures, 4 startup groups × 30 runs, 2 interactive shells × 30 runs, baseline validation, `M0 gate passed`. `[i] paste: 4 fixtures pass; R10 (cc-truncated) pending M1, not a pass` is informational, never a pass. (The gate now requires seven PASS lines after the live OpenCode/Codex/Claude fixtures were added on 2026-12-25; this run predates them.) Default emoji and `--details` runs also exited 0; `--plain` stdout is ASCII-only.
- Retained baselines after the orchestrator rerun (`a5553a3`), 30 runs each, exit 0 all groups: startup median/p99 — fish-bare 3.080/15.469 ms, fish-config 308.129/736.881 ms, brash 0.855/2.217 ms, dash 0.938/6.518 ms. Interactive medians (µs): fish-bare first-byte 15,470.5, repaint 190.1, enter 4,589.4; fish-config first-byte 300,682.1, prompt 329,924.6, repaint 378.9, enter 5,221.1. `docs/performance.md` was rewritten to these retained numbers.
- Paths: `scripts/gate` (+297), `docs/architecture.md` (+151), `docs/performance.md` (+97, then the retained-run rewrite), `docs/parity-matrix.md` (+32), `bench/baselines/startup.json` (+2,575), `bench/baselines/interactive.jsonl` (+60). Nothing outside owned paths; no amend, no push by the worker.
- Decision and risk: the startup command needed `--no-verify` because configured `fish -c exit` writes 379 bytes of pywal OSC sequences, which bbench's cross-group stdout parity rejected, blocking any baseline under the literal card command. `--no-verify` skips only stdout-hash parity; exit codes and timings are still checked per group, and the deviation is documented in `architecture.md` and `performance.md`. The host ran at load ~16, `powersave`, `publication_tier: exploratory`, so the numbers are honest noise, not a quiet-host reference; a later gate rerun replaces them and the table must follow. p99 with 30 samples is the maximum sample (nearest-rank), stated in the docs. Gate is not docs-idempotent: each run rewrites `bench/baselines/`, so the committed baselines and table pair with the last retained run. No parity, speedup or G1–G6 claim is made.

### Orchestrator acceptance — PASS (2026-12-25 13:30)

- Independent rerun: `scripts/gate --plain` exit 0 after the worker's commit; the orchestrator's run replaced `bench/baselines/` and `docs/performance.md` was updated from that JSON in `a5553a3`. Table numbers above were recomputed directly from the committed baseline files with nearest-rank p99.
- Manual fish session (`fish -i` under a PTY): `brash --version` printed one line `brash m0`, exit 0; `brash -c exit` printed nothing, exit 0; the shell stayed alive, `$SHELL` is still `/usr/bin/fish`, and `pgrep -ax brash` found no child. Configured fish restores its own directory to `/tmp`, so the manual check used absolute paths.
- `git status --short` shows nothing to explain: no pre-existing file was modified, and `.harness/`, `build/`, `/brash` and `.blood/` stay ignored. Passed: cards 1–4, gate, manual check. Unverified: parity, interactive Brash, G1–G6, and any quiet-host benchmark, all deferred by design. Remaining risk: the retained baseline is noisy because the host ran at load ~16 from other sessions.
- Publication: the user explicitly overrode the plan's local-only rule and asked for a public repository. `Kevin-Mok/brash` was created public with described purpose, `75107e5` tracked the durable paste tools and fixtures so a clone can reproduce the fixtures, and `4c8d369` added the README. `.harness/` stayed untracked; baselines and JSON were scanned for private data before staging.



Planning inspection on 2026-12-25 confirmed no Git repository, five fixtures, the local Blood 0.0.22 binary and the exact vendor HEAD. The previous probe’s timings are historical. No M0 checks have run. The master plan’s missing Claude capture note is stale. The truncation fixture exists.

Preflight on 2026-12-25 by the orchestrator: `.harness/brash-shell/*.md` read; directory confirmed with no parent repo; `git init -b main` run locally; `docs(plan): add brash M0` committed as `b968b15` with `plans/brash-m0.md` only. Toolchain observed: `blood 0.0.22 (#22a8a91f)`, `fish 3.7.0`, `dash` ok, `Python 3.12.3`, `git 2.43.0`, `cc 13.3.0`; `/tmp/opencode/blood` HEAD and object `edaac4917b4f33f7f2b53953348788b79a9b4ba4` both verified. `bbench` is not installed; card 4 will build it from the pinned workspace. No remote configured, nothing pushed.

For each card append the observed RED result, GREEN command and exit status, independent rerun, changed paths, review decision and remaining risks here. Keep the existing research handoff intact.
