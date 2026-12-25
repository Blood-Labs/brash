# Paste-back: triage of the web review of the brash paste

Purpose: this is my review of the web AI's review of
`https://dpaste.com/6DHSJ4LTT.txt`. Paste it back to the reviewer, with a request
to confirm or refute each verdict against the current full paste. It is evidence,
not authority: only the entries marked confirmed were reproduced locally.

Snapshot: 2026-12-25. Local evidence lives beside this repo's plan; the published
paste has not been regenerated.

## Verdicts

| # | Reviewer claim | Verdict | Evidence / action |
|---|---|---|---|
| 1 | The paste was truncated mid-`expectation()` in `repair.py` | **False locally** | Local file md5 `b9f13efcc2bb48eb77b2b7f0ed88abef`, 28,543 bytes; the raw URL returns the same md5 and the complete `expectation()` plus `main()`. The reviewer's fetch truncated. Re-fetch the raw `.txt` URL, or read the local file. |
| 2 | fish is GPL; do not vendor its parser; use it as an oracle and an offline migration helper | **Agree, already policy** | Plan says vendored code must be MIT/Apache/BSD; fish was never a vendor target. Fish completion scripts are GPL too. Add explicit "fish is a behavior oracle, never a source" to the plan. |
| 3 | ≤ 10 ms startup needs lazy autoloading, not a fast parser alone | **Agree** | Plan already caches config; add explicit lazy completion autoload per command, and offline-only import. |
| 4 | "Case A (`ls` + indented `x.md`) breaks: repair joins them into `ls x.md`" | **Disagree; that is the intended result** | The fixture expectation is `fx-ls.txt` → `ls x.md` (PASS). The reviewer did not see `expectation()` because of the truncation. The join is the fix, not the bug. Keep it, marked and undoable. |
| 5 | `unbalanced()` never toggles its `quote` flag; cross-quote counting; `depth < 0` ignored | **Confirmed bug** | Code reproduced locally. Prototype only. Fix direction: derive completeness from the real lexer token stream (quotes, bracket depth with closers, trailing operators), not a char scan. Add regression tests: `echo "it's"`, `(x)`, a lone `)`, `'a\'b'`. |
| 6 | R1 Unicode scrubbing (CR, NBSP, zero-width, curly quotes) and R2 box/gutter stripping are missing from the prototype | **Confirmed** | Prototype only strips CR, trailing spaces, fences, markers and common indent. Add NBSP and other Unicode spaces, zero-width and bidi controls, curly quotes outside quoted literals only, and box bars `┃ │ └ ╰`. |
| 7 | `shutil.which` leaks filesystem and spawn assumptions into paste classification | **Confirmed as a design smell** | `which` stats the disk, not a spawn, but it is the wrong source of truth. Use the in-memory command index (PATH cache, builtins, abbrs, functions) built at startup. No probe during repair. |
| 8 | Mid-token splits without a flag need token-boundary heuristics and parser fallback; the `--out` case only works because `--out` takes a value | **Agree, and it found a real hole in R6** | Example `foo /` + `bar.blood`: R6 would join with no space because the previous last token contains `/`, producing `foo /bar.blood`. Refine: no-space only when the split sits inside a path or URL token, the previous last token is not a bare separator (`/ - = :`), and the next fragment continues it. Generate space and no-space candidates; prefer the parser-accepted one; if both parse, no-space only inside a token. |
| 9 | Replace which()-driven joining with conservative structural rules plus AST validation | **Partial** | AST validation: yes, adopt. Dropping the unknown-command signal: no. In `npm … npm` + `run start -- --port 3000` both lines parse on their own, so parsing cannot catch it; the command-set check is the only discriminator. Keep it as a scored joiner with markers and undo, never as the sole gate. |
| 10 | Ranked repos: bracketed paste, reedline, atuin, notcurses, ghostty, fish corpus | **Useful but incomplete** | Missing paste prior art: smartclip (MIT), termcopy, pi-copy-soft-wrap, lpm. Missing: kitty discussion 9134 (soft-wrap prefixes) and any wrap-marker proposal, DEC 2004 text, PSReadLine (MIT), Clink (**GPL-3**, reference-only, omitted from the license table), zsh-bench methodology, carapace-bin for completion breadth, fish's `fish_should_add_to_history`, OSC 133 marks. Licenses for atuin, notcurses, carapace-bin, smartclip must be verified, not assumed. |
| 11 | Refuse subprocess probes during paste or keystrokes | **Agree** | The in-memory command index covers it. |
| 12 | Refuse guess-and-join without AST gating; refuse vendoring copyleft; refuse replacing the shell | **Agree** | Already plan policy. |

## Accepted plan changes

1. New decision D12: fish is a behavior oracle. No GPL source vendoring. Differential
   tests run fish 3.7 as a black box. `brash import fish` is an offline command that
   writes a compiled snapshot; no fish process at startup.
2. New decision D13: completions autoload lazily per command on first Tab; startup
   builds only the command index and the compiled config.
3. R1 gains Unicode spaces, zero-width and bidi controls, and curly quotes outside
   quoted literals only.
4. R2 gains box bars and standalone-fence detection.
5. R3 gains the all-lines-share-the-gutter predicate before stripping.
6. R6 gains the bare-separator guard, the token-boundary test, and candidate
   generation with parser preference.
7. R7 uses the in-memory command index (PATH cache, builtins, abbrs, functions).
8. New R9: raw paste is undo frame 0; parse failure or ambiguity falls back to it.
9. Completeness is computed from the lexer token stream, not a char scan; add
   regression tests for quotes, bracket closers, `foo / bar.blood`, NBSP, box bars,
   and the `x.md` case.
10. Paste classification does no PATH scan, stat or spawn.

## Rejected

- Dropping the unknown-command join signal entirely (see verdict 9).
- Treating the `ls` + `x.md` join as a bug (see verdict 4).

## Questions for the reviewer

1. Does any 2026 shell or terminal already repair agent paste natively, or preserve
   TUI soft-wrap semantics on copy? Cite URLs with read dates.
2. Confirm licenses: atuin, notcurses, carapace-bin, smartclip, PSReadLine. Clink is
   GPL-3 and must stay reference-only; did the ranking account for that?
3. Is fish GPL-2.0-only or "or later"? Which of its test corpora can we run as an
   oracle without copying source?
4. Is a wrap-marker protocol likely soon (kitty 9134 or similar), enough to change
   the repair layer choice, or should shell-native repair stay the plan?
5. Which single fixture would falsify the refined R4–R7 rules?

Reuse boundary: append later evidence here while the decision holds; write a new
triage file when it changes.
