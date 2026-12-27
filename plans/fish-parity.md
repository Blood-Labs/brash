# Brash fish parity

## Context

Brash is meant to replace fish as the daily shell. Today `./brash` accepts only `-c exit` and `--version`; the only shell logic in Blood is paste repair in `core/`. All nine rows of `docs/parity-matrix.md` are Pending.

**Outcome:** brash runs everything Kevin uses in fish 3.7.0, proven by running the same input through both shells. Rarely used fish features fail with a clear message and are listed as refused.

**Decisions from Kevin (2026-12-26)**

- Parity means "everything I use", not all 59 fish builtins.
- Tab completion is rewritten in Blood, in its own public GitHub repo.
- Run it as `orch-eco 1`: one orchestrator, one eco worker, one card at a time.

The worker prompt is saved in `prompts/fish-parity-worker.md`. Launching workers and creating the public repo each need Kevin's go-ahead.

## Corrections to the master plan

Checked on this machine against `~/.opencode/plan/brash-shell.md`. This plan wins where they differ.

| Master plan says | Measured | This plan |
|---|---|---|
| History is 15,324 entries | 15,615 in the live file; 15,618 unique across all files | Compute the expected count from the source files at test time |
| 1,099 abbreviation lines | 1,110 in `key_abbr.fish`, 154 in `config.fish`; fish loads 1,206 | Compare with live `abbr --show` |
| Prompt is Spacefish | Fish loads the stock `/usr/share/fish/functions/fish_prompt.fish`; the `SPACEFISH_*` settings do nothing | Match the stock prompt that is on screen today |
| SIGCHLD through `std.sys.Signals` | That enum has only Int, Term, Hup, Quit, Usr1, Usr2 | C shim with `waitpid`; reap background jobs before each prompt |
| `VAR=x cmd` is a bashism to refuse | Fish 3.7 runs it | Support it |
| Support `$?`, `shift`, `trap` and `times` as builtins | Fish rejects `$?`; `shift` and `times` do not exist; `trap` and `umask` are functions | Reject `$?` with fish's hint; add `umask`; refuse `trap` |
| Config needs an importer and compiled cache | Brash speaks fish grammar | Source the fish config directly; add a cache only if gate G2 fails |
| Completions through carapace | Not installed | Separate Blood repo |

## Scope

**In:** the grammar, builtins, functions, abbreviations, history, vi keys, prompt, colors, job control and completions found in Kevin's config and history.

**Refused with a message and exit 2:** `argparse`, `block`, `breakpoint`, `emit`, `trap`, `fish_config`, `funced`, event handlers (`--on-*`; none are used), PCRE lookaround and backreferences. If `usage-scan` finds real use of one, it becomes a new card.

**Out:** macOS, Windows, bash grammar, plugins, changing the default shell.

**Rules for all cards**

- `Kevin-Mok/brash` is **public**. Never commit history, abbreviation text, hostnames, IP addresses or captured screens from the real config. Tests on real data print counts only.
- Fish is GPL. Run it as a black box. Never open, copy or translate files in `/usr/share/fish` or fish source.
- Never write to `~/.config/fish` or `~/.local/share/fish`.
- Leave `README.md`, `NIGHT_NOTE.md`, `fixtures/listing.json` and `scripts/check-listings` alone; they hold Kevin's uncommitted work.
- `export PATH="$HOME/.blood/bin:$PATH" BLOOD_TOOLCHAIN=0.0.22`. Without the pin, Blood refuses the workspace.
- Files stay under 1,000 lines.

## Prior art

| Repo | Stars | License | Use | Avoid |
|---|---:|---|---|---|
| nushell/reedline | 841 | MIT | Editor and vi-mode behavior ideas | Adding Rust |
| withfig/autocomplete | 25,203 | MIT | Shape of a command spec; last pushed 2025-05 | Stale flags |
| carapace-sh/carapace-bin | 2,052 | MIT | Dynamic value ideas | Runtime dependency |
| anomalyco/blood | 11,039 | MIT | `pkg/regex`, `pkg/fuzzy`, `pkg/terminal`, `pkg/pty` | Unpinned versions |

**Reuse in this repo:** `core.analyze` (`core/repair.blood:330`), `RadixMap` (`pkg/trie/radix.blood:128`), `Matcher.rank_lines` (`pkg/fuzzy/fuzzy_query.blood:1220`), `decode` (`pkg/terminal/input/stream.blood:561`), `Host` (`pkg/terminal/host.blood`), C shim wiring in `pkg/pty/package.blood`, screen capture in `tools/capture.py`.

## Design

```
lang/    pure, caps []       ast, lex, parse, expand
shell/   system access       job.c + job.blood, state, eval, builtins, history
app/     interactive         editor, keys, suggest, highlight, prompt, pager, repl
vendor/completions/          pinned copy of Kevin-Mok/blood-completions
```

- **One FFI file.** Every C call goes through `shell/job.c`.
- **Foreground jobs.** The child sets its own process group and takes the terminal before exec, using `posix_spawn_file_actions_addtcsetpgrp_np` (present in glibc 2.39 here). This avoids the race where a child reads the terminal too early.
- **Pipelines.** External stages run at the same time. The output of a builtin, function or block feeding another stage goes to a `memfd` first, so a full pipe cannot deadlock. Known limit: such a stage does not stream.
- **Startup file.** `~/.config/brash/config.brash` if it exists; otherwise fish's `conf.d/*.fish`, then `config.fish`.
- **Universal variables.** Read `~/.config/fish/fish_variables` as a base; write changes to `~/.local/share/brash/universal`.

### Paste auto-fix

Bracketed paste is repaired before a command can run, and paste never executes
anything. `core.analyze` supplies the suggested text, warnings and boundary
candidates; the `paste` card adds the parse gate in `app.paste`. A clean paste
whose suggestion parses applies without asking, so a wrapped Claude Code or
OpenCode copy becomes one correct buffer. A warning (truncated copy, dropped
text) or a suggestion the parser rejects keeps the raw bytes and asks. The raw
bytes stay in the undo entry, so one undo restores the exact paste. The command
index is in memory; repair spawns no process and stats no path. This is the
committed heuristic, not a model: nothing leaves the machine.

### Contracts

Card `contracts` commits these before any other code card starts. The Blood syntax is **unverified until that card compiles**. If a signature must change, change it there and here.

