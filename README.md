# Brash

**A fish-compatible interactive shell written in Blood, built around the one job a terminal paste needs: turn a wrapped AI transcript into one command you can actually run.**

[Plan](plans/brash-m0.md) · [Architecture](docs/architecture.md) · [Parity matrix](docs/parity-matrix.md) · [Measured baselines](docs/performance.md) · [Paste repair review](docs/11-brash-paste-diagnostic.md)

![Three rows of a command pasted from an AI terminal, gutter-indented, shown beside the one joined command the repair rules produce](assets/social-preview.png)

*Composed from the tracked fixture `fixtures/paste/fx-oc-80.txt` and the repair prototype's real output. There is no screenshot of the shell in the repository.*

Copying a command out of an AI terminal usually means hand-repairing wrapped lines, box gutters and lost spaces before it runs. Brash validates that paste against a real parser and hands back one correct command, while keeping the fish grammar and the features you already rely on. It is also a small native shell that can be audited: Blood, no Python at runtime, pinned packages, byte-checked vendor tree.

The name is aesthetic: the grammar is fish, the attitude is bash. fish 3.7 stays a black-box reference; its GPL source and completions are never vendored.

## What exists today

| Try it | What happens |
|---|---|
| `./brash` | Interactive loop: raw-mode keys, fish-style `user@host short-path>` prompt, line editing, resize repaint. Ctrl-C clears the line, Ctrl-D exits on an empty line, incomplete input continues on the next line, and the terminal is restored on every structured exit. |
| `./brash -c 'echo hello'` | Runs one script through the parser and builtins without loading your startup files. |
| `./brash --load-config -c '...'` | Same, but reads the fish startup files first. Plain `-c` stays side-effect free so tests never touch live configuration. |
| `./brash script.brash arg1` | Runs a script file, with the remaining words as `$argv`. |
| `./brash --version` | Prints one line in fish's shape: `brash, version m0`. |
| Any other argument | Refused with a nonzero exit and nothing executed. |

The interactive shell today is the `lang/` parser plus the `shell/` builtins: `cd`, `pwd`, `set`, `echo`, `printf`, `count`, `contains`, `source`, `eval`, `exec`, `command`, `builtin`, `type`, `functions`, `status`, `read`, `random`, `time`, `ulimit`, `umask`, `string`, and `exit`. Job control goes through the C shim in `shell/job.c` (`spawn`, `wait`, `foreground`, `signal`, `term_raw`, `term_restore`). Startup configuration follows fish's order: universal variables, then `~/.config/brash/config.brash` if it exists, otherwise `~/.config/fish/conf.d/*.fish` in name order and `config.fish`. Fish's directories are read, never written; `set -U` changes land in `~/.local/share/brash/universal`.

## Tech stack

| Layer | Evidence in this repo | Why chosen |
|---|---|---|
| Blood 0.0.25 | `workspace.blood` pins `toolchain: "0.0.25"` | A small native language with compile-time configuration keeps the startup path short and the shell auditable. |
| Vendored Blood packages | `scripts/vendor-blood-pkgs`, `pkg/` | Terminal decoding, fuzzy history, PTY, TOML config and UI tokens are already tested upstream; the pinned revisions in `pkg/.version` include the ownership fix for the trie iterator. |
| Byte-level vendor pin | `scripts/vendor-blood-pkgs --check` | Extracts the pinned object to a temporary tree and compares path, mode and sha256 per file, so drift fails instead of silently changing the build. |
| `pkg/pty` | `bench/ptybench/main.blood` | Deadline-bounded reads and reliable child reaping instead of a hand-rolled fork/read loop. |
| fish 3.7 as oracle | `bench/ptybench` runs `fish --no-config` and configured fish | Reference behaviour, not source to copy. |
| Python fixtures and prototype | `tools/repair-prototype.py`, `fixtures/paste/` | Paste repair is specified as fixtures first, so the rules are proven before the shell implements them. |

## Build and test

Prerequisites: the pinned Blood toolchain, a C compiler for the PTY and job-control shims, `git` and `python3`.

```bash
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_TOOLCHAIN=0.0.25        # keep the pinned compiler if yours is newer

scripts/vendor-blood-pkgs --check      # verify vendored bytes, never installs
blood check                           # type/effect check
blood test                            # workspace tests, including vendored suites
blood build brash.main -o ./brash     # shell binary
./brash -c exit                       # silent success, exit 0
./brash --version                     # brash, version m0
```

A newer local `blood` refuses the workspace pin until `BLOOD_TOOLCHAIN=0.0.25` selects the pinned checkout.

```bash
scripts/gate
```

The M0 gate runs vendored bytes, probe repeat, version parity, the PTY benchmark build, both paste gauntlets plus the repair fixtures, a four-group startup benchmark, a two-shell interactive benchmark, then baseline validation. It exits 0 only when every stage passes and stops at the first failure; `--plain` swaps emoji markers for ASCII, `--details` echoes stage output.

