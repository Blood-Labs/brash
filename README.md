# Brash

Brash is a fish-compatible interactive shell written in Blood. It exists because copying a command out of an AI terminal session should not mean hand-repairing wrapped lines, box gutters and missing spaces before you can run it. Brash takes that paste, validates it against a real parser, and hands you one correct command, while keeping the fish grammar and quality-of-life features you already rely on.

![Three rows of a command pasted from an AI terminal, gutter-indented, shown beside the one joined command the repair rules produce](assets/social-preview.png)

The name is aesthetic: the grammar is fish, the attitude is bash. If you care about terminal ergonomics, shell startup latency, or a small native shell that can be audited, this repository tracks the work from scaffold to measured baselines.

## Current status

Milestone M0, evidence-first. What exists and is verified:

- a minimal probe, `./brash`, that accepts only `-c exit` (silent success) and `--version`, and rejects every other argument shape without executing it;
- 194 files from the pinned Blood commit `edaac4917b4f33f7f2b53953348788b79a9b4ba4`, re-verifiable byte for byte;
- a PTY benchmark that measures fish startup and interactive repaint latency in integer nanoseconds as JSON;
- 1,056 passing Blood tests, including the vendored package suites.

There is no screenshot of the shell itself, because there is nothing to capture yet: until M1 adds an interactive editor, `brash` is a probe with no rendering surface. The hero image is composed from the tracked fixture `fixtures/paste/fx-oc-80.txt` and the repair prototype's real output, and the transcripts below are real output, not mock-ups.

Every card, acceptance check, RED/GREEN command and review decision lives in [`plans/brash-m0.md`](plans/brash-m0.md). The wider design, decisions D1–D13, milestones M0–M5, gates G1–G6 and paste rules R1–R10 live in the master plan referenced there.

## Tech stack and why chosen

| Layer | Evidence in this repo | Why chosen |
|---|---|---|
| Blood 0.0.22 | `workspace.blood` pins `toolchain: "0.0.22"`; `app/`, `bench/ptybench/` are Blood | A small native language with compile-time configuration keeps the startup path short and the shell auditable. |
| Vendored Blood packages | `scripts/vendor-blood-pkgs`, `pkg/`, `std/rt/term_exit` | Terminal decoding (`ansi`, `terminal`), fuzzy history (`fuzzy`, `trie`), PTY, TOML config, and UI tokens are already engineered and tested upstream; vendoring at one pinned object makes the build reproducible. |
| Byte-level vendor pin | `scripts/vendor-blood-pkgs --check` | The check extracts the pinned object to a temporary tree and compares path, mode and sha256 for every file, so drift fails instead of silently changing the build. |
| `pkg/pty` | `bench/ptybench/main.blood` | Reusing a tested PTY wrapper gives deadline-bounded reads and reliable child reaping instead of a hand-rolled fork/read loop. |
| fish 3.7 as a black-box oracle | `bench/ptybench` runs `fish --no-config` and configured `fish` | Fish is the reference behavior, not a source to copy: GPL-2.0 code and completions stay out of this repository. |
| Python fixtures and prototype | `tools/repair-prototype.py`, `tools/capture.py`, `fixtures/paste/` | Paste repair is specified as fixtures first; a Python prototype proves the rules before the shell implements them, and the capture tool reproduces fixture evidence headlessly. |
| Bash gate and vendor wrappers | `scripts/vendor-blood-pkgs` | Thin, testable wrappers with `--help`, plain errors and distinct exit codes keep CI and manual runs identical. |

## Build and test

Prerequisites: the pinned Blood toolchain (`blood 0.0.22`), a C compiler for the vendored PTY binding, `git` and `python3`.

```bash
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_TOOLCHAIN=0.0.22        # keep the pinned compiler if yours is newer

scripts/vendor-blood-pkgs --check      # verify vendored bytes, never installs
blood check                           # type/effect check
blood test                            # 1,056 tests
blood build brash.main -o ./brash     # probe binary
./brash -c exit                       # silent success, exit 0
./brash --version                     # one line: brash, version m0
```

The workspace pins Blood 0.0.22, so a newer local `blood` refuses the pin until `BLOOD_TOOLCHAIN=0.0.22` selects the pinned checkout. With that variable set, `blood check`, `blood test` (1,056 passed, 0 failed) and both builds below run clean.