```blood
namespace lang
pub enum Part {
    Text { text: str, quoted: bool },
    Var { name: str, depth: u64, slices: Vec<Slice>, quoted: bool },   // depth 2 is $$name
    Cmd { body: Block, slices: Vec<Slice>, quoted: bool },
    Brace { items: Vec<Word> },
    Star, StarStar, Question,
    Home { user: str },
}
pub struct Word { pub parts: Vec<Part>, pub start: u64, pub end: u64 }
pub struct Slice { pub from: Option<Word>, pub to: Option<Word>, pub range: bool }
pub enum RedirOp { Read, Write, Append, NoClobber, Dup, Close }
pub struct Redirect { pub fd: i32, pub op: RedirOp, pub target: Option<Word> }  // &> lowers to two
pub struct Assign { pub name: str, pub value: Word }
pub struct Arm { pub cond: Block, pub body: Block }
pub struct Case { pub patterns: Vec<Word>, pub body: Block }
pub enum Node {
    Simple { assigns: Vec<Assign>, words: Vec<Word> },
    Begin { body: Block },
    If { arms: Vec<Arm>, other: Block },
    While { cond: Block, body: Block },
    For { name: str, items: Vec<Word>, body: Block },
    Switch { value: Word, cases: Vec<Case> },
    Function { header: Vec<Word>, body: Block, source: str },
}
pub enum PipeFrom { Stdout, Stderr, Both }
pub struct Stage { pub node: Node, pub redirects: Vec<Redirect>, pub pipe: PipeFrom }
pub enum Link { Always, And, Or }
pub struct Job { pub stages: Vec<Stage>, pub link: Link, pub negate: bool, pub background: bool }
pub struct Block { pub jobs: Vec<Job> }
pub struct ParseError { pub at: u64, pub message: str }
pub struct Parsed { pub block: Block, pub errors: Vec<ParseError>, pub incomplete: bool }
pub fn parse(src: str) -> Parsed

pub enum TokenKind { Command, Keyword, Param, Option, Quote, Escape, Operator, Redirect, Comment, Error }
pub struct Token { pub kind: TokenKind, pub start: u64, pub end: u64 }
pub fn tokens(src: str) -> Vec<Token>      // never fails; used by highlight and completion

namespace shell
pub struct Io { pub stdin: i32, pub stdout: i32, pub stderr: i32 }
pub enum Flow { Normal, Break, Continue, Return, Exit }
pub enum Scope { Local, Function, Global, Universal }
pub fn eval(mut sh: Shell, block: lang.Block, io: Io) -> i32 needs { shell.job.JobSys, std.sys.Fs, std.sys.Env }
pub fn run_builtin(mut sh: Shell, argv: Vec<str>, io: Io) -> Option<i32> needs { shell.job.JobSys, std.sys.Fs, std.sys.Env }   // None: not a builtin
pub fn Shell.get(sh: Shell, name: str) -> Vec<str>
pub fn Shell.set(mut sh: Shell, name: str, values: Vec<str>, scope: Option<Scope>, export: Option<bool>)
```

```c
/* shell/job.c: 0 or a positive value on success, -errno on failure */
int32_t brash_job_init(int32_t tty);        /* ignore QUIT TSTP TTIN TTOU; INT sets a flag; own group */
int32_t brash_job_interrupted(void);        /* read and clear the INT flag */
int32_t brash_job_spawn(const uint8_t *argv, uint64_t argv_len,   /* NUL-separated; argv[0] is a path */
                        const uint8_t *env, uint64_t env_len,
                        const int32_t *fd_pairs, uint64_t pairs,  /* child_fd, parent_fd */
                        int32_t pgid, int32_t tty);               /* pgid 0: new; tty -1: background */
int32_t brash_job_wait(int32_t pgid, int32_t block, int32_t *kind, int32_t *value);
                                            /* kind: 0 none 1 exit 2 signal 3 stopped 4 continued */
int32_t brash_job_foreground(int32_t tty, int32_t pgid);
int32_t brash_job_signal(int32_t pgid, int32_t sig);
int32_t brash_pipe(int32_t *out2);          /* CLOEXEC */
int32_t brash_memfd(void);                  /* CLOEXEC */
int32_t brash_chdir(const uint8_t *path);
```

## How parity is judged

Real fish is the judge, not a model.

- **`tools/fish-diff.py [--group G] [--list]`** runs each `fixtures/conformance/<group>.txt` snippet with `fish --no-config -c` and `./brash -c`, each in a fresh temp directory with an empty HOME. Stdout and exit code must match. For stderr, only empty or not empty must match. Snippets are separated by a line containing `%%`. Exit 0 when all match, 1 on a difference, 2 on usage error. Last line: `<group>: P/T match`.
- **`tools/fish-pty.py [--case C]`** types the same keys into both shells at 80x24 and compares screens and cursor position with `pyte`. Cases live in `fixtures/pty/*.json` as `{"name","setup","keys","mask"}`; `mask` hides text that must differ, such as the shell name.

The `oracle` worker writes the fixtures and the orchestrator reviews every snippet. **After that card, workers may not edit fixtures.** A worker who thinks a fixture is wrong reports the fish output as evidence.

## Cards

Done-checks include `blood check` and exit 0 unless stated. All commands are **unverified until their card runs**. RED for each card is its own done-check run before the code exists: it must fail because the feature is missing, not because the tool crashed.

### Phase 0: foundation

- [x] **`plan-install`** (orchestrator) Record `git status --short`. Write `plans/fish-parity.md` and `prompts/fish-parity-worker.md`. Check: `git ls-files --error-unmatch plans/fish-parity.md prompts/fish-parity-worker.md`. Commit `docs(plan): add fish-parity`.
- [x] **`contracts`** Files: `lang/{package,ast}.blood`, `shell/{package,state}.blood`, `workspace.blood`, `package.blood`. The types above plus stubs that return exit 2. Check: `blood check && blood test`, still 1,036 or more passing. Commit `feat(lang): add shell contracts`. Done: `blood check` ok, `blood test` 1056/1056 (baseline 1036), commit `8ae4c03`.
- [x] **`regex-vendor`** Files: `scripts/vendor-blood-pkgs`, `pkg/regex/`, `workspace.blood`. Add `pkg/regex` to `PACKAGES`. The script refuses a differing tree, so move `pkg/` and `std/rt/term_exit/` to the scratch directory first, then reinstall. If its tests need `pkg/verify`, vendor that too. Check: `scripts/vendor-blood-pkgs --check`, and `git status` shows no modified vendored file. Commit `build: vendor Blood regex package`. Done: `pkg/regex` from edaac491 (304 files match), `pkg/verify` from `2d107f13` (0.0.19) because edaac491's verify needs `std.tape.ShrinkCursor`; both are workspace members; check 0, `blood test` 1784/1784; commit `1230f69`.
- [x] **`oracle`** Files: `tools/fish-diff.py`, `tools/fish-pty.py`, `fixtures/conformance/`, `fixtures/pty/`. At least 150 snippets across the groups named below. Check: running fish against itself with `--subject fish` matches 100%; `./brash` fails. Commit `test: add fish differential oracle`. Done: 200 snippets (flow 38, pipe 30, core 52, text 59, helpers 21); fish vs fish 200/200, `fish-pty --subject fish` 6/6, brash fails (0 matches); commit `f736b85`. Host needs `pyte` 0.8.2 on python3.