## Paste repair

The prototype runs one join rule over real captures: strip fences, prompt markers, trailing row padding and the gutter indent, then decide each line break — join with a space when the next line cannot start a command, join with no space when the break sits inside a token, split when the next line starts a known command. Commands stay newline-separated and must pass `fish --no-execute`; a `…` truncation warns and stays raw.

```bash
python3 tools/repair-prototype.py fixtures/paste/fx-oc-80.txt fixtures/paste/fx-cx-hard-80.txt \
    fixtures/paste/fx-ls.txt fixtures/paste/fx-two-cmds.txt fixtures/paste/fx-oc-live.txt \
    fixtures/paste/fx-cx-live.txt fixtures/paste/fx-cc-live.txt
```

Each fixture prints `PASS`, `FAIL` or `WARN` with the repaired commands and a `fish -n` result. `--stdin` prints repaired text for a clipboard probe. The same contract now has a pure Blood port in `core/repair.blood`, which the night run scored at 51/51 gauntlet checks and 35/35 replay selections (`plans/brash-paste-night.md`). The interactive shell does not call it yet; there is no paste-repair surface in the REPL.

## Measure interactive latency

```bash
mkdir -p build
blood build ptybench.main -o build/ptybench
build/ptybench --runs 2
```

`--runs N` requires a positive count. Each run spawns `fish --no-config` and configured `fish` in an isolated 80×24 PTY with history redirected to a temporary directory. One JSON object per sample goes to stdout; progress goes to stderr:

```json
{"shell":"fish-bare","run":1,"first_byte_ns":13626217,"prompt_ns":13626217,"repaint_ns":168816,"enter_ns":3674607}
```

`first_byte_ns` and `prompt_ns` are measured from spawn separately. `repaint_ns` covers the first character of `true` through the editor repaint, excluding terminal echo. `enter_ns` runs from Enter to the next completed prompt. Every event has a five-second deadline, the child is always reaped, and a missing expected event exits nonzero. Prompt contents are never logged.

Recorded on 2026-12-26 at 1-minute load 17.37: probe start `./brash -c exit` measured 0.798 ms median / 2.379 ms p99, against `fish --no-config -c exit` at 3.029 / 5.865 and `dash -c exit` at 0.828 / 2.369. Configured `fish -c exit` measured 293.450 ms because pywal prints OSC sequences at startup. These are process starts, not interactive parity, and the run is marked exploratory.

## Directory listings

Run `scripts/check-listings` after building the probe, with `bls` and `lsd` on PATH. It checks rejection of interactive commands, then runs both external tools against the same fixture. M0 never launches either tool. [`fixtures/listing.json`](fixtures/listing.json) defines the M1 interactive behaviour; M2 will import the listed fish abbreviations. Neither path exists yet.

## More checks

| Command | What it does |
|---|---|
| `scripts/e2e` | Checks that `brash --version` and `fish --version` share the `<name>, version <token>` shape. |
| `scripts/check-config` | Runs fish inside `bwrap` so its universal-variable writes stay off the real configuration. |
| `scripts/vendor-blood-pkgs --check` | Verify every vendored byte; never installs or modifies. |

`scripts/vendor-blood-pkgs` flags: `--check` verify only, `--source DIR` read from a local Blood clone instead of `/tmp/opencode/blood`, `-h`/`--help`. Exit codes are `0` success, `2` usage error, `3` missing vendored trees in check mode, and `1` for a mismatch or refused install. Installing happens only when the destination trees are absent; a mismatch is refused without overwriting.

## Honest limits

- `docs/architecture.md` and the [parity matrix](docs/parity-matrix.md) still describe M0, when `brash` was a probe with `-c exit` and `--version`. The REPL, editor, parser and builtins landed after those documents; every parity row is still marked pending. `scripts/gate` also still gates the probe, not the interactive loop.
- No completion, Ctrl-R history search, fish function import, prompt customisation, abbreviation import or paste-repair UI exists.
- Recorded test totals are 1,056 at M0 and 1,036 after the paste port (`plans/brash-paste-night.md`). Neither figure was re-measured for this README, and the count moves with each commit.
- Nothing switches your default shell. The master plan keeps that behind M5 parity gates G1–G6, none of which has a verdict.
- Fish's GPL source and completions stay out of this repository on purpose.

## Roadmap and license

M0 is scaffold and measurement. Later milestones add the prompt with ghost suggestions and paste repair (M1), editing depth and completion (M2), the fish grammar executor with job control (M3), smart paste polish (M4), and parity plus installation (M5). Cards, acceptance checks and RED/GREEN evidence live in [`plans/brash-m0.md`](plans/brash-m0.md).

The vendored Blood sources are MIT, with the Apache-2.0 notice in [`pkg/THIRD-PARTY-NOTICES.md`](pkg/THIRD-PARTY-NOTICES.md) and the MIT text in [`pkg/LICENSE`](pkg/LICENSE). Brash's own source has no license file yet.
