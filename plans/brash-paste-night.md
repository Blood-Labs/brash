# Brash paste gauntlet — night run

Run: 2026-12-25 23:15 EST to 2026-12-26 10:00 EST.
Branch: `night/2026-12-25-paste-gauntlet`.
Orchestrator: current session. Worker model: `opendesign/deepseek-v4.1-flash-eco` (one worktree per card).

## Goal

Turn `tools/repair-prototype.py` from a heuristic command joiner into a safe paste-repair core whose ambiguous boundaries are explicit choices. Fix the four defects from `docs/11-brash-paste-diagnostic.md` first, measured by a frozen gauntlet. Stop before features that need user calls. Port to Blood only after the Python contract and gauntlet are green.

## Frozen baseline

Evidence is tracked in this repo as `docs/11-brash-paste-diagnostic.md` and `brash-paste-replay.zip`.

Known baseline at `b9e433b` / `fa52bf9`:
- Existing 8 fixtures: 7 expected texts pass; `fx-cc-truncated` WARN loses raw marker + final LF.
- Replay audit: 6 identical-copy collision pairs; 35 selections; `--shell fish` passes the audit of the old prototype.
- Prototype defects: no parser gate in `repair()`/`--stdin`; truncation checked too late; assignment/absolute/quoted command recognition wrong; normalization and lexer ignore literal context.

Score must report at least: existing fixture passes (target 7/7 + exact warning raw), new fixture behaviors (target 8/8), collision choices (target 6/6), defect repros (target 4/4), clean soft-copy identity (target 12/12), and total assertions. Every attempt logs before/after metric, tests, verdict (kept/reverted) in `tools/paste-gauntlet-decisions.tsv` (gitignored or explicitly scoped in plan).

## Hill-climb rules

1. Freeze the gauntlet first; do not score with ad hoc commands.
2. One factor per card: change one rule category, measure, keep only if the score improves and every regression gate is green; otherwise revert the change in full and record it.
3. Existing unambiguous fixtures and clean selections must stay green. Ambiguity must produce candidate choices + review, never silent execution.
4. Do not add shell UI beyond the candidate contract; no harness, terminal, or deployment config changes.
5. Same-check cap: 3 failures of one check, then mark BLOCKED and continue independent cards.
6. Every accepted change is committed on the night branch with the gauntlet result in the message; push the night branch after each commit. Never commit `NIGHT_NOTE.md`.

## Card queue (adjust only with evidence)

- **G0** — build frozen gauntlet: extract replay corpus into repo; add `tools/paste-gauntlet.py` scoring current prototype; prove baseline and sensitivity; no prototype behavior change. Done-check: exact command prints baseline and existing 7/8 tests are assertions.
- **G1** — parser gate + exact raw fallback on all entry points (`repair`, `--stdin`, warning paths); invalid candidate returns raw bytes and nonzero/declared reason; truncation check before normalization. Done-check: gauntlet defect cases pass; no regression.
- **G2** — normalization and lexer spans: preserve markers/fences/indentation inside literals; check backslash continuation, comments, quotes; command recognition for `CI=1`, quoted names, absolute paths; one factor at a time.
- **G3** — review contract: `analyze(raw)` returns raw, normalized rows, candidate boundaries with space/none/newline choices, warnings/review reason; `repair()` only suggests/review candidate; collision pairs prove choices include both originals.
- **G4** — fixture/gate/docs integration: update `scripts/gate`, README, architecture, plan §7 and regression tests. Commit only after full gauntlet + Fish parser checks.
- **G5 (stretch)** — port pure repair core to `core/repair.blood` with tests mirroring G3; only if G0–G4 verified and time remains. No UI/executor scope.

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