`scripts/gate` runs the whole M0 gate in order: vendored bytes, probe repeat, version parity, PTY benchmark build, paste fixtures, startup and interactive benchmarks, then baseline validation. It exits 0 only when every stage passes and stops at the first failure. `scripts/e2e` checks that `brash --version` and `fish --version` share the `<name>, version <token>` shape.

`scripts/vendor-blood-pkgs` flags:

| Flag | Effect |
|---|---|
| `--check` | Verify the pin and every extracted byte; never install or modify. |
| `--source DIR` | Read from a local Blood clone instead of the default `/tmp/opencode/blood`. |
| `-h`, `--help` | Show help. |

Exit codes are `0` success, `2` usage error, `3` missing vendored trees in check mode, and `1` for a mismatch or refused install. Installing only happens when the destination trees are absent; a mismatch is refused without overwriting.

## Measure interactive latency

```bash
mkdir -p build
blood build ptybench.main -o build/ptybench
build/ptybench --runs 2
```

`--runs N` requires a positive count. Each run spawns `fish --no-config` and configured `fish` in an isolated 80×24 PTY session with history redirected to a temporary directory. One JSON object per sample goes to stdout; progress goes to stderr:

```json
{"shell":"fish-bare","run":1,"first_byte_ns":13626217,"prompt_ns":13626217,"repaint_ns":168816,"enter_ns":3674607}
```

`first_byte_ns` and `prompt_ns` are measured from spawn separately. `repaint_ns` is set to the first character of `true` and the editor repaint, excluding terminal echo. `enter_ns` is Enter through to the next completed prompt. Every event has a five-second deadline, the child is always reaped, and a missing expected event exits nonzero. Prompt contents are never logged.

## Paste repair fixtures

The repair prototype runs one join rule over real captures instead of guessed
input. It strips fences, prompt markers, trailing row padding and the gutter
indent, then decides each line break: join with a space when the next line
cannot start a command, join with no space when the break sits inside a token
(path, hyphen, `--opt=`), and split when the next line starts a known command.
Commands stay newline-separated and must pass `fish --no-execute`; a `…`
truncation warns and stays raw.

```bash
python3 tools/repair-prototype.py fixtures/paste/fx-oc-80.txt fixtures/paste/fx-cx-hard-80.txt \
    fixtures/paste/fx-ls.txt fixtures/paste/fx-two-cmds.txt fixtures/paste/fx-oc-live.txt \
    fixtures/paste/fx-cx-live.txt fixtures/paste/fx-cc-live.txt
```

Each fixture prints `PASS`, `FAIL` or `WARN` with the repaired commands and a
`fish -n` syntax result. `--stdin` prints the repaired text for a clipboard
probe; otherwise fixture paths are positional arguments.

## Roadmap

M0 is scaffold and measurement, and stops before any interactive shell. Later milestones in the master plan add the prompt with ghost suggestions and paste repair (M1), editing depth and completion (M2), the fish grammar executor with job control (M3), smart paste polish (M4), and parity plus installation (M5). Nothing switches a default shell before M5 passes parity.

## Directory listing contract

Run `scripts/check-listings` after building the M0 probe, with `bls` and
`lsd` on PATH. It checks rejection of interactive commands, then runs both
external tools against the same fixture. M0 never launches either tool.

[Listing arguments](fixtures/listing.json) define the M1 interactive behavior.
After a successful directory change to a different path, run the cd argument
vector once in the new working directory, inheriting the terminal. Substitute
the fallback executable only when bls is unavailable. Keep the cd status.
Startup, restoration, failed changes and command substitutions stay silent.

M2 will import the listed Fish abbreviations, including their globs, pipelines
and quoted watch command. Keep plain ls unchanged. Use the shared executable
for all formatting. Neither interactive path exists in M0.

## License

The vendored Blood sources are MIT, with the Apache-2.0 notice carried in [`pkg/THIRD-PARTY-NOTICES.md`](pkg/THIRD-PARTY-NOTICES.md) and the MIT text in [`pkg/LICENSE`](pkg/LICENSE). Brash's own source has no license file yet.
