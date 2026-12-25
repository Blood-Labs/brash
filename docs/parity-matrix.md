# Brash parity matrix (M0)

Every row is **pending**. M0 built and measured a startup probe only; no fish
feature is implemented, ported or claimed as parity. Target milestones come from
the master plan (`~/.opencode/plan/brash-shell.md` §5 and §8). fish 3.7.0 remains
a black-box reference; its GPL source and completions are never vendored.

| # | fish feature from §8 | Target milestone | Status |
|---|---|---|---|
| 1 | `fish_history` import (3 files, 15,324 entries + old session files) with count assertion | M1 | Pending |
| 2 | 1,099 abbreviation lines from `key_abbr.fish` + `config.fish.tmpl` (including trailing-quote and `-a` forms) | M2 | Pending |
| 3 | `fish_color_*` → `brash_color_*` mapping (autosuggestion `brblack`, command blue, param cyan, quote yellow, error brred) | M4 | Pending |
| 4 | `fish_vi_key_bindings`, `bind \ce edit_command_buffer`, `bind \cr forward-word` | M2 | Pending |
| 5 | Spacefish prompt order `vi_mode dir git exec_time jobs exit_code`, git asynchronous | M1 | Pending |
| 6 | pywal `~/.cache/wal/sequences` → color ops, no `cat` at startup | M4 | Pending |
| 7 | `last_dir` restore rule (kitty cwd, `BRASH_RESTORE_LAST_DIR`), watchdog ready file | M5 | Pending |
| 8 | `EDITOR`/`VISUAL` = nvim, `FZF_DEFAULT_COMMAND`, keep fzf/zoxide as external commands | M5 | Pending |
| 9 | Port, refuse or defer the ~80 fish functions actually used, with reasons | M4 | Pending |

## What M0 does establish

- The pinned Blood toolchain 0.0.22 builds the probe and PTY harness.
- The probe accepts only `-c exit` and `--version`; everything else is refused
  silently with a nonzero exit.
- Interactive fish latency is measurable over an 80x24 PTY with isolated state
  and a sentinel prompt boundary.

## Not claimed

- No feature above is marked done, partial or verified.
- No G1–G6 verdict, no speedup, no parity claim.
- Completion, suggestion, Ctrl-R history search and job control do not exist yet.
