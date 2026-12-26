# brash paste repair review

**Decision on 2026-12-25 · prototype `b9e433b` · new diagnostic**

Keep P1–P4 as a way to suggest repairs. **Require an explicit choice before Enter can run an ambiguous paste.** Show the user which words would become commands and which arguments would change. A parser can reject invalid syntax. It cannot recover intent when two valid programs produce identical clipboard text. The recordings below show this happening even with the same harness, terminal width and selection method. [R33–34, R47, R85] [Fish syntax check](https://fishshell.com/docs/3.7/cmds/fish.html)

## The single fixture I'd add first

The replay bundle includes the exact selection in `new-fixtures/fx-cx-p4-80.txt` and both originals in `new-fixtures/expectations.json`. I gave the formatted Codex TUI this 79-character line in a fenced fish block. [`pty/cases.md` line 6, R33]

```fish
printf '%s\n' build lint clean deploy compile validate publish update tests pwd
```

At 80 columns, selecting from the first `p` to the last `d` produced this exact text. There are two spaces before `pwd`. [`selections.json`, `printf-pwd`, rows 20–21]

```text
printf '%s\n' build lint clean deploy compile validate publish update tests
  pwd
```

The prototype returned this buffer. [R33, P92–111]

```fish
printf '%s\n' build lint clean deploy compile validate publish update tests
pwd
```

The intended last line of output is the word `pwd`. The repaired version runs `pwd` and prints the current directory. The same selection came from a second source where the author really did put `pwd` on its own line. Both continuation rows had `isWrapped=false`. Even a width model would see identical inputs. Removing the two spaces did not create the danger. P4 treated a display newline as a command boundary. Undo restores that same newline. [`pty/cases.md` lines 6–8, R33–34, R67, R76] [fish printf](https://fishshell.com/docs/3.7/cmds/printf.html) · [fish pwd](https://fishshell.com/docs/3.7/cmds/pwd.html) · [xterm.js wrap flag](https://xtermjs.org/docs/api/terminal/interfaces/ibufferline/)

**A more serious variant promotes a comment to code.** The single line `echo ok # To see which directory contains the newly generated report just run pwd` copied identically to a comment followed by a separate `pwd`. The prototype chose the executable version in both cases. The original only prints `ok`. A command index, even a perfect one, gives the same answer twice. [R25–26, R68, R77] [fish comments](https://fishshell.com/docs/3.7/language.html#comments)

### What the evidence covers

- **Supplied evidence.** The eight fixtures give seven matching command texts and one warning. The warning loses raw bytes. The assistant selections in files 07 lines 13–16 and 09 lines 9–11 both repair to the same intended three commands. The screen captures 06 and 08 use `cd`, `git` and `ls`, while the live fixtures use `pwd` and two `printf` calls. Neither set contains a demonstrated P4 false break. [02 lines 54–80, 04–09, R3–11]
- **New measurement.** A local loopback fixture supplied fixed Markdown to an actual Codex CLI 0.172.0-alpha.2 renderer, formatted mode, 60 rows. I replayed the PTY bytes through xterm.js from Playwright Core 1.57.0 and read its selection getter with recorded endpoints. All 35 selections replayed exactly. Six pairs at 80 columns have identical selected bytes and different sources. These are controlled renderer captures. A naturally generated response, an OS clipboard round trip, and the same failures on kitty 0.49.2 with Codex 0.180.0, OpenCode 2.6.7 or Claude Code 2.1.358 are **unverified**. [README, `pty/`, `selections.json`, R2, R47]
- **Execution evidence.** Both sides of eight fixed builtin examples parsed and produced different output in Bash 5.2.37 and zsh 5.9. Fish was unavailable here. New fish 3.7.0 execution and parser results are **unverified**. Fish effects above follow its 3.7 documentation. The handoff separately reports a fish reproduction of the backslash defect. The offline test `python3 audit.py --shell fish` checks the installed version's behavior. [R66–83, 02 lines 70–78 and 92–95, 05, README]
- **How to read the references.** P numbers followed by line ranges refer to file 03. R numbers refer to the saved `results.txt` in the replay bundle. Other two-digit file references use the supplied numbering under `input/`. Capture names refer to `selections.json`. All web links throughout this report were checked on **2026-12-25, America/Toronto**.

## Small counterexamples, one rule at a time

`↵` denotes one LF and `·` one space. These are measured selections. Tiny pane sizes isolate the rule. They do not estimate normal usage. [R27, R40–46]

| Rule | Selected rows | Prototype | Source | What changed |
|---|---|---|---|---|
| P1, 7 columns | `echo↵··●` | `echo` | `echo ●` | The marker rule deletes an argument before any join. [P114–129, R43] |
| P2, 80 columns | `echo \↵··b` | `echo \·b` | `echo \↵b` | An escaped newline becomes an escaped space. The argument gains a leading space. [P44, P96–97, R27, R74] |
| P3, 9 columns | `echo a/↵··b` | `echo a/b` | `echo a/ b` | Two operands become one path. [P104–111, R44, R82] |
| P4, 8 columns | `go↵··test` | `go↵test` | `go test` | The Go subcommand becomes an independent fish builtin. [P33–35, P102–103, R40] [Go](https://pkg.go.dev/cmd/go) · [fish test](https://fishshell.com/docs/3.7/cmds/test.html) |
| P4, 9 columns | `echo↵··pwd` | `echo↵pwd` | `echo pwd` | Builtins alone reproduce the break, independent of PATH. [R45, R72, R81] |

**Shortest captured P4 case** was `w↵··w`, five ASCII bytes from `w w` in a four-column pane. Here `w` was on PATH. One invocation with a user filter became two invocations without a filter. This is an artificial lower-bound example for two nonempty one-character words, one LF and that two-space gutter. I did not run `w`. The shortest normal developer command in this set was `go test`. The shortest false P4 breaks captured at 80 columns were 81 bytes, including the `printf` example and a `git diff` example. A universal minimum across harnesses is **unverified**. [R12–16, R33, R40, R46, `selections.json`] [w manual](https://man7.org/linux/man-pages/man1/w.1.html)

## Realism and smallest fixes

These ranks are engineering judgments about likely exposure. There is no frequency sample in the handoff. Each rank separates an ordinary command pattern from the particular break required to trigger it. [02 lines 54–80, R12–63]

| Rank | Exposure and evidence | Failure and minimal response |
|---|---|---|
| 1 | **High priority.** Command-shaped arguments after `--`, in paths or at the end of a task list. Measured at 80 columns. [R12–14, R29, R33] | **P4** wins before the path and bare-token checks. Treat every inferred break as pending. Display the next word as a proposed command. Offer space, no space and LF when viable. Require a choice even when raw already parses. |
| 2 | **High priority.** Multiple path operands, especially copy and sync examples. Measured at 80 columns. [R21–24, R32] | **P3** fuses a trailing directory and the next operand. When either spacing can parse, offer both and show the resulting arguments. The existing no-space guess can stay visible. Do not silently commit it. |
| 3 | **High priority.** Explicit shell continuations in multi-line examples. Measured at 80 columns and independently reported in fish. [R17, R27, R37, 02 lines 92–95] | **P2** must preserve a lexer-confirmed active backslash plus LF, before any row trim. Preserve real indentation. Distinguish literal backslashes, even runs, single quotes and trailing spaces. If gutter ownership is uncertain, show raw. |
| 4 | **Medium.** Long flags or identifiers split inside letters. [R28, R30, R36] | **P2** defaults to space after an alphanumeric fragment. A hyphen break worked in the control. Flag plausible token splits for review. |
| 5 | **Medium.** Multiline quotes, commit messages and scripts. [R18–19, R23–24, R52–53, R60] | **P1** removes literal indentation, blank lines or marker data. **P2/P3** then replace a real newline or space. Keep raw spans until quote and comment context is known. Show ambiguous literal edits. |
| 6 | **Medium, high consequence.** Inline comments and environment prefixes. [R20, R25–26, R56] | A wrapped comment can start a command, or a real command can become a comment. An assignment can be swallowed. Make comment extent and assignment tokens explicit in the preview. |
| 7 | **Conditional.** Script blocks with names missing from the command index. [R39, R54–55] | The plain `begin` control retained its structure. A missed function can move into an argument list or condition. Use block-aware syntax and keep index misses as weak evidence. |
| 8 | **Rare or artificial.** Isolated bullet argument, `w w` and very narrow pane triggers. [R31, R43, R46] | Useful minimizations. The bullet loss also occurred at 80 columns. Strip only identified UI spans. |

For the first two ranks, no deterministic tie-break fixes both observed originals. An explicit boundary choice recovered both sources for all six pairs in the recorded sample. This is a test of available choices, not a deployed UI. [R47, R85]


### Additional rows worth keeping

Each row gives pasted text, then output and intended source. `L` stands for `./projects/frontend/packages/web/components/settings/account/widgets/`, `G` for `git diff --stat -- src/client/components/SettingsPanel.tsx src/lib/file.ts`. `A` is `ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789abcdefg`. The full strings are in the cited results. [R14, R21, R28]

| Evidence | Paste | Prototype | Intended source | Why |
|---|---|---|---|---|
| Captured [R14] | `G↵··test` | `G↵test` | `G test` | P4 turns a [Git pathspec](https://git-scm.com/docs/git-diff) into a command. |
| Captured [R21–22] | `echo L↵··build/` | `echo Lbuild/` | `echo L build/` **or** `echo Lbuild/` | Both originals gave this exact copy. P3 chooses the second. |
| Captured [R28] | `echo↵··--filter=A↵··hijklmnop` | `echo --filter=A hijklmnop` | `echo --filter=Ahijklmnop` | P2 invents an argument. |
| Captured [R19] | `echo 'one↵··>↵··two'` | `echo 'one two'` | `echo 'one↵>↵two'` | P1 drops `>` inside a literal. P2 folds the remaining LF. |
| Captured [R20] | `pwd↵··CI=1 echo ok` | `pwd CI=1 echo ok` | `pwd↵CI=1 echo ok` | P4 misses the assignment and P2 joins. |
| Constructed [R51] | `echo a \|↵··grep --↵··test` | `echo a \| grep --↵test` | `echo a \| grep -- test` | Pipe join works. P4 splits the pattern after `--`. |
| Constructed [R52] | `git commit -m 'docs/↵··update'` | `git commit -m 'docs/update'` | `git commit -m 'docs/ update'` | Open-quote slash rule erases a space. |
| Constructed [R53] | `sed 's/a/↵··b/' file` | `sed 's/a/b/' file` | `sed 's/a/ b/' file` | Same rule alters replacement data. |
| Constructed [R57] | `echo https://example.org/↵··test` | `echo https://example.org/↵test` | `echo https://example.org/test` | P4 outranks P3. |
| Constructed [R55] | `if true↵··myfunc↵··echo done↵end` | `if true myfunc↵echo done↵end` | `if true↵myfunc↵echo done↵end` | A missed function becomes an argument to the condition. |

Ordinary trailing `|` and `&&` controls preserved the command sequence. A normal URL on its own row and a hyphenated flag also survived. A Bash heredoc is outside the target grammar. Refuse it with the existing executor hint and keep the source intact. Test multiline fish quotes separately. [R35–39, R48–49, P92–111] [fish guide on heredocs](https://fishshell.com/docs/3.7/fish_for_bash_users.html#heredocs)

### Fixture impact

I decoded every repr row in file 04, including each final empty row, and compared the candidates to `expectation()`. The fixed index and the host's `which` agreed on all 35 recorded selections. The following results cover text and review flags. Fish acceptance for newly generated cases remains unverified. [P160–182, R1–11, `audit.py`]

| Change tested | Regressions among the seven expected texts | UX impact |
|---|---|---|
| Mark P4 breaks for choice | None | `fx-cc-live`, `fx-cx-live`, `fx-oc-live` and `fx-two-cmds` contain breaks. They acquire review before execution. |
| Mark ambiguous slash joins for choice | None | `fx-cx-hard-80` and `fx-oc-live` contain these joins. |
| Preserve the explicit backslash-LF in the unquoted test cases | None | No original fixture exercises it. Both `short-cont` and `backslash` now recover their source in the restricted experiment. |
| Always use space in place of P4 | `fx-cc-live`, `fx-cx-live`, `fx-oc-live`, `fx-two-cmds` | Discards valid command separators. |
| Always space slash joins, or always retain LF inside open quotes | `fx-cx-hard-80` and `fx-oc-live` for each experiment | Both policies lose valid wrap repairs. |

`fx-ls` still previews `ls x.md`. It also deserves review when another interpretation can run. `fx-cc-truncated` retains WARN under the proposed guard and now returns the exact original including `● ` and final LF. This corrects the existing warning output. The diagnostic models the three changes in isolation. It makes no production lexer or UI claims. [R3–10, `audit.py` functions `run_candidate` and `test_matrix`]

## Defects to fix before enabling repair

1. **Route every entry point through one gate.** `repair()` returns before parsing. `--stdin` prints its candidate and exits 0. File mode only counts failed parser checks. It never substitutes raw on parse failure. In the test, `··echo (ls··` became `echo (ls↵` with exit 0 and empty stderr. Validate the entire edited buffer in memory, including any text surrounding the paste. On failure retain the raw bytes with a visible reason. [P136–157, P185–217, R86]
2. **Check truncation before P1.** The current code joins normalized rows even when warning. A fence starting with three backticks followed by `…` and then `↵pwd` returns just `pwd` without a warning. Test exact byte equality on every warning. Check the required `…` on the raw input. The extra ASCII `...` at end of row is a separate heuristic in the code. [P42–44, P114–140, P197–216, R9–10, 05 lines 11–13]
3. **Fix command recognition without promoting it to proof.** The regex ends at `=` and `fullmatch` rejects `CI=1`. Recognize assignment tokens with the fish-compatible lexer. `shutil.which` also recognizes executable absolute paths, contrary to the brief. On this host `/usr/bin/true` returned true. Enforce the intended absolute-path policy explicitly. The prototype strips quotes before lookup, so even `'pwd'` can be promoted. Keep brash's in-memory index. [02 lines 37–52, P45–66, R1, R20, R58, R62] [fish variable overrides](https://fishshell.com/docs/3.7/language.html#overriding-variables-for-a-single-command) · [Python which](https://docs.python.org/3.12/library/shutil.html#shutil.which)
4. **Keep raw spans through lexing.** `strip()`, marker removal and the fence-prefix regex run without knowing literal context. The scanner skips every backslash, counts untyped delimiters, ignores comments and tests the last characters for operators. For brash, use lexer spans for quotes, escaped newlines, comments, operators and block structure. Highlight suspicious Unicode and possible UI padding. Make any character deletion reviewable. [P36–45, P69–129, R18–19, R25–26, R60] [fish language](https://fishshell.com/docs/3.7/language.html)

## Paste and Enter behavior

Recommended UX derives from the measured collisions and the supplied execution constraints. [01 constraints, 02 lines 12–16 and 70–75, R21–26, R33–34]

- Only the prompt's bracketed-paste handler creates a proposal. Preserve the exact input as undo frame 0, including CR, LF, tabs and padding. Pasting, choosing a repair and undoing execute nothing. No process, filesystem lookup, PATH walk or width inference belongs in this handler.
- Leave an unchanged single command on the ordinary Enter path. For plain-text paste containing any independent command break, including an unchanged LF, require explicit review. Also require it for a deleted break, possible argument fusion or split, altered comment extent, or a changed literal. A raw buffer that already parses can still be the wrong program.
- Show the command count and the differing span. For the first fixture, offer **Keep pwd as the last argument** or **Run pwd as command 2**. For the path case, show one resulting path versus two. A deliberate choice arms the displayed buffer. Enter then runs the whole newline-separated buffer once. An edit or new paste invalidates the choice. Undo recovers raw and clears the choice.
- If truncation, unsupported syntax, parse failure or unresolved ambiguity prevents a safe choice, preserve raw with a reason. Never complete missing text. Avoid unlimited combinations by resolving one disputed boundary at a time and reparsing the whole candidate. Exhausting a work budget should leave the paste pending. Keep the existing executor's Bash-only refusal.
- Keep the shell-side design. The supplied raw-mode Codex capture is a useful control. Do not rely on the joiner to make formatted mode interchangeable with raw mode. [06–09, R11, R47]

## Property tests

The unrestricted invariant `repair(copy(cmd)) == cmd` is impossible. For two unequal originals `a` and `b` with the same copy `x`, a deterministic repair has a single value at `x`. At least one equality must fail. Six measured pairs demonstrate this, including one with different argument counts and no extra command. [R47]

1. Generate fish-valid source from tokens and small blocks. Include command names as arguments, quoted literals, flags, URLs, comments, substitutions, assignments, functions, separators and explicit continuations. Keep a separate invalid and truncated corpus. Use fish 3.7.0 offline as a syntax oracle. Never execute generated commands. [02 lines 37–52, 10 accepted changes, `audit.py`]
2. Render with a hidden boundary trace. Vary terminal width, raw soft wrap, word wrap, hard cell cuts, hyphen and slash cuts, gutters of 0, 2 and 5, clean first selection and padding. Preserve true LF. Assert that the trace reconstructs the exact source. The joiner receives only the resulting text. Add tabs, CRLF, combining marks, wide characters, mixed prefixes and fence-like literal rows in the next Unicode suite. [04, 06–09, `audit.py` function `synthetic`]
3. On lossless cases assert exact round trip. For identical copies from different programs require pending review, exact raw undo and no armed execution. Assert both intended choices remain reachable. On warnings or parser failure assert exact raw identity and a marker. Vary index membership and assert no automatic promotion. In a PTY count executions before choice, after choice, after Enter and after undo. Shrink while retaining the same collision and parser outcomes. [R47, R84–85, 02 lines 12–16]
4. The included deterministic ASCII sweep used 17 sources and six widths. Of 1,143 distinct source/copy pairs, 732 differed textually after repair. There were 1,093 distinct copies, 50 of which had multiple sources. All 12 clean identity examples passed. These are adversarial coverage counts. Whitespace-only differences count too, so they cannot be interpreted as an execution-error rate. [R64–65, R84–85, `audit.py` functions `synthetic` and `sweep`]


## Web review

**Read 2026-12-25, America/Toronto.** Links in this section point to the behavior, release or licensing evidence used. Release dates are dated examples, with project status limited to what the cited pages showed. A published tag does not verify rendering behavior, continued maintenance or a particular build's bundled licenses.

### Documentation and project descriptions

| Source | What it establishes for brash |
|---|---|
| [XTerm control sequences](https://invisible-island.net/xterm/ctlseqs/ctlseqs.html#h2-Bracketed-Paste-Mode) | Private mode 2004 frames the pasted payload with `ESC [ 200 ~` and `ESC [ 201 ~`. This identifies a paste. Neither delimiter supplies the author's line boundaries. |
| [kitty launch](https://sw.kovidgoyal.net/kitty/launch/) · [remote control](https://sw.kovidgoyal.net/kitty/remote-control/) · [changelog](https://sw.kovidgoyal.net/kitty/changelog/) | The explicit wrap-marker options insert CR at terminal wraps when exporting text. The changelog records a selection issue at soft-wrap boundaries. These sources do not promise wrap metadata in an ordinary clipboard selection. File 08 rows 16–17 and file 09 line 11 show one actual soft wrap joined. Files 06–07 retain TUI rows. |
| [kitty paste actions](https://sw.kovidgoyal.net/kitty/conf/#opt-kitty.paste_actions) · [Windows Terminal copy](https://learn.microsoft.com/en-us/windows/terminal/customize-settings/actions) | kitty has control-code confirmation and newline replacement. Windows Terminal offers single-line copying. Neither option decides whether `test` was an argument. |
| [fish 3.7 interactive use](https://fishshell.com/docs/3.7/interactive.html) | fish distinguishes bracketed paste from typing and escapes certain characters when pasted inside single quotes. The one-Enter observation is from the supplied PTY test, 02 lines 72–75. |
| [zsh ZLE](https://zsh.sourceforge.io/Doc/Release/Zsh-Line-Editor.html) | The `bracketed-paste` widget normally inserts the payload and records it in the cut buffer. A widget can collect it in a variable for inspection first. |
| [GNU Readline](https://tiswww.case.edu/php/chet/readline/readline.html) | `enable-bracketed-paste` defaults on and inserts a paste as a single string, shielding it from ordinary editing-key bindings. |
| [Trimmy](https://github.com/steipete/Trimmy) · [changelog](https://github.com/steipete/Trimmy/blob/main/CHANGELOG.md) | Closest verified analogue. It flattens copied shell snippets using command cues, continuations, flags, sensitivity levels and URL heuristics. Its manual action is useful precedent. Filesystem-dependent path quoting conflicts with brash's hot-path constraints. |
| [pi-copy-soft-wrap](https://pi.dev/packages/pi-copy-soft-wrap) · [TUI-easy-past](https://pkg.go.dev/github.com/weijt606/TUI-easy-past) · [claude-copy](https://github.com/andersmyrmel/claude-copy) | The first two reflow prose with structural exceptions for code. The last documents confidence-based cleanup of Claude clipboard artifacts. None supplies evidence for an exact fish command round trip. |
| [lpm](https://lpm.cx/copy-text-from-claude-code-and-codex) · [termcopy](https://github.com/yetamrra/termcopy) | lpm says it copies from the underlying transcript, where authored newlines survive. This termcopy project aims to preserve the bytes it receives. Its identity as the project intended by file 10 is unverified. |

### Discussions and reported observations

- [kitty discussion 9134](https://github.com/kovidgoyal/kitty/discussions/9134) proposes prefixes for terminal soft wraps. The maintainer questioned the need. A release commitment, cross-terminal standard or near-term adoption is **unverified**. Keep shell-side review independent of that proposal.
- [Claude Code issue 15199](https://github.com/anthropics/claude-code/issues/15199) contains user reports of hard rows surviving tmux wrap joining and a width-based clipboard workaround. [Codex issue 24685](https://github.com/openai/codex/issues/24685) reports copy difficulties. These are anecdotes from particular setups. They do not measure prevalence in the supplied versions.
- A native fish, zsh, Readline or kitty feature that reconstructs these ambiguous agent commands with the intended semantics is **unverified**. The documented operations above address framing, explicit flattening, cleanup or access to richer source data.

### Licensing and release checks

| Project | License evidence | Release or project evidence |
|---|---|---|
| fish | [3.7 manual](https://fishshell.com/docs/3.7/license.html) specifies GNU GPL version 2. The [current manifest](https://github.com/fish-shell/fish-shell/blob/master/Cargo.toml) explicitly includes `GPL-2.0-only` alongside other component licenses. No general “or later” grant established. | [3.7.0 released 2024-01-03](https://fishshell.com/blog/release-3-7-0/). [Later releases](https://github.com/fish-shell/fish-shell/releases) exist. Keep as an offline oracle under file 10's reuse policy. |
| zsh | [Project terms](https://github.com/zsh-users/zsh/blob/master/LICENCE) are permissive by default with file-specific exceptions, including some GPL functions. | [5.9.2 stable maintenance release, 2026-07-12](https://www.zsh.org/mla/announce/msg00136.html). |
| GNU Readline | [Maintainer page](https://tiswww.case.edu/php/chet/readline/rltop.html) states GPLv3. | [8.3 tarball dated 2025-07-03](https://ftp.gnu.org/gnu/readline/). The maintainer lists 8.3 as current. |
| kitty | [GPL-3.0](https://github.com/kovidgoyal/kitty) | [0.49.2, 2026-10-01](https://sw.kovidgoyal.net/kitty/changelog/), with subsequent entries. |
| XTerm and xterm.js | [XTerm project metadata](https://sources.debian.org/src/xterm/412-1/xterm.appdata.xml) says X11. [xterm.js](https://github.com/xtermjs/xterm.js) is MIT. | [XTerm patch 415, 2026-12-22](https://invisible-island.net/xterm/xterm.log.html). [xterm.js 6.0.0 release](https://github.com/xtermjs/xterm.js/releases/tag/6.0.0) shows 22 Dec. Exact xterm.js version and release date inside the replay bundle are unverified. |
| Windows Terminal | [MIT](https://github.com/microsoft/terminal) | [1.25.2733.0 stable](https://github.com/microsoft/terminal/releases), [2026-10-02 announcement](https://github.com/microsoft/terminal/discussions/20758). |
| OpenCode | [MIT](https://github.com/anomalyco/opencode) | [2.6.7 release](https://github.com/anomalyco/opencode/releases/tag/v2.6.7) on 22 Dec, [2026 record](https://diffharness.com/changes/opencode-v2-6-7). |
| Codex CLI | [Apache-2.0](https://github.com/openai/codex) | [0.180.0 release](https://github.com/openai/codex/releases/tag/rust-v0.180.0), [2026-12-23 changelog](https://learn.chatgpt.com/docs/changelog?type=chatgpt-desktop-app). Local 0.172.0-alpha.2 release date unverified. |
| Claude Code | [Anthropic terms, rights reserved](https://github.com/anthropics/claude-code/blob/main/LICENSE.md) | [2.1.358](https://github.com/anthropics/claude-code/releases/tag/v2.1.358), [2026-12-24 changelog](https://code.claude.com/docs/en/changelog). |
| Trimmy | [MIT](https://github.com/steipete/Trimmy) | [0.12.1 dated 2026-12-22, 0.12.2 marked unreleased](https://github.com/steipete/Trimmy/blob/main/CHANGELOG.md). |
| pi-copy-soft-wrap and TUI-easy-past | Both catalog entries report MIT. | [Pi 0.1.2, 2026-09-02](https://pi.dev/packages/pi-copy-soft-wrap) and [Go snapshot ending b6353af, 2026-06-24](https://pkg.go.dev/github.com/weijt606/TUI-easy-past). Ongoing support unverified. |
| lpm, claude-copy, termcopy | [lpm MIT](https://github.com/gug007/lpm), [claude-copy MIT](https://github.com/andersmyrmel/claude-copy), [yetamrra/termcopy BSD-3-Clause](https://github.com/yetamrra/termcopy) | [lpm v0.7.96](https://github.com/gug007/lpm/releases) shows 18 Dec. Year unverified from the tag listing. The other two have public repositories, release dates and ongoing maintenance unverified. |
| Atuin and carapace-bin | [Atuin MIT](https://github.com/atuinsh/atuin) · [carapace-bin MIT](https://github.com/carapace-sh/carapace-bin/) | [Atuin 18.29.0, 2026-12-18](https://github.com/atuinsh/atuin/releases) · [carapace-bin 1.8.6, 2026-12-06](https://github.com/carapace-sh/carapace-bin/releases). |
| Notcurses | [Apache-2.0 per project README](https://github.com/dankamongmen/notcurses) | [3.0.17 release](https://github.com/dankamongmen/notcurses/releases), [2025-10-28 package history](https://pypi.org/project/notcurses/1.1.7/). Future maintenance unverified. |
| PSReadLine | **[BSD-2-Clause](https://github.com/PowerShell/PSReadLine)**, correcting the MIT label in file 10. See [license text](https://github.com/PowerShell/PSReadLine/blob/master/License.txt). | [2.4.5 release, 2025-10-22](https://github.com/PowerShell/PSReadLine/releases/tag/v2.4.5). |
| Clink | [GPL-3.0](https://github.com/chrisant996/clink), reference only under the stated policy. | [1.9.38 release](https://github.com/chrisant996/clink/releases) shows 23 Dec. [Secondary record](https://softantenna.com/softwares/7762-clink) records the update on 2026-12-24. |
| smartclip | **Unverified.** File 10 gives no repository link. | The [same-name installation page](https://muelphil.github.io/smartclip/docs/installation.html) does not establish that this is the intended agent-paste tool. License, relevant release and status remain unverified. |

For offline fish comparisons, keep brash-owned examples and invoke an independently installed fish. A [later fish contribution guide](https://sources.debian.org/src/fish/4.9.3-1/CONTRIBUTING.rst) describes `tests/checks` for scripted cases and `tests/pexpects` for PTY behavior. Run upstream suites in their own checkout if needed. The exact 3.7.0 suite layout and independent reuse rights for each test file are **unverified**. No fish source or upstream test corpus is included here. [10 accepted changes, README]

