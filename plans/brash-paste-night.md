# Brash paste gauntlet — night run

Run: 2026-12-25 23:15 EST to 2026-12-26 10:00 EST.
Branch: `night/2026-12-25-paste-gauntlet`.
Orchestrator: current session. Worker model: `opendesign/deepseek-v4.1-flash-eco` (one worktree per card).

## Goal

Turn `tools/repair-prototype.py` from a heuristic command joiner into a safe paste-repair core whose ambiguous boundaries are explicit choices. Fix the four defects from `docs/11-brash-paste-diagnostic.md` first, measured by a frozen gauntlet. Stop before features that need user calls. Port to Blood only after the Python contract and gauntlet are green.

## Progress and evidence

Accepted on `night/2026-12-25-paste-gauntlet`; early worktrees started at
`81aa4e0`, and the final wrap worktree starts at `291f077`.

| Card | Accepted commit | Gauntlet score |
|---|---|---|
| G0 frozen gauntlet | `b72838e` | 26/51 |
| G1 parser gate + truncation | `41aa1f7` | 30/51 |
| G2 command recognition | `c86fa8c` | 33/51 |
| G3 literal spans (markers, backslash continuations) | `f113d4f` | 35/51 |
| G4 review candidates (`analyze`) | `81aa4e0` | 51/51 |
| G6 pure core port (`core/repair.blood`) | `912403f` | 51/51 (prototype unchanged) + 1026 Blood tests |
| G8 pinned gate toolchain default | `69a4bd9` | 51/51 (no score change) |
| G9a 35-selection reachability scorer | `71314c2` | 31/35 selections (indentation stripped) |
| G9b indentation-preserving candidates | `d4d368d` | 35/35 selections, 51/51 gauntlet |
| G10 Blood parity for indentation | `6fa02fc` | 35/35 Python + 1036 Blood tests |
| G11 docs and gate integration | `291f077` | 51/51 + 35/35 selections |

Accepted score sequence: 26 → 30 → 33 → 35 → 51. The frozen baseline
(`--baseline-check`) is historical G0 proof only; after these fixes it reports
the pinned subject digest as stale by design. Selection reachability moved 31/35
→ 35/35 in G9b; both scores are live measurements, not stored baselines. Current
commands:

```sh
python3 tools/paste-gauntlet.py --self-test
python3 tools/paste-gauntlet.py --gate
python3 tools/paste-gauntlet-tests.py
python3 tools/paste-gauntlet-selections.py --self-test
python3 tools/paste-gauntlet-selections.py --gate
python3 tools/paste-gauntlet-selections-tests.py
```

G5 docs and gate integration is complete pending merge. G6 (Blood port) is
complete: `core/repair.blood` is a pure, capability-free port of the G4 contract
(`caps: []`, caller-supplied command index, candidate cap 256) with 19 tests
mirroring the fixture, warning, collision and literal evidence. No UI, parser
gate or executor is wired to it, and `brash` still executes nothing beyond
`-c exit`/`--version`. G7 (docs wrap) is accepted complete at `42b8c46`; docs
only, no code or score change. Observed in the G7 worktree at `912403f`:
`blood check` ok, `blood test` 1026 passed / 0 failed (with
`BLOOD_TOOLCHAIN=0.0.22`), `python3 tools/paste-gauntlet.py --gate` PASSES
(51/51), `--self-test` exit 0. Full `scripts/gate --plain` was not run there.

G8 (toolchain pin default) is accepted at `69a4bd9`: `scripts/gate` and
`scripts/e2e` default `BLOOD_TOOLCHAIN` to `0.0.22`, still overridable by the
caller, so the host 0.0.23 default no longer breaks them. G9a added
`tools/paste-gauntlet-selections.py`, an independent scorer over all 35 replay
selections, accepted at `71314c2` with a live 31/35 baseline (`indent`,
`quoted-cont`, `chain`, `block` unreachable). G9b fixed those four with a
gutter = 2 indentation-preserving row set appended after the baseline
candidates, capped at 256, accepted at `d4d368d`: 35/35 selections and the
51/51 gauntlet both green. G10 mirrored the same gutter behavior into the
Blood core and its tests, accepted at `6fa02fc`: `blood check` ok, 1036
workspace tests (29 in the core test file, was 1026), probe build/run unchanged,
Python gauntlet 51/51 and selections 35/35. G11 (docs and gate integration)
is accepted at `291f077`: `scripts/gate` now runs the selection scorer
`--self-test` and `--gate` beside the gauntlet, and `docs/architecture.md`
records the selection tool and its 19-test suite, the gutter = 2 indentation
candidates, and the 1036-test Blood count. Gates remain 51/51 and 35/35; the
test files pass (17 gauntlet tests, 1 expected baseline skip, plus 19 selection
tests). G11 changed no prototype, core, scorer or fixture logic.