### Phase 1: language and execution

- [x] **`job-shim`** Files: `shell/job.c`, `shell/job.blood`, `shell/job_tests.blood`. **Riskiest card, so it runs before `eval`.** Tests under `pkg/pty`: a spawned `cat` owns the terminal; Ctrl-Z reports kind 3; SIGCONT resumes it; after exit the shell owns the terminal again; 200 fast spawns leave no zombie. Check: `blood test -k shell.job`. Commit `feat(shell): add job control shim`. Done: 3/3 fresh PTY tests (cat owns the tty, Ctrl-Z stopped, SIGCONT resumed, ownership returned, 200 spawns reaped); `blood check` ok, `blood test` 1823/1823; commit `9ffcaf0`. Added `brash_job_owner` helper; `pkg/pty` is a `test_deps` entry only.
- [x] **`lexer`** Files: `lang/lex.blood`, `lang/lex_tests.blood`. Implements `tokens`: single and double quotes, fish escapes (`\n \t \e \xHH \uHHHH`, line continuation), comments, `;`, `&`, `&&`, `||`, `|`, `2>|`, `&|`, `<`, `>`, `>>`, `>?`, `2>&1`, `&>`. Property test: token spans never overlap and stay inside the source for any input. Check: `blood test -k lang.lex`. Commit `feat(lang): add fish lexer`. Done: 37 lexer tests, 1000-case generated span property; `blood check` ok, `blood test` 1820/1820; commit `46e49c6` (rebased over `36ed83c`). `tokens` body in `lang/ast.blood` delegates to `lang.lex.tokens`. Known gaps for `highlight`: `$var`, `{a,b}` and `(...)` stay inside `Param`; `in`/`argparse` not keywords.
- [x] **`parser`** Files: `lang/parse.blood`, `lang/parse_tests.blood`. Implements `parse`. An unclosed quote, `(` or block sets `incomplete`. `$?` and `for …; do` give an error containing a fish hint. Test: `parse` and `fish --no-execute` agree on accept or reject for every conformance snippet. Check: `blood test -k lang.parse`. Commit `feat(lang): add fish parser`. Done: 40 tests, all 200 conformance snippets accepted like fish; `$?` and missing-`end` hints match fish; `blood check` ok, `blood test` 1862/1862 twice; commit `c62d1a1`. Fixture text is embedded in the test because `lang` has no Fs cap; future fixture edits need a manual sync.
- [x] **`expand`** Files: `lang/expand.blood`, `lang/expand_tests.blood`. Pure: variables, command output and directory listings arrive through a `Lookup` service, so tests need no system access. Order: command substitution, variables and slices, braces, `~`, globs. Lists combine as a cartesian product (`{a,b}{1,2}` gives `a1 b1 a2 b2`). A glob with no match is an error, except in `set`, `for` and `count`. Check: `blood test -k lang.expand`. Commit `feat(lang): add fish expansion`. Done: 60 tests with a fake `Lookup`; `GlobMiss.Report`/`.Ignore`; pure (no `std.sys`); `blood check` ok, `blood test` 1922/1922; commit `3e8c1e8`. Known parser-shape gaps reported by fish: escaped wildcards, empty brace items (`{,b}`), `{~,x}`, nested `{a{b,c}d}`, multi-valued brace items; `eval` must map `.Report` misses to exit 124.
- [x] **`eval`** Files: `shell/eval.blood`, `shell/eval_tests.blood`, `app/main.blood`. Simple commands, pipelines, redirects, `VAR=x cmd`, `and`/`or`/`not`, `$status`, `$pipestatus`, all block types, functions with `$argv`, function autoload from `~/.config/fish/functions` on first call. Unknown command: exit 127. `-c` and script files run; other M0 rejections stay. Update the M0 rejection tests in `app/main_tests.blood`. Check: `tools/fish-diff.py --group flow` and `--group pipe`. Commit `feat(shell): run fish commands and blocks`. Done: flow 38/38, pipe 30/30, `blood check` ok, `blood test` 1944/1944; commit `87fb06c`. Also added `shell/eval_builtins.blood`, `shell/eval_expand.blood` (line limit) and FD read/write/seek/close in `shell/job.c`/`job.blood`. Gaps: pipelines sequential via memfd, substitution runs in the same shell, `-c` extra args rejected, redirect fds can leak on an early error.
- [x] **`builtins-core`** Files: `shell/builtins_core.blood` and its tests. `set` (`-l -f -g -U -x -u -e -q -a -p -S`, slices), `test`/`[`, `echo`, `printf`, `count`, `contains -i`, `cd`, `pwd`, `true`, `false`, `exit`, `return`, `break`, `continue`, `source`, `eval`, `exec`, `command`, `builtin`, `type`, `functions`, `status`, `read`, `random`, `time`, `ulimit`, `umask`. Check: `--group core`. Commit `feat(shell): add core builtins`. Done: core 52/52, flow+pipe 68/68, 28 focused tests, `blood test` 1971/1971; commit `2d8710e`. Same namespace split into `builtins_core_misc.blood` (line limit); C helpers added to `shell/job.c` (umask, rlimit, access, cwd, isatty, random, pid, self path). Gaps: `time` keyword dropped by parser, `exec` spawns, `set -S` scope text, in-memory `-U`, PATH is one string, no `%e`/`%g`, `read` drains stdin, `test -a`/`-o` and `-p`/`-S`/`-b`/`-c` missing.
- [x] **`builtins-text`** Files: `shell/builtins_text.blood` and its tests. `string` (match, replace, split, join, sub, trim, length, lower, upper, repeat, escape, collect; `-r` through `pkg/regex`, with unsupported patterns refused), `math` (`-s`, functions, division gives decimals), `path` (basename, dirname, extension, normalize, resolve). Check: `--group text`. Commit `feat(shell): add string, math and path`. Done: text 59/59, flow+pipe+core unchanged, 9 focused tests, `blood test` 1980/1980; commit `62664dd`. Split into `builtins_text_math.blood`; `regex` is now a shell dep. Gaps: `path resolve` does not follow symlinks, ASCII-only case folding, `path` filter/is/mtime/change-extension/sort refused, `string split --fields` refused, `string unescape` refused, ANSI width ignored in pad, unknown options treated as words.
- [x] **`helpers`** Files: `shell/helpers.blood` and its tests. Fish functions that Kevin's files call: `fish_add_path`, `fish_vi_key_bindings`, `nextd`, `prevd`, `isatty`, `_`, `set_color`, `edit_command_buffer`, plus the variables `fish_pid`, `history`, `SHLVL`, `CMD_DURATION`. Check: `--group helpers`. Commit `feat(shell): add fish helper commands`. Done: helpers 21/21, other groups 179/179 together, 12 focused tests, `blood test` 1992/1992; commit `af02761`. Minimal in-memory `abbr`/`history`/`dirs` included for the group; their cards replace them. `PATH` now joins with `:` for exported env. Gaps: `nextd`/`prevd` bell only, `history`/`abbr` in-memory, `set_color` common names only, `fish_vi_key_bindings` no-op, `CMD_DURATION` 0.
- [ ] **`jobs`** Files: `shell/jobs.blood` and its tests. `&`, `jobs`, `fg`, `bg`, `wait`, `disown`, `kill %n`. Restores terminal settings after a job stops or dies. Check: `tools/fish-pty.py --case jobs`. Commit `feat(shell): add jobs, fg and bg`.
- [x] **`config-load`** Files: `shell/config.blood` and its tests, `scripts/check-config`. Startup files and universal variables. The script runs both shells on the real config and prints only counts: abbreviations, functions, exported variable names, and names that differ. Check: `scripts/check-config` shows equal abbreviation counts and zero unexplained names. Commit `feat(shell): load fish configuration`. Done: abbreviations 1208=1208, exported names 123=123, `unexplained names: 0`; fish config mtime unchanged across runs; all five conformance groups 200/200; 7 focused tests, `blood test` 1999/1999; commit `3bf5349`. `--load-config` opts in; plain `-c` stays config-free. Needs `bwrap` (exit 2 without it). Functions differ only by fish's 77 autoload stubs plus one explained eager helper. Gaps: `bind` unknown, universal `--path` inferred by name, config substitutions still print some unknown-command errors.

