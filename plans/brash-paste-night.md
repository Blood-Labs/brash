# Brash paste gauntlet — night run

Run: 2026-12-25 23:15 EST to 2026-12-26 10:00 EST.
Branch: `night/2026-12-25-paste-gauntlet`.
Orchestrator: current session. Worker model: `opendesign/deepseek-v4.1-flash-eco` (one worktree per card).

## Goal

Turn `tools/repair-prototype.py` from a heuristic command joiner into a safe paste-repair core whose ambiguous boundaries are explicit choices. Fix the four defects from `docs/11-brash-paste-diagnostic.md` first, measured by a frozen gauntlet. Stop before features that need user calls. Port to Blood only after the Python contract and gauntlet are green.

## Progress and evidence

Accepted on `night/2026-12-25-paste-gauntlet`; this worktree starts at `81aa4e0`.

| Card | Accepted commit | Gauntlet score |
|---|---|---|
| G0 frozen gauntlet | `b72838e` | 26/51 |
| G1 parser gate + truncation | `41aa1f7` | 30/51 |
| G2 command recognition | `c86fa8c` | 33/51 |
| G3 literal spans (markers, backslash continuations) | `f113d4f` | 35/51 |
| G4 review candidates (`analyze`) | `81aa4e0` | 51/51 |
| G6 pure core port (`core/repair.blood`) | `912403f` | 51/51 (prototype unchanged) + 1026 Blood tests |

Accepted score sequence: 26 → 30 → 33 → 35 → 51. The frozen baseline
(`--baseline-check`) is historical G0 proof only; after these fixes it reports
the pinned subject digest as stale by design. Current commands:

```sh
python3 tools/paste-gauntlet.py --self-test
python3 tools/paste-gauntlet.py --gate
python3 tools/paste-gauntlet-tests.py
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
(51/51), `--self-test` exit 0. Full `scripts/gate --plain` was not run there;
the orchestrator verifies it separately. G8 (toolchain pin default) is in
progress in `night/paste-gauntlet-g8`.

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
- **G8** — toolchain pin robustness: `scripts/gate` and `scripts/e2e` export `BLOOD_TOOLCHAIN="${BLOOD_TOOLCHAIN:-0.0.22}"` before any blood call so the host default 0.0.23 no longer breaks them, while a caller export still wins. No workspace, vendor or logic change. In progress in `night/paste-gauntlet-g8`.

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