The night run is complete at `291f077`. There is still no shell UI, no parser
gate wiring outside the Python prototype, and no executor wiring: `brash`
remains a probe that answers only `-c exit` and `--version`, and nothing in the
executable consumes `core`. `README.md` stays excluded because the main
worktree already had uncommitted edits there. Remaining decisions — whether to
merge the night branch, wire a UI/executor, or extend the Blood gate — require
morning user input.

Full `scripts/gate --plain` evidence is orchestrator-owned and disposable.
At `69a4bd9` with `BLOOD_TOOLCHAIN` unset, every stage passed and printed
`M0 gate passed` (brash median 0.780 ms; 60 interactive samples). The final
night gate at `291f077` with `BLOOD_TOOLCHAIN` unset also passed every stage and
printed `M0 gate passed` (startup medians: fish-bare 2.631 ms, fish-config
274.138 ms, brash 0.727 ms, dash 0.768 ms; 60 interactive samples). Both runs
used disposable worktrees that were removed afterward, leaving the main
checkout untouched; the branch was committed and pushed. Because the final gate
ran in a disposable worktree, it did not regenerate the tracked
`bench/baselines/` files in this branch.

## Frozen baseline

Evidence is tracked in this repo as `docs/11-brash-paste-diagnostic.md` and `brash-paste-replay.zip`.

Known baseline at `b9e433b` / `fa52bf9`:
- Existing 8 fixtures: 7 expected texts pass; `fx-cc-truncated` WARN loses raw marker + final LF.
- Replay audit: 6 identical-copy collision pairs; 35 selections; `--shell fish` passes the audit of the old prototype.
- Prototype defects: no parser gate in `repair()`/`--stdin`; truncation checked too late; assignment/absolute/quoted command recognition wrong; normalization and lexer ignore literal context.

Score must report at least: existing fixture passes (target 7/7 + exact warning raw), new fixture behaviors (target 8/8), collision choices (target 6/6), defect repros (target 4/4), clean soft-copy identity (target 12/12), and total assertions. Every attempt logs before/after metric, tests, verdict (kept/reverted) in `.harness/paste-night/decisions.tsv` (ignored).

## Hill-climb rules

1. Freeze the gauntlet first; do not score with ad hoc commands.
2. One factor per card: change one rule category, measure, keep only if the score improves and every regression gate is green; otherwise revert the change in full and record it.
3. Existing unambiguous fixtures and clean selections must stay green. Ambiguity must produce candidate choices + review, never silent execution.
4. Do not add shell UI beyond the candidate contract; no harness, terminal, or deployment config changes.
5. Same-check cap: 3 failures of one check, then mark BLOCKED and continue independent cards.
6. Every accepted change is committed on the night branch with the gauntlet result in the message; push the night branch after each commit. Never commit `NIGHT_NOTE.md`.

## Card queue (adjust only with evidence)