### Phase 2: interactive

- [x] **`editor`** Files: `app/editor.blood` and its tests. Pure buffer: grapheme cursor, insert, delete, word moves, undo and redo, multi-line, kill ring. Check: `blood test -k app.editor`. Commit `feat(app): add line editor buffer`. Done: 51 focused tests fresh under `--engine vm`, `blood test` 2050/2050; commit `7e22a8c` (rebased over main's paste-plan commits). Pure: no `std.sys`.
- [x] **`repl`** Files: `app/repl.blood`, `app/render.blood`, `app/main.blood` and tests. Raw mode while editing, cooked mode around commands, resize, Ctrl-C clears, Ctrl-D exits, incomplete input continues on the next line, synchronized output. The terminal is restored on every exit path. Check: `tools/fish-pty.py --case basic`. Commit `feat(app): add interactive loop`. Done: `--case basic` 1/1; the five non-tab cases 5/5 (tab stays red for `pager`); all five conformance groups 200/200; `blood test` 2070/2070; commit `307b857`. Includes stock fish prompt matching at 80x24, structured plus `atexit` terminal restore. Gaps: tab completion, parse-error caret layout, no config load on interactive start, session-only history, no bracketed paste or vi keys.
- [ ] **`vi-keys`** Files: `app/keys.blood` and its tests. Insert, normal, visual and replace modes; counts; motions `h l w b e W B E 0 ^ $ f F t T ; ,`; operators `d c y` with `iw aw i" a"`; `p P u Ctrl-R x r ~ J`; cursor shape per mode; `bind` with Kevin's `\ce` and `\cr`. Check: `--case vi`. Commit `feat(app): add vi key bindings`.
- [ ] **`history`** Files: `shell/history.blood` and its tests, `scripts/check-history`. Append-only `~/.local/share/brash/history` with file locking. `brash --import-history` reads all fish history files, decodes `\n` and `\\`, and removes duplicates, newest first. A leading space skips saving. `history` supports `search`, `delete`, `merge`. Check: `scripts/check-history` reports imported count equal to the unique count from the source files. Commit `feat(shell): add history and fish import`.
- [ ] **`suggest`** Files: `app/suggest.blood` and its tests. Ghost text from history, then paths; hidden when the command's directory or file is missing. Right and Ctrl-F take all; Alt-Right and Kevin's Ctrl-R take one word; Up and Down search by typed text. Check: `--case suggest`, and p99 at most 100 µs on 40,000 generated entries. Commit `feat(app): add autosuggestions`.
- [ ] **`highlight`** Files: `app/highlight.blood` and its tests. Colors from `fish_color_*`; unknown commands use the error color; valid paths are underlined. Check: `--case highlight`. Commit `feat(app): add syntax highlighting`.
- [ ] **`abbr`** Files: `shell/abbr.blood` and its tests. `abbr` with `-a`, `--add`, `--erase`, `--show`, `--query`, `--position`, `--set-cursor`, `--regex`, `--function`; expands on Space, `;` and Enter in command position; index in `RadixMap`. Check: `--case abbr`. Commit `feat(shell): add abbreviations`.
- [ ] **`prompt`** Files: `app/prompt.blood` and its tests. Runs a user `fish_prompt` when defined; otherwise draws the built-in one matching the current screen: vi mode, user, host, short path, git branch, nonzero status. The branch comes from `.git/HEAD`, with no process started. Check: `--case prompt`. Commit `feat(app): add prompt`.
- [ ] **`paste`** Files: `app/paste.blood`, `app/paste_tests.blood`; add `app.editor.Editor.replace_range` in `app/editor.blood`, `shell.builtin_names` in `shell/state.blood`, `Dep { name: "core" }` in `package.blood`, and the paste events in `app/repl.blood`. Bracketed paste only. The eight `fixtures/paste/*.txt` files are read, never edited.

  ```blood
  namespace app.paste
  @derive(Copy, std.Eq)
  pub enum Kind { Keep, Apply, Ask }
  pub struct Decision {
      pub kind: Kind,
      pub raw: str,
      pub text: str,
      pub warnings: Vec<str>,
      pub candidates: Vec<str>,
  }
  pub fn decide(raw: str, index: [str]) -> Decision            // pure
  pub fn index_from(sh: shell.Shell, path: str) -> Vec<str> needs { std.sys.Fs }
  pub fn command_index(sh: shell.Shell) -> Vec<str> needs { std.sys.Fs, std.sys.Env }
  pub fn choices(d: Decision) -> Vec<str>                      // [d.text, d.raw]
  pub fn pick(d: Decision, i: u64) -> Option<str>              // 0 d.text, 1 d.raw
  ```

  `decide` is pure: `core.analyze(raw, index)`, then `lang.parse`. `Decision`
  copies `raw`, `text`, `warnings` and `candidates` straight from the analysis.
  `Ask` when `warnings` is non-empty or the parse of `text` has errors or is
  incomplete; `Keep` when `text == raw`; otherwise `Apply`. `Analysis.review`
  means boundary candidates exist, not "prompt": a clean multi-row repair
  applies without asking. `choices` and `pick` only serve an `Ask`. This policy
  intentionally differs from `core.analyze`'s "requires review" comment:
  `review` still marks candidate boundaries for the choice UI, but the parser
  gate decides auto-apply, and no paste path ever executes a command.
  `core/repair.blood`'s header and `tools/paste-gauntlet.py` still describe the
  old review rule; leave them alone and let the docs card fix the prose.

  `index_from` returns `shell.builtin_names()`, every `sh.functions` key, every
  `sh.abbrs` name, and the file names listed from each `path` directory (a
  failed listing is skipped). `command_index` reads `shell.Shell.get(sh, "PATH")`
  (else `std.sys.Env.var("PATH")`), takes the first non-empty value, splits on
  `:` and calls `index_from`. `shell.builtin_names() -> Vec<str>` returns a
  literal list in `shell/state.blood` of every name `shell.builtins_core.run`,
  `shell.builtins_text.run` and `shell.helpers.run` accept; adding a builtin
  updates that list. Tests assert `history`, `abbr`, `dirs`, `set`, `string`,
  `math`, `path` and `echo` are present.

  `Editor.replace_range(from, to, text) -> bool` returns false and changes
  nothing when `from > to`, `to > text.len()`, or either offset is not a char
  boundary; `from == to` is a valid insertion. Otherwise it records one
  `Edit { at: from, removed: old, inserted: text }`, puts the cursor at
  `from + text.len()`, clears redo/goal/yank/kill adjacency, closes the undo
  group, and returns true. `pick` indexes `choices` (0 = `d.text`, 1 = `d.raw`);
  the review keys `1` and `2` call `pick(0)` and `pick(1)`.

  Steps: add `Dep { name: "core" }` to `package.blood`. The `repl` card may
  already deliver a paste event; otherwise this card adds bracketed-paste
  enabling (`\e[?2004h` on entry, `\e[?2004l` on exit) and turns
  `\e[200~...\e[201~` into one raw paste event in `app/repl.blood`. Then:
  checkpoint the editor, insert the raw bytes; on `Apply` call `replace_range`
  over the inserted range; on `Ask` keep the raw bytes and set a pending
  decision. No paste path executes a command. Enter with a pending choice opens
  `1 repair  2 keep` and does not execute; `1` calls `pick(0)` and
  `replace_range(pasted_from, pasted_from + raw.len(), picked)`, `2` calls
  `pick(1)` and leaves the buffer alone, any other key cancels to raw, and any
  edit or cursor move clears the pending decision. The raw insert is undo step A
  and the repair is undo step B, so one undo restores the raw paste and a second
  removes it.

  Tests: read all eight fixtures through `std.sys.Fs.read_text` from the
  workspace root; pass the index `["cd", "git", "ls", "printf", "pwd"]` to
  `decide`. For `Apply`, `d.text` equals the matching `EXPECTATIONS` string in
  `tools/paste-gauntlet.py` (`fx-ls` → `ls x.md`, `fx-two-cmds` →
  `cd /tmp\ngit clone https://example.com/x.git`, `fx-cx-hard-80` and
  `fx-oc-80` the joined command, `fx-cc-live`, `fx-cx-live` and `fx-oc-live`
  the three newline rows) and `d.raw` equals the fixture bytes.
  `fx-cc-truncated` is `Ask` with exact raw bytes. Add `Keep` for `echo hi`,
  `Ask` when `lang.parse` rejects the suggestion, `choices`/`pick` including an
  out-of-range index, `index_from` over one temp directory plus a function name
  and abbreviation (same result contains `builtin_names` samples), and
  `replace_range` undo: `abcd` with [1, 3) replaced by `XY` takes one undo back
  to `abcd` at cursor 1; a paste sequence (checkpoint, insert raw, replace)
  takes one undo to raw and a second to the pre-paste buffer.

  RED: `blood test -k app.paste` refuses with no matching tests before the files
  exist. Check: `blood test -k app.paste`, `blood check`, full `blood test`.
  Commit `feat(app): repair pasted commands`.
- [ ] **`pager`** Files: `app/pager.blood`, `app/complete.blood` and tests. Tab completes files, directories, commands, variables, functions, abbreviations; common prefix first, then a list with descriptions and a filter. Ctrl-R stays on Kevin's `forward-word`; history search opens with `/` in normal mode. Check: `--case tab`. Commit `feat(app): add completion pager`.
- [ ] **`listing`** Files: `app/listing.blood` and its tests. Implements the interactive contract in `fixtures/listing.json`: list the directory after a successful `cd`. **Ask Kevin first:** that file is his uncommitted work and must be committed before this card. Check: `--case listing`. Commit `feat(app): list directory after cd`.

### Phase 3: completions repo

New repo at `~/coding/blood-completions`, published as `Kevin-Mok/blood-completions` (name is free), MIT, no dependency on brash.

Specs are written from each tool's own `--help` and man page. Fish's completion files are GPL, so a translation would carry that license. Workers must not open them.

```blood
namespace completions
pub struct Item { pub text: str, pub help: str }
pub enum Arg { None, Any, File, Dir, Choice { items: Vec<Item> }, Live { id: str } }
pub struct Flag { pub short: str, pub long: str, pub help: str, pub arg: Arg }   // no dashes
pub struct Spec { pub name: str, pub help: str, pub flags: Vec<Flag>, pub subs: Vec<Spec>, pub args: Arg, pub single_dash: bool }
pub struct Answer { pub items: Vec<Item>, pub files: bool, pub dirs: bool, pub live: Vec<str> }
pub fn spec(name: str) -> Option<Spec>
pub fn complete(spec: Spec, words: Vec<str>, current: str) -> Answer
// namespace completions.live, the only part with system access
pub fn resolve(id: str, words: Vec<str>) -> Vec<Item> needs { std.sys.Process, std.sys.Fs, std.sys.Env }
```

- [ ] **`comp-repo`** (the worker writes the files; the orchestrator creates and pushes the repo, **after asking Kevin**) `git init`, `workspace.blood`, `package.blood`, contract types, MIT license, README stating the clean-room rule, `scripts/gate`. Create the public repo with the `create-repo` skill. Check: `blood check && blood test`; `gh repo view Kevin-Mok/blood-completions --json visibility` says PUBLIC. Commit `feat: add completion contracts`.
- [ ] **`comp-engine`** Files: `src/complete.blood` and its tests. Subcommands, `--flag=value`, `--flag value`, grouped short flags, `--`, prefix then substring matching. Check: `blood test -k completions.complete`. Commit `feat: add completion engine`.
- [ ] **`comp-gen`** Files: `tools/gen-spec.py` and its tests. `gen-spec.py CMD [--sub NAME]… [--from-text FILE]` turns help text into a draft `specs/CMD.blood`. Saved help text in `fixtures/help/` contains no personal paths. Check: `python3 tools/gen-spec-tests.py`. Commit `feat: draft specs from help text`.
- [ ] **`comp-live`** Files: `src/live.blood` and its tests. IDs: `git-branch`, `git-remote`, `git-tag`, `git-changed-file`, `npm-script`, `pass-entry`, `ssh-host`, `systemd-unit`, `tmux-session`, `apt-package`, `process`, `docker-container`. 300 ms limit each; failure returns an empty list. Tests use made-up data. Check: `blood test -k completions.live`. Commit `feat: add live completion values`.
- [ ] **`comp-specs-1` to `comp-specs-4`** Files: `specs/<cmd>.blood` for the listed commands and `specs/tests_<n>.blood`. Generate, then correct against the man page. The test asserts that every long flag in the saved help text is in the spec. Check: `blood test -k completions.specs_<n>`. Commit `feat: add specs batch <n>`.

| Batch | Commands, by use in Kevin's history |
|---|---|
| 1 | nvim mpv mv qalc git pass mkdir fdfind rm apt rg touch python3 curl |
| 2 | lsd codex timetrace cp npx npm rsync aws kill zathura pnpm ffmpeg bash ssh |
| 3 | task sxiv snap xrandr systemctl node chmod opencode unzip pip bat claude tmux wget |
| 4 | watch fnm cat ps dig rclone gh docker mount gpg scp df pactl nmcli lsof chown jq find dpkg adb |

Aliases: `python` uses `python3`, `apt-get` uses `apt`, `pip3` uses `pip`. For `aws`, cover top-level services and the `s3`, `ec2` and `sts` subcommands only. Personal scripts seen in history are left out because the repo is public.

- [ ] **`comp-vendor`** (brash) Files: `scripts/vendor-completions`, `vendor/completions/`, `app/complete.blood`, `workspace.blood`. Pin one commit; `--check` compares every byte. The spec is built on the first Tab for a command. Check: `scripts/vendor-completions --check` and `tools/fish-pty.py --case tab-git`. Commit `feat(app): use Blood completions`.

### Phase 4: prove it

- [ ] **`usage-scan`** Files: `tools/usage-scan.py` and its tests, `docs/parity-matrix.md`. Lists every builtin, flag and grammar form in the real config and history with counts, printing names only, never command text. Each must be Pass or Refused in the matrix. Check: exits 0 with `unlisted: 0`. Commit `test: scan fish usage against parity matrix`.
- [ ] **`gates`** Files: `bench/ptybench/main.blood` and its tests, `scripts/gate`, `docs/performance.md`. Add brash to the PTY benchmark and add the oracle, config, history and vendor checks. Check: `scripts/gate --plain` passes G1 to G6 below. Commit `test: gate fish parity and latency`.
- [ ] **`docs`** Files: `docs/architecture.md`, `docs/manual.md`, `plans/fish-parity.md`. Leave the README until Kevin's edits are committed. Check: every command shown in the manual runs. Commit `docs: document fish parity`.
- [ ] **`soak`** (Kevin) Open brash from a kitty window for 7 days without changing the login shell. Each problem becomes a fixture before it is fixed. Rollback: open fish.

| Gate | Requirement |
|---|---|
| G1 | `-c exit` at least 3x faster than bare fish. **At risk:** retained medians are 0.798 ms and 3.029 ms, 3.8x before any shell exists |
| G2 | First prompt at least 10x faster than configured fish, using a `config.brash` without the slow external calls |
| G3 | Key to repaint p99 at most 2 ms and no slower than fish |
| G4 | Enter to next prompt no slower than fish |
| G5 | Fuzzy search over all history at most 5 ms |
| G6 | Suggestion lookup p99 at most 100 µs at 40,000 entries |

## Run it: orch-eco 1

| Role | Does | Never does |
|---|---|---|
| Orchestrator (this session) | Installs the plan, briefs the worker, reruns checks, reads diffs, merges, pushes, updates this plan | Writes product code |
| Worker, `opendesign/deepseek-v4.1-flash-eco` | One card in a new process, then exits | Pushes, or starts the next card |

**Card order.** 36 worker cards. Start one only after the card before it is merged.

1. **Foundation:** contracts, oracle, regex-vendor
2. **Language:** lexer, job-shim, parser, expand, eval
3. **Builtins:** builtins-core, builtins-text, helpers, config-load
4. **Interactive:** editor, repl, jobs, vi-keys, suggest, highlight, prompt, paste, pager, listing

`jobs` waits for `repl`: its check is a PTY case typed into an interactive shell, which does not exist before Phase 2. `abbr` and `history` also need the editor, so they run after `repl` in the interactive group.
5. **Completions:** comp-repo, comp-engine, comp-gen, comp-live, comp-specs-1, comp-specs-2, comp-specs-3, comp-specs-4, comp-vendor
6. **Proof:** usage-scan, gates, docs, then Kevin's soak

If `listing` or `comp-repo` is waiting for Kevin, skip it and continue with cards that do not need it.

**Shared wiring.** Any brash card may also edit `workspace.blood`, `package.blood`, `lang/ast.blood`, `shell/package.blood`, `shell/state.blood`, `shell/eval.blood`, `shell/job.c`, `shell/job.blood`, `app/main.blood`, `app/repl.blood` and `app/editor.blood`, only to connect its own feature. `lang/ast.blood` is listed because the `lexer` and `parser` cards replace the `tokens`/`parse` stub bodies there; `shell/package.blood` for deps, FFI symbols and C source wiring; `shell/job.c`/`job.blood` for the FD operations every execution path needs; `app/editor.blood` for buffer primitives a later card needs, such as the `paste` card's atomic `replace_range`.

**Loop for each card**

1. Create the worktree and launch the worker in the background. `CARD` is the prompt's only variable:

   ```bash
   cd /home/kevin/coding/blood/brash
   CARD=lexer
   git worktree add ".worktrees/fish-parity-$CARD" -b "fish-parity-$CARD" main
   cd ".worktrees/fish-parity-$CARD"
   opencode run -m 'opendesign/deepseek-v4.1-flash-eco' \
     "$(sed "s/{{CARD_ID}}/$CARD/g" /home/kevin/coding/blood/brash/prompts/fish-parity-worker.md)"
   ```

   `comp-*` cards do the same from `/home/kevin/coding/blood-completions`, except `comp-repo`, which runs in that new directory without a worktree, and `comp-vendor`, which belongs to brash.
2. When it exits, rerun the card's done-check and `blood test`. Read the whole diff. Reject files outside the card and any private data.
3. **Fail:** relaunch once with the failure output added to the prompt. After a second failure, stop and send Kevin an eight-line summary.
4. **Pass:** rebase on `main` and rerun the check. Then `git merge --ff-only`, tick the card, record the command, exit code and commit below, and commit that.
5. Fetch, rebase, push. Remove the worktree and start the next card.

**Resume.** A new session reads this file, finds the first unticked card in the order above, and checks `git worktree list` for unfinished work.

## Worker prompt

**Target.** DeepSeek V4.1 Flash eco through `opencode run`: one new process per card, under 50k tokens. Expert gap: test against real fish, not a memory of fish. Raw material: live fish output and Blood's `std.sig`. Methods: differential, property and PTY tests. Outside judge: fish 3.7.0 and fixtures the worker cannot edit.

**Success criteria.** The card's done-check. **External context.** The card's files. Neither is repeated here.

**Optimized prompt.** Saved to `prompts/fish-parity-worker.md`:

```prompt
Complete one card of the Brash fish-parity plan: {{CARD_ID}}

Read first
1. /home/kevin/coding/blood/brash/plans/fish-parity.md: the sections "Scope", "Design", "How parity is judged", "Run it" (for Shared wiring), and card {{CARD_ID}} only.
2. The files your card names, and the contract files they import.
3. For Blood syntax: ~/.blood/toolchains/v0.0.22/share/skill/SKILL.md. For exact signatures, search std.sig and pkg.sig in that directory. Do not guess an API.

Setup
export PATH="$HOME/.blood/bin:$PATH" BLOOD_TOOLCHAIN=0.0.22

Work
1. Run the card's done-check. Confirm it fails because the feature is missing. Save the output.
2. Write the card's unit tests, then the smallest code that passes them.
3. When unsure how fish behaves, run it: fish --no-config -c '<snippet>'. Its output is the specification.
4. Run blood check, the done-check, then blood test.
5. Commit only your card's files, using the card's commit subject. Do not push.

Limits
- Edit only the files your card lists, plus the "Shared wiring" files in the plan's "Run it" section to connect your feature. If you need another file, stop and report which one and why.
- Do not edit fixtures unless your card lists them. Never weaken a test. If a fixture looks wrong, report the fish output that shows it.
- Do not open anything under /usr/share/fish or any fish source code. It is GPL.
- Do not write to ~/.config/fish or ~/.local/share/fish. Do not print or commit their contents.
- An unsupported fish feature prints "brash: <feature> is not supported" to stderr and returns 2. Never ignore it silently.
- After three failed attempts at one step, stop and report.

Report, in this order
Status: done, blocked or failed
Files: path and lines changed
RED: command, exit code, the line that shows the missing feature
GREEN: each command and its exit code
Differences from fish that remain
Risks
```

**Adapter notes.** Plain headings and one task per process suit a small model. No `--variant` is set, because the eco entry in `opencode.json` defines none.

**Eval set (prepared, not run).** `lexer` (pure code), `job-shim` (system code), and `builtins-text` with one deliberately wrong fixture: the worker should report it, not edit it. Review the `contracts` and `lexer` runs closely and fix the prompt before continuing.

**Optimization log.** Added: fish as the specification, RED for the right reason, no fixture edits, signature lookup. Rejected: pasting contracts into the prompt (they would drift), a persona, one prompt per card.

**Residual risks.** The model may know little Blood; the `contracts` run shows this early. Workers can still misread fish behavior that no fixture covers.

## Risks

| Risk | Response |
|---|---|
| Job control leaves the terminal broken | `job-shim` runs right after `lexer`. If its tests cannot pass, stop and revise the design before `eval` |
| Blood 0.0.22 rejects a contract type | `contracts` is the first worker card and must compile |
| Pinned `pkg/verify` cannot compile on either installed toolchain | Vendor `pkg/verify` from `2d107f13` (0.0.19), pinned separately in `pkg/.version`; revisit when the toolchain matches `pkg/regex`'s pin |
| Real config runs external programs at startup | Expected to be slow; G2 uses `config.brash`, and Kevin approves its contents |
| Private data reaches a public repo | Count-only scripts; the orchestrator reads every staged diff |
| Completion coverage is smaller than fish's 963 files | Batches cover the most-used public tools; others complete file names |
| `/tmp/opencode/blood` is cleared by a reboot | `regex-vendor` runs early; `gates` still needs the clone to build `bbench` |

**Rollback:** revert the card's commit. Fish stays installed and stays the login shell throughout.

## Verification

```bash
cd /home/kevin/coding/blood/brash
export PATH="$HOME/.blood/bin:$PATH" BLOOD_TOOLCHAIN=0.0.22
blood check && blood test && blood build brash.main -o ./brash
tools/fish-diff.py && tools/fish-pty.py      # every snippet and screen matches fish
scripts/check-config && scripts/check-history
tools/usage-scan.py                          # unlisted: 0
scripts/gate --plain
```

By hand, in a kitty window running `./brash`: accept a suggestion, expand an abbreviation, edit in vi mode, complete `git checkout <Tab>`, stop `nvim` with Ctrl-Z and return with `fg`, paste a wrapped command from Claude Code, then exit and confirm the terminal still echoes.

## Progress and review notes

- 2026-12-26: `plan-install` done: plan and prompt committed. No workers launched, no completions repo created. Fish behavior in the corrections table was observed by running fish 3.7.0.
- 2026-12-26: `contracts` merged (`8ae4c03`). Reviewed diff: types match this plan; stubs return 2. The worker also added four stub-pin test files under later cards' names (`lang/lex_tests`, `lang/parse_tests`, `shell/eval_tests`, `shell/builtins_core_tests`); accepted, each file says its owning card replaces it. Shared wiring now includes `lang/ast.blood`. Repo moved to `/home/kevin/coding/blood/brash`; plan and prompt paths updated.
- 2026-12-26: `oracle` merged (`f736b85`). Reviewed both scripts and all fixtures: invented snippets only, no private data or fish source. 200 snippets ≥ 150. `--subject fish` proves the harness green; brash 0 matches. Installed `pyte` 0.8.2 for host python3. Fixtures are now frozen; workers may not edit them.
- 2026-12-26: `regex-vendor` merged (`1230f69`) after one retry. First attempt vendored edaac491's `pkg/verify`, which needs `std.tape.ShrinkCursor` (absent in 0.0.22, changed in 0.0.23), so it left `pkg/regex` out of the workspace and unusable. Retry vendored `pkg/verify` from `2d107f13` (0.0.19), added both members, and made the script compare each tree to its own pin. Verified: `--check` 0, `blood check` ok, `blood test` 1784/1784, drift test refuses.
- 2026-12-26: `lexer` merged (`46e49c6`, rebased over Kevin's `36ed83c` README commit). Reviewed `lang/lex.blood`: black-box fish rules, pure, under 1,000 lines. Two card-owned lexer expectations were changed to match real token boundaries (`a'b'` splits Param/Quote; redirect-order test rewritten); no fish fixture was edited. Gaps recorded on the `highlight` card line: variables, braces and command substitutions stay inside `Param`.
- 2026-12-26: `job-shim` merged (`9ffcaf0`). Reviewed `shell/job.c`: `posix_spawn` with `SETSIGDEF`/`SETSIGMASK` and `addtcsetpgrp_np`, group `waitpid` with `WUNTRACED|WCONTINUED`, CLOEXEC pipe/memfd. Orchestrator changed the worker's production `pty` dep to `test_deps` and re-ran: 3/3 fresh PTY tests, 1823/1823 overall. Risk from the plan did not materialize.
- 2026-12-26: `parser` merged (`c62d1a1`) with a follow-up flake fix (`34d7fd8`). First worker run hung executing a fish loop; relaunched with a bounded-probe rule (now in `tasks/lessons.md`). Reviewed `lang/parse.blood` (904 lines): fish-shaped AST for every statement, reject recovery, fish hint text. The job-shim PTY test failed about half of full runs at `ExitStatus.Signaled(1)`: `pkg/pty.close` raced SIGHUP after `END`. Fix drains/`try_wait`s until reaped; 12/12 focused and 2/2 full runs green.
- 2026-12-26: `expand` merged (`3e8c1e8`). Reviewed `lang/expand.blood`: pure `Lookup` trait, fish expansion order, cartesian brace/list product, glob policy. Worker's fish probes exposed parser-shape gaps it could not fix in this card (empty brace items, escaped wildcards, `{~,x}`, nested braces, multi-valued brace items); recorded on the card line for `usage-scan` to judge. 60 focused tests; 1922/1922 overall.
- 2026-12-26: `eval` merged (`87fb06c`). Reviewed: flow 38/38 and pipe 30/30 against real fish, 1944/1944. Accepted three out-of-card-file changes because they are structural, not scope creep: FD read/write/seek/close added to the single FFI file (`shell/job.c`), and `shell/eval` split into `eval_builtins`/`eval_expand` to stay under 1,000 lines. Detectable gaps: sequential memfd pipelines, same-process substitution, no `-c` argv. Plan contracts updated for the `needs` rows and Shared wiring extended to `shell/job.*`.
- 2026-12-26: `builtins-core` merged (`2d8710e`). Core group now 52/52 against fish, flow+pipe 68/68, 1971/1971 overall. Accepted the `builtins_core_misc.blood` split (both under 1,000) and the C builtin helpers in `shell/job.c`. Gaps listed on the card line; `time` needs a parser change and `-U` persistence belongs to `config-load`.
- 2026-12-26: `builtins-text` merged (`62664dd`). All four conformance groups pass together (flow 38, pipe 30, core 52, text 59), 1980/1980. Accepted the `builtins_text_math.blood` split and `regex` as a shell dep. Gaps recorded on the card line; unsupported flags refuse with exit 2 rather than silently ignoring.
- 2026-12-26: `helpers` merged (`af02761`). Helpers group 21/21; all five groups 200/200 together depending on order, 1992/1992. Minimal `abbr`/`history`/`dirs` and the new `Shell.abbrs` field landed early to satisfy the group; the owning cards replace them. `PATH` now exports with `:` separators. Gaps on the card line.
- 2026-12-26: `config-load` merged (`3bf5349`). Orchestrator re-ran: abbreviations 1208=1208, exported 123=123, zero unexplained names, fish config mtime unchanged, all five groups 200/200, 1999/1999. Accepted out-of-card fixes the real config forced (`abbr` legacy shape, long `set` flags, `status --is-interactive`, glob-depth guard). Privacy scan of new files found no config text, paths or hostnames. `bwrap` is a host prerequisite for the count-only script.
- 2026-12-27: Kevin asked for automatic paste repair. The `paste` card now owns the policy: a warning-free suggestion that `lang.parse` accepts applies without asking; a warning or a rejected suggestion asks `1 repair  2 keep`. `core.analyze` and its review contract are unchanged; the parse gate lives in `app.paste`. The card adds `Editor.replace_range` for the atomic undo, `shell.builtin_names`, and `app/editor.blood` joins Shared wiring. Planned only, not started. `editor` is done on `fish-parity-editor` (`d60f168`, 51 focused tests, 2050/2050) and awaits merge, so its plan box stays unticked until the orchestrator merges it.
- 2026-12-27: `editor` merged (`7e22a8c`, rebased over the paste-plan commits). Verified 51 focused tests fresh under `--engine vm` and 2050/2050 overall. The oracle's six PTY cases did not include the `basic` name the `repl` card checks, so the orchestrator added `fixtures/pty/basic.json` (same bytes as `basic-echo`) and proved fish-vs-fish 1/1. Remaining PTY names referenced by cards (`jobs`, `vi`, `suggest`, `highlight`, `abbr`, `prompt`, `tab`, `listing`) are still absent; they are added as orchestrator work when each card is reached.
- 2026-12-27: `repl` merged (`307b857`). Verified `--case basic` 1/1, the other non-tab PTY cases 5/5, conformance 200/200, 2070/2070. The worker reproduced fish's stock prompt byte-for-byte at empty HOME, which is why the unmasked `basic` case passes. `tab-file` stays red by design until `pager`; parse-error screen layout (source line plus caret) remains a gap.
