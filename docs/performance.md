# Brash M0 performance baseline

These are measurements, not verdicts. M0 makes no claim of parity, speedup or a
win against fish. G1–G6 in the master plan remain unverified.

## Environment and versions

| Item | Value |
|---|---|
| Date | 2026-12-26 (retained gate run) |
| Host | Linux 6.8.0-155-generic, x86_64, AMD Ryzen 5 5500, 12 cores, SMT active |
| CPU governor | `powersave` |
| 1-minute load during run | 17.37 before, 17.37 peak, 15.30 after (high; see Caveats) |
| Blood | `blood 0.0.22 (#22a8a91f, store vintage #97d9c993)` |
| fish | `fish, version 3.7.0` |
| dash | `/usr/bin/dash`; provenance checked with `dash -c 'echo dash-probe'` → `dash-probe` |
| Python | `Python 3.12.3` (repair prototype and gate validation) |
| bbench | `bbench 0.1.0` (schema `bbench.v1`), built from the pinned Blood commit `edaac491` |
| Vendor pin | `edaac4917b4f33f7f2b53953348788b79a9b4ba4` |

## Method

- Startup: `bbench -w 3 -r 30 --no-verify --json bench/baselines/startup.json`
  over four groups. Warmup 3, timed runs 30 per group, direct exec (no shell).
  `--no-verify` skips only cross-group stdout-hash parity: configured `fish -c
  exit` prints pywal OSC sequences to stdout. Exit codes were still checked (all 0).
- Median is bbench's reported median wall time. p99 is nearest-rank over the 30
  per-run samples; with 30 samples p99 is the maximum order statistic (stated
  explicitly, not interpolated).
- Interactive: `build/ptybench --runs 30 > bench/baselines/interactive.jsonl`,
  80x24 PTY, 30 runs per shell on isolated `XDG_DATA_HOME`, `XDG_STATE_HOME` and
  `TMPDIR`, real fish configuration for `fish-config`, `--no-config` for
  `fish-bare`.
- Interactive p99 is likewise nearest-rank (the maximum of 30 samples).

The retained files are `bench/baselines/startup.json` and
`bench/baselines/interactive.jsonl`; the numbers below are read from them.

## Startup latency (spawn to exit, 30 runs each)

Configured noninteractive fish is deliberately separate from interactive
configured fish; only the latter is measured in the PTY section.

| Group | Command | Runs | Median | p99 |
|---|---|---:|---:|---:|
| fish-bare | `fish --no-config -c exit` | 30 | 3.029 ms | 5.865 ms |
| fish-config | `fish -c exit` (real config) | 30 | 293.450 ms | 368.886 ms |
| brash | `./brash -c exit` | 30 | 0.798 ms | 2.379 ms |
| dash | `dash -c exit` | 30 | 0.828 ms | 2.369 ms |

All four groups exited 0 and were not disqualified. bbench records the run as
`publication_tier: exploratory` (no `--max-load`, `--lock` or `--pin`).

## Interactive fish latency (PTY, 30 runs per shell)

Units are microseconds. `first_byte_ns` and `prompt_ns` start at spawn;
`repaint_ns` starts at the sent first character of `true`; `enter_ns` starts at
Enter after `true` and ends at the next complete prompt sentinel.

### fish-bare (`fish --no-config`)

| Field | Median | p99 |
|---|---:|---:|
| `first_byte_ns` | 14,361.1 µs | 18,658.0 µs |
| `prompt_ns` | 14,361.1 µs | 18,658.0 µs |
| `repaint_ns` | 194.4 µs | 911.9 µs |
| `enter_ns` | 4,291.9 µs | 8,604.5 µs |

### fish-config (real configuration)

| Field | Median | p99 |
|---|---:|---:|
| `first_byte_ns` | 413,791.0 µs | 801,099.8 µs |
| `prompt_ns` | 438,715.8 µs | 848,297.8 µs |
| `repaint_ns` | 479.7 µs | 4,380.1 µs |
| `enter_ns` | 6,777.5 µs | 19,458.2 µs |

`first_byte_ns` equals `prompt_ns` in all 30 fish-bare runs because the first
read already contained the complete sentinel; that is split-chunk behavior, not
a missing first byte. In configured fish the two differ in every run.

## Scope and caveats

- Startup and interactive numbers come from a host under load ~15–17, `powersave`
  governor, and an exploratory bbench tier. The retained run is noisy evidence,
  not a quiet-host reference. fish-bare, brash and dash show `CV > 10%` and
  outliers; treat differences among the small startup groups as noise.
- p99 with 30 samples is the maximum sample. It is sensitive to a single slow
  run (visible in fish-config `first_byte_ns` and `prompt_ns` p99).
- Measured: noninteractive startup to exit, and four interactive PTY events.
  Not measured: parallelism or multicore behavior, memory, cold-cache behavior,
  terminal emulator variability, Ctrl-R history search, suggestion lookup,
  completion, or any G1–G6 gate verdict.
- No default shell was switched and no interactive Brash session exists in M0;
  the PTY harness measures fish only.
- The probe's `./brash -c exit` path is a startup probe, not a shell execution
  path; no command text is run.