- **G0** — build frozen gauntlet: extract replay corpus into repo; add `tools/paste-gauntlet.py` scoring current prototype; prove baseline and sensitivity; no prototype behavior change. Done-check: exact command prints baseline and existing 7/8 tests are assertions. Accepted `b72838e`: 26/51.
- **G1** — parser gate + exact raw fallback on all entry points (`repair`, `--stdin`, warning paths); invalid candidate returns raw bytes and nonzero/declared reason; truncation check before normalization. Done-check: gauntlet defect cases pass; no regression. Accepted `41aa1f7`: 30/51.
- **G2** — command recognition: accept fish assignment prefixes (`CI=1`, `CI=`), stop stripping quotes before lookup, and reject absolute paths as command starts. Accepted `c86fa8c`: 33/51.
- **G3** — literal spans: preserve markers and fences inside literals; keep active backslash continuations, comments and quoted newlines; one factor at a time. Accepted `f113d4f`: 35/51.
- **G4** — review contract: `analyze(raw)` returns exact raw, suggested text, warnings, `review`, and candidate boundaries with space/no-space/newline choices; collision pairs prove both originals stay reachable. Accepted `81aa4e0`: 51/51.
- **G5** — docs and gate integration: run gauntlet `--self-test`/`--gate` in `scripts/gate` paste stage, update `docs/architecture.md` contract and commands, and record progress here. Do not touch `README.md` (pre-existing uncommitted edits in the main worktree). Complete pending merge.
- **G6 (stretch)** — port the pure repair core to `core/repair.blood` with tests mirroring G4's review contract; only after G5 merges and time remains. No UI/executor scope. Accepted `912403f`: 19 Blood tests (1026 workspace total), `blood check` ok, gauntlet `--gate` still 51/51, candidate cap 256 and caller-supplied command index preserved. No parser gate, UI or executor wiring.
- **G7** — docs wrap for the accepted Blood core: `docs/architecture.md` gains the `core/` member, pure-core API and toolchain caveat; this plan records G6 and the night run. Docs only. Accepted `42b8c46`.
- **G8** — toolchain pin robustness: `scripts/gate` and `scripts/e2e` export `BLOOD_TOOLCHAIN="${BLOOD_TOOLCHAIN:-0.0.22}"` before any blood call so the host default 0.0.23 no longer breaks them, while a caller export still wins. No workspace, vendor or logic change. Accepted `69a4bd9`; disposable full gate at that commit with env unset passed every stage.
- **G9a** — second independent scorer for the replay corpus: `tools/paste-gauntlet-selections.py` verifies the bundle `SHA256SUMS`, loads the prototype with `runpy`, and scores exact raw, due review and original reachability over all 35 selections; `--gate`, `--json`, and a subject-free `--self-test`. No prototype change. Accepted `71314c2`: 31/35 baseline (`indent`, `quoted-cont`, `chain`, `block` missing), 19 own tests.
- **G9b** — indentation candidates: keep the fully trimmed baseline rows first, then append deduplicated variants from a gutter = 2 row set (strip at most two leading spaces) within `CANDIDATE_CAP` 256. Accepted `d4d368d`: 35/35 reachable, 51/51 gauntlet, fixtures and parser gate unchanged.
- **G10** — Blood parity: mirror `normalize_rows(raw, gutter)` and the bounded `GUTTER` = 2 appended candidate set into `core/repair.blood` with tests for the four indentation selections. Accepted `6fa02fc`: `blood check` ok, 1036 tests total (29 core tests), probe and Python gates unchanged.
- **G11** — docs and gate integration for G9a/G9b/G10: `scripts/gate` runs the selection scorer `--self-test` and `--gate` beside the gauntlet; `docs/architecture.md` documents the new tool, suite, gutter candidates, and 1036-test Blood count; this plan records accepted rows and the disposable full-gate evidence. Gate 51/51 and selections 35/35; tests 17+19 pass. Accepted `291f077`; no prototype, core, scorer or fixture logic changed.

## Verification commands

```sh
python3 /tmp/opencode/brash-review-x/brash-review/audit.py --shell fish
python3 tools/repair-prototype.py fixtures/paste/*.txt
# card 1 will define: python3 tools/paste-gauntlet.py --plain
fish --no-config --no-execute -c "<candidate>"
```

## Risks

- Hill-climb score can overfit `fx-*` fixtures; keep audit's 35 selections and synthetic sweep as hidden checks.
- A single eco worker may drift into UI/Blood; briefs forbid out-of-scope files and one-card worktree.
- Other sessions may touch `README.md` / listing work in this checkout; never stage unrelated dirty files.
- Do not claim safety from Python tests alone; Fish 3.7.0 parser and execution oracle are local, Blood port remains M1.
